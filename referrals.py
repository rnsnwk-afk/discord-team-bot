"""
USDT Referral Tracking & Leaderboard System for MAIN TEAM Discord Bot.
Implements personal invite link creation, official Discord API invite-use comparison,
24-hour hold confirmation loop, suspicious activity flagging, and commands:
/ref, /balance, /top, /refhistory, /refadmin.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Dict, List, Optional, Tuple

import discord
from discord import app_commands
from discord.ext import commands, tasks

from config import BotConfig, format_usdt, mask_wallet_address
from database import Database
from ui import (
    BRAND_HEADER_PREFIX,
    BULLET_SYMBOL,
    COLOR_LIGHT_ACCENT,
    COLOR_MUTED_BORDER,
    DOTTED_PIPE_SYMBOL,
    create_monochrome_embed,
    format_timestamp_ru,
)

logger = logging.getLogger("main_team.referrals")

MIN_ACCOUNT_AGE_SECONDS: int = 3 * 86400


class ReferralCog(commands.Cog):
    """
    Manages Discord invitation caching, member join attribution, 24h hold verification,
    periodic leaderboard updates, and referral slash commands.
    """

    def __init__(self, bot: commands.Bot, config: BotConfig, db: Database) -> None:
        self.bot = bot
        self.config = config
        self.db = db
        self._invite_cache: Dict[int, Dict[str, int]] = {}
        self._invite_lock = asyncio.Lock()

    async def cog_load(self) -> None:
        self.referral_verification_loop.change_interval(
            seconds=float(self.config.background_check_interval_seconds)
        )
        self.referral_verification_loop.start()

    async def cog_unload(self) -> None:
        if self.referral_verification_loop.is_running():
            self.referral_verification_loop.cancel()

    def _is_admin(self, member: discord.abc.User | discord.Member) -> bool:
        if self.config.is_authorized_admin_id(member.id):
            return True
        if isinstance(member, discord.Member):
            if member.guild.owner_id == member.id or member.guild_permissions.administrator:
                return True
            for r in member.roles:
                if r.name in ("Owner", "Admin"):
                    return True
        return False

    async def cache_guild_invites(self, guild: discord.Guild) -> None:
        async with self._invite_lock:
            try:
                invites = await guild.invites()
            except discord.Forbidden:
                logger.warning("У бота нет права Manage Guild для чтения приглашений сервера %s.", guild.name)
                return
            except discord.HTTPException as exc:
                logger.warning("Ошибка чтения списка приглашений сервера %s: %s", guild.name, exc)
                return

            guild_map: Dict[str, int] = {}
            db_invites = await self.db.get_guild_invites(guild.id)
            known_codes = {row["invite_code"]: row for row in db_invites}

            for inv in invites:
                uses = int(inv.uses or 0)
                guild_map[inv.code] = uses
                if inv.code in known_codes:
                    if uses != int(known_codes[inv.code]["uses"]):
                        await self.db.update_invite_uses(inv.code, uses)
                elif inv.inviter and not inv.inviter.bot:
                    await self.db.save_invitation_link(
                        invite_code=inv.code,
                        guild_id=guild.id,
                        inviter_id=inv.inviter.id,
                        inviter_username=inv.inviter.name,
                        inviter_display_name=inv.inviter.display_name,
                        channel_id=inv.channel.id if inv.channel else None,
                        uses=uses,
                        max_uses=int(inv.max_uses or 0),
                    )

            self._invite_cache[guild.id] = guild_map
            logger.debug("Кэш инвайтов обновлен для сервера %s: %d ссылок.", guild.name, len(guild_map))

    async def _detect_used_invite(
        self, guild: discord.Guild
    ) -> Tuple[Optional[discord.Invite], bool, Optional[str]]:
        async with self._invite_lock:
            old_map = dict(self._invite_cache.get(guild.id, {}))
            db_invites = await self.db.get_guild_invites(guild.id)
            for row in db_invites:
                code = row["invite_code"]
                old_map[code] = max(old_map.get(code, 0), int(row["uses"]))

            try:
                fresh_invites = await guild.invites()
            except discord.HTTPException as exc:
                logger.warning("Не удалось получить свежие инвайты при входе участника: %s", exc)
                return None, True, "Ошибка запроса списка инвайтов Discord API."

            new_map: Dict[str, int] = {}
            incremented: List[discord.Invite] = []

            for inv in fresh_invites:
                uses = int(inv.uses or 0)
                new_map[inv.code] = uses
                prev_uses = old_map.get(inv.code, 0)
                if uses > prev_uses:
                    incremented.append(inv)
                    await self.db.update_invite_uses(inv.code, uses)

            self._invite_cache[guild.id] = new_map

            if len(incremented) == 1:
                return incremented[0], False, None
            if len(incremented) > 1:
                codes = ", ".join(i.code for i in incremented)
                return (
                    None,
                    True,
                    f"Неоднозначное приглашение: одновременно увеличился счетчик у нескольких ссылок ({codes}).",
                )
            return (
                None,
                True,
                "Использованная ссылка не обнаружена среди отслеживаемых (возможно, одноразовая или внешняя ссылка).",
            )

    @commands.Cog.listener()
    async def on_ready(self) -> None:
        for guild in self.bot.guilds:
            if self.config.guild_id and guild.id != self.config.guild_id:
                continue
            await self.cache_guild_invites(guild)
            await self.process_pending_referrals_for_guild(guild)
            await self.update_leaderboard_channel(guild)

    @commands.Cog.listener()
    async def on_invite_create(self, invite: discord.Invite) -> None:
        if not invite.guild:
            return
        guild_map = self._invite_cache.setdefault(invite.guild.id, {})
        guild_map[invite.code] = int(invite.uses or 0)
        if invite.inviter and not invite.inviter.bot:
            await self.db.save_invitation_link(
                invite_code=invite.code,
                guild_id=invite.guild.id,
                inviter_id=invite.inviter.id,
                inviter_username=invite.inviter.name,
                inviter_display_name=invite.inviter.display_name,
                channel_id=invite.channel.id if invite.channel else None,
                uses=int(invite.uses or 0),
                max_uses=int(invite.max_uses or 0),
            )

    @commands.Cog.listener()
    async def on_invite_delete(self, invite: discord.Invite) -> None:
        if invite.guild and invite.guild.id in self._invite_cache:
            self._invite_cache[invite.guild.id].pop(invite.code, None)
        await self.db.deactivate_invite(invite.code)

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member) -> None:
        if self.config.guild_id and member.guild.id != self.config.guild_id:
            return

        setup_cog = self.bot.get_cog("ServerSetupCog")
        if setup_cog and hasattr(setup_cog, "handle_new_member_welcome"):
            try:
                await setup_cog.handle_new_member_welcome(member)  # type: ignore
            except Exception as exc:
                logger.error("Ошибка выполнения приветствия для %s: %s", member.id, exc)

        if member.bot:
            return

        matched_invite, is_ambiguous, note = await self._detect_used_invite(member.guild)

        inviter_id: Optional[int] = None
        inviter_username: Optional[str] = None
        inviter_display: Optional[str] = None
        invite_code: Optional[str] = None

        if matched_invite is not None:
            invite_code = matched_invite.code
            db_invites = await self.db.get_guild_invites(member.guild.id)
            db_match = next((r for r in db_invites if r["invite_code"] == invite_code), None)
            if db_match is not None:
                inviter_id = int(db_match["inviter_id"])
                inviter_member = member.guild.get_member(inviter_id)
                inviter_username = inviter_member.name if inviter_member else str(inviter_id)
                inviter_display = inviter_member.display_name if inviter_member else str(inviter_id)
            elif matched_invite.inviter and not matched_invite.inviter.bot:
                inviter_id = matched_invite.inviter.id
                inviter_username = matched_invite.inviter.name
                inviter_display = matched_invite.inviter.display_name

        now_ts = int(time.time())
        created_ts = int(member.created_at.timestamp()) if member.created_at else None

        suspicious_reason: Optional[str] = None
        if created_ts and (now_ts - created_ts) < MIN_ACCOUNT_AGE_SECONDS:
            age_hours = max(1, (now_ts - created_ts) // 3600)
            suspicious_reason = (
                f"Подозрительный аккаунт: зарегистрирован в Discord менее 3 дней назад (возраст ~{age_hours} ч.). "
                "Требуется проверка администратором."
            )

        outcome, _ = await self.db.record_member_join(
            guild_id=member.guild.id,
            invited_user_id=member.id,
            invited_username=member.name,
            invited_display_name=member.display_name,
            invited_account_created_at=created_ts,
            inviter_user_id=inviter_id,
            inviter_username=inviter_username,
            inviter_display_name=inviter_display,
            invite_code=invite_code,
            hold_seconds=self.config.referral_hold_seconds,
            joined_at=now_ts,
            unresolved=(is_ambiguous or inviter_id is None),
            suspicious_reason=suspicious_reason or note,
        )

        logger.info(
            "Участник %s (%s) вошел на сервер. Статус реферала: %s (пригласил: %s, код: %s)",
            member.name,
            member.id,
            outcome,
            inviter_id,
            invite_code,
        )

        if outcome in ("FLAGGED", "UNRESOLVED"):
            await self._notify_staff_suspicious_referral(
                member, outcome, inviter_id, invite_code, suspicious_reason or note
            )

    @commands.Cog.listener()
    async def on_member_remove(self, member: discord.Member) -> None:
        if member.bot:
            return
        marked = await self.db.mark_member_left(member.guild.id, member.id)
        if marked:
            logger.info(
                "Участник %s (%s) покинул сервер до истечения 24 часов. Реферал переведен в LEFT_EARLY.",
                member.name,
                member.id,
            )

    async def _notify_staff_suspicious_referral(
        self,
        member: discord.Member,
        outcome: str,
        inviter_id: Optional[int],
        invite_code: Optional[str],
        reason: Optional[str],
    ) -> None:
        settings = await self.db.get_guild_settings(member.guild.id)
        if not settings:
            return
        staff_cid = settings.get("channel_map", {}).get("staff_withdrawals")
        if not staff_cid:
            return
        ch = member.guild.get_channel(int(staff_cid))
        if not isinstance(ch, discord.TextChannel):
            return

        inviter_str = f"<@{inviter_id}> (`{inviter_id}`)" if inviter_id else "Не определен"
        desc = (
            f"Зафиксирован вход участника, требующий внимания администрации.\n\n"
            f"  {DOTTED_PIPE_SYMBOL} **Новый участник:** {member.mention} (`{member.id}`)\n"
            f"  {DOTTED_PIPE_SYMBOL} **Предполагаемый пригласивший:** {inviter_str}\n"
            f"  {DOTTED_PIPE_SYMBOL} **Код ссылки:** `{invite_code or '—'}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Статус записи:** `{outcome}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Причина:** {reason or 'Не указана'}"
        )
        embed = create_monochrome_embed("КОНТРОЛЬ РЕФЕРАЛОВ  │  ПРОВЕРКА", desc, color=COLOR_MUTED_BORDER)
        try:
            await ch.send(embed=embed)
        except discord.HTTPException:
            pass

    @tasks.loop(seconds=300.0)
    async def referral_verification_loop(self) -> None:
        for guild in self.bot.guilds:
            if self.config.guild_id and guild.id != self.config.guild_id:
                continue
            try:
                confirmed_any = await self.process_pending_referrals_for_guild(guild)
                if confirmed_any:
                    await self.update_leaderboard_channel(guild)
            except Exception as exc:
                logger.error("Ошибка фоновой проверки рефералов для сервера %s: %s", guild.id, exc)

    @referral_verification_loop.before_loop
    async def before_verification_loop(self) -> None:
        await self.bot.wait_until_ready()

    async def process_pending_referrals_for_guild(self, guild: discord.Guild) -> bool:
        due_list = await self.db.get_due_pending_referrals(guild.id)
        if not due_list:
            return False

        confirmed_any = False
        for ref in due_list:
            invited_id = int(ref["invited_user_id"])
            referral_id = int(ref["id"])

            member = guild.get_member(invited_id)
            if member is None:
                try:
                    member = await guild.fetch_member(invited_id)
                except discord.NotFound:
                    member = None
                except discord.HTTPException:
                    continue

            if member is None or member.bot:
                await self.db.mark_member_left(guild.id, invited_id)
                continue

            ok, _ = await self.db.confirm_referral_and_reward(
                referral_id=referral_id,
                reward_micro_usdt=self.config.referral_reward_micro_usdt,
            )
            if ok:
                confirmed_any = True
                logger.info(
                    "Реферал #%d подтвержден (приглашенный: %d, пригласивший: %s, награда: %s).",
                    referral_id,
                    invited_id,
                    ref["inviter_user_id"],
                    format_usdt(self.config.referral_reward_micro_usdt),
                )

        return confirmed_any

    async def build_leaderboard_embed(self, guild: discord.Guild) -> discord.Embed:
        top_rows = await self.db.get_top_inviters(limit=15)
        if not top_rows:
            desc = (
                "Рейтинг приглашений пока пуст.\n\n"
                f"{BULLET_SYMBOL}Используйте команду `/ref`, чтобы получить персональную ссылку, "
                f"и получайте **{format_usdt(self.config.referral_reward_micro_usdt)}** за каждого подтвержденного участника."
            )
        else:
            lines: List[str] = []
            for idx, row in enumerate(top_rows, start=1):
                uid = int(row["user_id"])
                confirmed = int(row["confirmed_referrals"])
                earned_str = format_usdt(int(row["total_earned_micro_usdt"]))
                lines.append(
                    f"`{idx:02d}.` <@{uid}>  │  Подтверждено: **{confirmed}**  │  Начислено: `{earned_str}`"
                )
            desc = (
                f"**{BRAND_HEADER_PREFIX} ЛИДЕРЫ ПО ПОДТВЕРЖДЕННЫМ РЕФЕРАЛАМ**\n\n"
                + "\n".join(lines)
                + f"\n\n{BULLET_SYMBOL}Статистика учитывает только участников, пробывших на сервере не менее "
                f"**{self.config.referral_hold_hours} часов**."
            )

        return create_monochrome_embed("ТАБЛИЦА ЛИДЕРОВ  │  ТОП РЕФЕРАЛОВ", desc, color=COLOR_LIGHT_ACCENT)

    async def update_leaderboard_channel(self, guild: discord.Guild) -> None:
        settings = await self.db.get_guild_settings(guild.id)
        channel_map = settings.get("channel_map", {}) if settings else {}
        top_cid = channel_map.get("referral_top")

        channel: Optional[discord.TextChannel] = None
        if top_cid:
            ch = guild.get_channel(int(top_cid))
            if isinstance(ch, discord.TextChannel):
                channel = ch
        if channel is None:
            channel = discord.utils.find(
                lambda c: isinstance(c, discord.TextChannel) and c.name == "・топ-рефералов",
                guild.text_channels,
            )
        if channel is None:
            return

        embed = await self.build_leaderboard_embed(guild)
        msg_id = settings.get("leaderboard_message_id") if settings else None

        if msg_id:
            try:
                existing_msg = await channel.fetch_message(int(msg_id))
                await existing_msg.edit(embed=embed)
                return
            except discord.HTTPException:
                pass

        try:
            new_msg = await channel.send(embed=embed)
            await self.db.update_leaderboard_message_id(guild.id, new_msg.id)
        except discord.HTTPException as exc:
            logger.warning("Не удалось опубликовать лидерборд в %s: %s", channel.name, exc)

    @app_commands.command(
        name="ref",
        description="Получить персональную реферальную ссылку и краткую информацию о партнерской программе.",
    )
    async def ref_command(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Команда доступна только на сервере Discord.", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        user = interaction.user

        existing_inv = await self.db.get_user_active_invite(guild.id, user.id)
        invite_url: Optional[str] = None
        invite_code: Optional[str] = None
        current_uses: int = 0

        if existing_inv:
            code = str(existing_inv["invite_code"])
            try:
                guild_invites = await guild.invites()
                found = next((i for i in guild_invites if i.code == code), None)
                if found:
                    invite_code = found.code
                    invite_url = found.url
                    current_uses = int(found.uses or 0)
                    await self.db.update_invite_uses(invite_code, current_uses)
                else:
                    await self.db.deactivate_invite(code)
            except discord.HTTPException:
                invite_code = code
                invite_url = f"https://discord.gg/{code}"
                current_uses = int(existing_inv["uses"])

        if invite_url is None:
            settings = await self.db.get_guild_settings(guild.id)
            start_cid = settings.get("channel_map", {}).get("start_here") if settings else None
            target_ch: Optional[discord.TextChannel] = None
            if start_cid:
                ch = guild.get_channel(int(start_cid))
                if isinstance(ch, discord.TextChannel):
                    target_ch = ch
            if target_ch is None:
                target_ch = discord.utils.find(
                    lambda c: isinstance(c, discord.TextChannel) and c.name == "・начать-здесь",
                    guild.text_channels,
                )
            if target_ch is None and isinstance(interaction.channel, discord.TextChannel):
                target_ch = interaction.channel
            if target_ch is None and guild.text_channels:
                target_ch = guild.text_channels[0]

            if target_ch is None:
                await interaction.followup.send(
                    "Не найден подходящий текстовый канал для создания ссылки приглашения.",
                    ephemeral=True,
                )
                return

            try:
                created_invite = await target_ch.create_invite(
                    max_age=0,
                    max_uses=0,
                    unique=True,
                    reason=f"MAIN TEAM: Персональная реферальная ссылка для {user} ({user.id})",
                )
                invite_code = created_invite.code
                invite_url = created_invite.url
                current_uses = int(created_invite.uses or 0)
                await self.db.save_invitation_link(
                    invite_code=invite_code,
                    guild_id=guild.id,
                    inviter_id=user.id,
                    inviter_username=user.name,
                    inviter_display_name=user.display_name,
                    channel_id=target_ch.id,
                    uses=current_uses,
                    max_uses=0,
                )
                self._invite_cache.setdefault(guild.id, {})[invite_code] = current_uses
            except discord.HTTPException as exc:
                logger.error("Ошибка создания инвайта для %s: %s", user.id, exc)
                await interaction.followup.send(
                    "Не удалось создать ссылку приглашения. Проверьте права бота на создание приглашений (`Create Instant Invite`).",
                    ephemeral=True,
                )
                return

        stats = await self.db.get_user_referral_stats(
            guild.id, user.id, self.config.referral_reward_micro_usdt
        )

        desc = (
            f"**{BRAND_HEADER_PREFIX} ВАША ПЕРСОНАЛЬНАЯ ССЫЛКА**\n"
            f"`{invite_url}`\n\n"
            f"**{BRAND_HEADER_PREFIX} ВАША СТАТИСТИКА**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Переходов по ссылке (Discord API):** `{current_uses}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Подтверждено рефералов (24ч+):** `{stats['confirmed_count']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **На проверке (холд 24ч):** `{stats['pending_count']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Доступный баланс:** `{format_usdt(stats['available_micro_usdt'])}`\n\n"
            f"**{BRAND_HEADER_PREFIX} УСЛОВИЯ ПРОГРАММЫ**\n"
            f"  {DOTTED_PIPE_SYMBOL} Награда: **{format_usdt(self.config.referral_reward_micro_usdt)}** за каждого участника, "
            f"пробывшего на сервере не менее **{self.config.referral_hold_hours} часов**.\n"
            f"  {DOTTED_PIPE_SYMBOL} Минимальный вывод: **{format_usdt(self.config.min_withdrawal_micro_usdt)}** "
            f"(от **{self.config.min_confirmed_referrals_first_withdraw}** подтвержденных рефералов для первой выплаты).\n"
            f"  {DOTTED_PIPE_SYMBOL} Учет переходов выполняется через официальные механизмы Discord API; "
            "самоприглашения и дубликаты аккаунтов не оплачиваются."
        )
        embed = create_monochrome_embed("РЕФЕРАЛЬНЫЙ КАБИНЕТ  │  ССЫЛКА", desc, color=COLOR_LIGHT_ACCENT)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(
        name="balance",
        description="Проверить ваш доступный и ожидаемый баланс USDT, а также статистику рефералов.",
    )
    async def balance_command(self, interaction: discord.Interaction) -> None:
        if not interaction.guild:
            await interaction.response.send_message(
                "Команда доступна только на сервере Discord.", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)
        await self.process_pending_referrals_for_guild(interaction.guild)

        stats = await self.db.get_user_referral_stats(
            interaction.guild.id,
            interaction.user.id,
            self.config.referral_reward_micro_usdt,
        )

        desc = (
            f"Финансовая сводка аккаунта {interaction.user.mention}:\n\n"
            f"**{BRAND_HEADER_PREFIX} БАЛАНС USDT**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Доступно к выводу:** `{format_usdt(stats['available_micro_usdt'])}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Ожидает подтверждения (холд 24ч):** `{format_usdt(stats['pending_reward_micro_usdt'])}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Зарезервировано в заявках на вывод:** `{format_usdt(stats['reserved_micro_usdt'])}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Всего заработано за все время:** `{format_usdt(stats['total_earned_micro_usdt'])}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Всего выплачено:** `{format_usdt(stats['total_withdrawn_micro_usdt'])}`\n\n"
            f"**{BRAND_HEADER_PREFIX} СТАТИСТИКА ПРИГЛАШЕНИЙ**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Подтвержденные рефералы:** `{stats['confirmed_count']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Ожидающие рефералы (менее 24ч):** `{stats['pending_count']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Покинули сервер до 24ч:** `{stats['left_early_count']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **На ручной проверке:** `{stats['flagged_count']}`"
        )
        embed = create_monochrome_embed("БАЛАНС И СТАТИСТИКА РЕФЕРАЛОВ", desc, color=COLOR_LIGHT_ACCENT)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(
        name="top",
        description="Показать рейтинг лучших участников по количеству подтвержденных рефералов.",
    )
    async def top_command(self, interaction: discord.Interaction) -> None:
        if not interaction.guild:
            await interaction.response.send_message(
                "Команда доступна только на сервере Discord.", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=False)
        await self.process_pending_referrals_for_guild(interaction.guild)
        embed = await self.build_leaderboard_embed(interaction.guild)
        await interaction.followup.send(embed=embed)

    @app_commands.command(
        name="refhistory",
        description="Показать историю ваших реферальных начислений и заявок на вывод средств.",
    )
    async def refhistory_command(self, interaction: discord.Interaction) -> None:
        if not interaction.guild:
            await interaction.response.send_message(
                "Команда доступна только на сервере Discord.", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)
        history = await self.db.get_user_history(interaction.user.id, limit=8)
        rewards = history["rewards"]
        withdrawals = history["withdrawals"]

        if not rewards:
            rew_text = f"  {DOTTED_PIPE_SYMBOL} Начислений пока нет."
        else:
            rew_lines = []
            for r in rewards:
                amt = format_usdt(int(r["amount_micro_usdt"]))
                ts_str = format_timestamp_ru(int(r["created_at"]))
                invited_id = r["invited_user_id"]
                rew_lines.append(f"  {DOTTED_PIPE_SYMBOL} `+{amt}` — участник <@{invited_id}> ({ts_str})")
            rew_text = "\n".join(rew_lines)

        if not withdrawals:
            wd_text = f"  {DOTTED_PIPE_SYMBOL} Заявок на вывод пока нет."
        else:
            wd_lines = []
            for w in withdrawals:
                code = w["withdrawal_code"]
                amt = format_usdt(int(w["amount_micro_usdt"]))
                status = w["status"]
                net = w["network"]
                wallet_masked = mask_wallet_address(w["wallet_address"])
                extra = f" │ TxID: `{w['tx_hash']}`" if w.get("tx_hash") else ""
                if status == "REJECTED" and w.get("rejection_reason"):
                    extra = f" │ Причина: {w['rejection_reason']}"
                wd_lines.append(
                    f"  {DOTTED_PIPE_SYMBOL} `{code}` │ **{amt}** ({net}, `{wallet_masked}`) │ Статус: `{status}`{extra}"
                )
            wd_text = "\n".join(wd_lines)

        desc = (
            f"**{BRAND_HEADER_PREFIX} ПОСЛЕДНИЕ НАЧИСЛЕНИЯ НАГРАД**\n{rew_text}\n\n"
            f"**{BRAND_HEADER_PREFIX} ИСТОРИЯ ЗАЯВОК НА ВЫВОД**\n{wd_text}"
        )
        embed = create_monochrome_embed("ИСТОРИЯ ОПЕРАЦИЙ  │  РЕФЕРАЛЫ", desc)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(
        name="refadmin",
        description="[Админ] Сводная статистика реферальной системы, ожидающих подтверждений и подозрительных входов.",
    )
    async def refadmin_command(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Команда доступна только на сервере Discord.", ephemeral=True
            )
            return

        if not self._is_admin(interaction.user):
            await interaction.response.send_message(
                "Доступ запрещен. Команда `/refadmin` доступна только администраторам.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        await self.process_pending_referrals_for_guild(interaction.guild)
        summary = await self.db.get_referral_system_summary(interaction.guild.id)

        suspicious_list = summary["recent_suspicious"]
        if not suspicious_list:
            susp_text = f"  {DOTTED_PIPE_SYMBOL} Подозрительных или неопределенных записей не зафиксировано."
        else:
            s_lines = []
            for s in suspicious_list[:8]:
                inv_uid = s["invited_user_id"]
                inviter_uid = s["inviter_user_id"]
                st = s["status"]
                reason = s.get("suspicious_reason") or "—"
                inviter_label = f"<@{inviter_uid}>" if inviter_uid else "Не определен"
                s_lines.append(
                    f"  {DOTTED_PIPE_SYMBOL} Участник <@{inv_uid}> (от {inviter_label}) │ `{st}` │ {reason}"
                )
            susp_text = "\n".join(s_lines)

        desc = (
            f"**{BRAND_HEADER_PREFIX} ОБЩАЯ СТАТИСТИКА РЕФЕРАЛОВ**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Подтверждено (оплачено в баланс):** `{summary['confirmed_referrals']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **На удержании (холд 24ч):** `{summary['pending_referrals']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Вышли раньше 24ч:** `{summary['left_early_referrals']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Помечено как подозрительные (FLAGGED):** `{summary['flagged_referrals']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Источник не определен (UNRESOLVED):** `{summary['unresolved_referrals']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Отклонено (самоприглашения):** `{summary['rejected_referrals']}`\n\n"
            f"**{BRAND_HEADER_PREFIX} ФИНАНСОВЫЕ ПОКАЗАТЕЛИ ВЫПЛАТ**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Ожидают выплаты (заявки):** `{summary['pending_withdrawals_count']}` "
            f"на сумму `{format_usdt(summary['pending_withdrawals_micro'])}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Выплачено подтвержденных заявок:** `{summary['paid_withdrawals_count']}` "
            f"на сумму `{format_usdt(summary['paid_withdrawals_micro'])}`\n\n"
            f"**{BRAND_HEADER_PREFIX} ПОСЛЕДНИЕ ЗАПИСИ НА ПРОВЕРЕРКЕ**\n{susp_text}"
        )
        embed = create_monochrome_embed("АДМИНИСТРИРОВАНИЕ РЕФЕРАЛЬНОЙ СИСТЕМЫ", desc, color=COLOR_LIGHT_ACCENT)
        await interaction.followup.send(embed=embed, ephemeral=True)
