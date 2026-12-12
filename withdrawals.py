"""
USDT Withdrawal Request & Manual Administration Module for MAIN TEAM Discord Bot.
Implements atomic fund reservation, wallet address validation, interactive staff review
buttons/modals, and commands: /withdraw, /withdrawals, /approve, /reject.
Never performs automated blockchain transfers or stores private keys.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import discord
from discord import app_commands
from discord.ext import commands

from config import (
    BotConfig,
    SUPPORTED_NETWORKS,
    format_usdt,
    mask_wallet_address,
    parse_usdt_to_micro,
    validate_tx_hash,
    validate_wallet_address,
)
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

logger = logging.getLogger("main_team.withdrawals")


class ApproveWithdrawalModal(discord.ui.Modal, title="Подтверждение выплаты USDT"):
    """Modal for administrators to enter the transaction hash (TxID) when approving a payout."""

    tx_hash_input = discord.ui.TextInput(
        label="Хеш транзакции (TxID / Transaction Hash)",
        placeholder="Укажите хеш выполненного перевода...",
        min_length=16,
        max_length=128,
        required=True,
    )

    def __init__(self, cog: "WithdrawalsCog", withdrawal_id: int) -> None:
        super().__init__()
        self.cog = cog
        self.withdrawal_id = withdrawal_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.handle_approve_action(
            interaction=interaction,
            withdrawal_id=self.withdrawal_id,
            tx_hash_raw=str(self.tx_hash_input.value),
        )


class RejectWithdrawalModal(discord.ui.Modal, title="Отклонение заявки на вывод"):
    """Modal for administrators to provide a reason when rejecting a payout request."""

    reason_input = discord.ui.TextInput(
        label="Причина отклонения заявки",
        style=discord.TextStyle.paragraph,
        placeholder="Укажите причину отклонения (средства вернутся на баланс участника)...",
        min_length=3,
        max_length=400,
        required=True,
    )

    def __init__(self, cog: "WithdrawalsCog", withdrawal_id: int) -> None:
        super().__init__()
        self.cog = cog
        self.withdrawal_id = withdrawal_id

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.handle_reject_action(
            interaction=interaction,
            withdrawal_id=self.withdrawal_id,
            reason=str(self.reason_input.value),
        )


class StaffWithdrawalControlView(discord.ui.View):
    """
    Interactive staff control buttons attached to withdrawal notifications in #・заявки-на-вывод.
    """

    def __init__(self, cog: "WithdrawalsCog", withdrawal_id: int) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.withdrawal_id = withdrawal_id

    async def _check_admin(self, interaction: discord.Interaction) -> bool:
        if not isinstance(interaction.user, discord.Member) or not self.cog.is_admin(interaction.user):
            await interaction.response.send_message(
                "Доступ запрещен. Управление выплатами доступно только уполномоченным администраторам.",
                ephemeral=True,
            )
            return False
        return True

    @discord.ui.button(
        label="В обработку (PROCESSING)",
        style=discord.ButtonStyle.secondary,
    )
    async def processing_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._check_admin(interaction):
            return
        ok, msg, updated = await self.cog.db.mark_withdrawal_processing(
            self.withdrawal_id, interaction.user.id
        )
        if not ok or not updated:
            await interaction.response.send_message(msg, ephemeral=True)
            return

        embed = self.cog.build_staff_withdrawal_embed(updated)
        await interaction.response.edit_message(embed=embed, view=self)

    @discord.ui.button(
        label="Подтвердить выплату (TxID)",
        style=discord.ButtonStyle.secondary,
    )
    async def approve_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._check_admin(interaction):
            return
        await interaction.response.send_modal(ApproveWithdrawalModal(self.cog, self.withdrawal_id))

    @discord.ui.button(
        label="Отклонить заявку",
        style=discord.ButtonStyle.danger,
    )
    async def reject_button(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._check_admin(interaction):
            return
        await interaction.response.send_modal(RejectWithdrawalModal(self.cog, self.withdrawal_id))


class WithdrawalsCog(commands.Cog):
    """
    Manages user withdrawal requests (/withdraw) and manual administrator payout workflows
    (/withdrawals, /approve, /reject).
    """

    def __init__(self, bot: commands.Bot, config: BotConfig, db: Database) -> None:
        self.bot = bot
        self.config = config
        self.db = db

    def is_admin(self, member: discord.abc.User | discord.Member) -> bool:
        if self.config.is_authorized_admin_id(member.id):
            return True
        if isinstance(member, discord.Member):
            if member.guild.owner_id == member.id or member.guild_permissions.administrator:
                return True
            for r in member.roles:
                if r.name in ("Owner", "Admin"):
                    return True
        return False

    def build_staff_withdrawal_embed(self, req: Dict[str, Any]) -> discord.Embed:
        code = req["withdrawal_code"]
        uid = int(req["user_id"])
        amt_str = format_usdt(int(req["amount_micro_usdt"]))
        net = req["network"]
        net_label = SUPPORTED_NETWORKS.get(net, net)
        wallet = req["wallet_address"]
        status = req["status"]
        created_str = format_timestamp_ru(int(req["created_at"]))

        extra_lines = ""
        if req.get("processed_by"):
            extra_lines += f"\n  {DOTTED_PIPE_SYMBOL} **Администратор:** <@{req['processed_by']}>"
        if req.get("tx_hash"):
            extra_lines += f"\n  {DOTTED_PIPE_SYMBOL} **Хеш транзакции (TxID):** `{req['tx_hash']}`"
        if req.get("rejection_reason"):
            extra_lines += f"\n  {DOTTED_PIPE_SYMBOL} **Причина отклонения:** {req['rejection_reason']}"

        desc = (
            f"**{BRAND_HEADER_PREFIX} ДЕТАЛИ ЗАЯВКИ {code} (ID: #{req['id']})**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Заявитель:** <@{uid}> (`{uid}`)\n"
            f"  {DOTTED_PIPE_SYMBOL} **Сумма к выплате:** **{amt_str}**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Платежная сеть:** `{net_label}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Реквизиты кошелька (полные):** `{wallet}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Текущий статус:** `{status}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Создана:** {created_str}"
            f"{extra_lines}\n\n"
            f"{BULLET_SYMBOL}Для подтверждения используйте кнопку ниже или команду:\n"
            f"`/approve id:{code} tx_hash:<хеш_транзакции>`"
        )
        color = COLOR_LIGHT_ACCENT if status in ("PENDING", "PROCESSING") else COLOR_MUTED_BORDER
        return create_monochrome_embed(f"ЗАЯВКА НА ВЫВОД  │  {code}", desc, color=color)

    async def handle_approve_action(
        self,
        interaction: discord.Interaction,
        withdrawal_id: int,
        tx_hash_raw: str,
    ) -> None:
        valid_tx, cleaned_or_err = validate_tx_hash(tx_hash_raw)
        if not valid_tx:
            await interaction.response.send_message(cleaned_or_err, ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True)
        ok, msg, updated = await self.db.approve_withdrawal(
            withdrawal_id=withdrawal_id,
            admin_user_id=interaction.user.id,
            tx_hash=cleaned_or_err,
        )
        if not ok or not updated:
            await interaction.followup.send(f"Ошибка подтверждения: {msg}", ephemeral=True)
            return

        guild = interaction.guild
        if guild:
            await self._update_staff_card_if_present(guild, updated)
            await self._publish_verified_payout_announcement(guild, updated)
            await self._notify_user_dm(guild, updated, approved=True)

        await interaction.followup.send(
            f"Выплата по заявке **{updated['withdrawal_code']}** успешно подтверждена (TxID: `{updated['tx_hash']}`). "
            "Официальный отчет опубликован в канале выплат.",
            ephemeral=True,
        )

    async def handle_reject_action(
        self,
        interaction: discord.Interaction,
        withdrawal_id: int,
        reason: str,
    ) -> None:
        await interaction.response.defer(ephemeral=True)
        ok, msg, updated = await self.db.reject_withdrawal(
            withdrawal_id=withdrawal_id,
            admin_user_id=interaction.user.id,
            reason=reason,
        )
        if not ok or not updated:
            await interaction.followup.send(f"Ошибка отклонения: {msg}", ephemeral=True)
            return

        guild = interaction.guild
        if guild:
            await self._update_staff_card_if_present(guild, updated)
            await self._notify_user_dm(guild, updated, approved=False)

        await interaction.followup.send(
            f"Заявка **{updated['withdrawal_code']}** отклонена. Зарезервированные средства возвращены на баланс участника.",
            ephemeral=True,
        )

    async def _update_staff_card_if_present(self, guild: discord.Guild, req: Dict[str, Any]) -> None:
        msg_id = req.get("staff_message_id")
        if not msg_id:
            return
        settings = await self.db.get_guild_settings(guild.id)
        staff_cid = settings.get("channel_map", {}).get("staff_withdrawals") if settings else None
        if not staff_cid:
            return
        ch = guild.get_channel(int(staff_cid))
        if not isinstance(ch, discord.TextChannel):
            return
        try:
            staff_msg = await ch.fetch_message(int(msg_id))
            embed = self.build_staff_withdrawal_embed(req)
            await staff_msg.edit(embed=embed, view=None)
        except discord.HTTPException:
            pass

    async def _publish_verified_payout_announcement(self, guild: discord.Guild, req: Dict[str, Any]) -> None:
        settings = await self.db.get_guild_settings(guild.id)
        channel_map = settings.get("channel_map", {}) if settings else {}

        code = req["withdrawal_code"]
        uid = int(req["user_id"])
        amt_str = format_usdt(int(req["amount_micro_usdt"]))
        net = req["network"]
        masked_wallet = mask_wallet_address(req["wallet_address"])
        tx_hash = req["tx_hash"]
        paid_at_str = format_timestamp_ru(req.get("processed_at"))

        desc = (
            f"Администрацией **MAIN TEAM** выполнена и подтверждена реферальная выплата.\n\n"
            f"  {DOTTED_PIPE_SYMBOL} **Номер заявки:** `{code}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Получатель:** <@{uid}>\n"
            f"  {DOTTED_PIPE_SYMBOL} **Сумма выплаты:** **{amt_str}**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Сеть:** `{SUPPORTED_NETWORKS.get(net, net)}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Кошелек получателя (маскирован):** `{masked_wallet}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Хеш транзакции (TxID):** `{tx_hash}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Дата проведения:** {paid_at_str}"
        )
        embed = create_monochrome_embed("ПОДТВЕРЖДЕННАЯ ВЫПЛАТА USDT", desc, color=COLOR_LIGHT_ACCENT)

        for ch_key, fallback_name in (
            ("referral_payouts", "・реферальные-выплаты"),
            ("payouts", "・выплаты"),
        ):
            target_ch: Optional[discord.TextChannel] = None
            cid = channel_map.get(ch_key)
            if cid:
                c = guild.get_channel(int(cid))
                if isinstance(c, discord.TextChannel):
                    target_ch = c
            if target_ch is None:
                target_ch = discord.utils.find(
                    lambda c, n=fallback_name: isinstance(c, discord.TextChannel) and c.name == n,
                    guild.text_channels,
                )
            if target_ch is not None:
                try:
                    await target_ch.send(embed=embed)
                except discord.HTTPException as exc:
                    logger.warning("Не удалось опубликовать отчет о выплате в %s: %s", target_ch.name, exc)

    async def _notify_user_dm(self, guild: discord.Guild, req: Dict[str, Any], approved: bool) -> None:
        uid = int(req["user_id"])
        member = guild.get_member(uid)
        if member is None:
            return
        code = req["withdrawal_code"]
        amt_str = format_usdt(int(req["amount_micro_usdt"]))
        if approved:
            desc = (
                f"Ваша заявка на вывод **{code}** на сумму **{amt_str}** успешно выполнена администрацией **MAIN TEAM**.\n\n"
                f"  {DOTTED_PIPE_SYMBOL} **Сеть:** `{req['network']}`\n"
                f"  {DOTTED_PIPE_SYMBOL} **Хеш транзакции (TxID):** `{req['tx_hash']}`"
            )
            title = "ВЫПЛАТА ПОДТВЕРЖДЕНА"
        else:
            desc = (
                f"Ваша заявка на вывод **{code}** на сумму **{amt_str}** была отклонена администрацией.\n\n"
                f"  {DOTTED_PIPE_SYMBOL} **Причина:** {req.get('rejection_reason') or 'Не указана'}\n"
                f"  {DOTTED_PIPE_SYMBOL} **Статус средств:** Полная сумма (`{amt_str}`) возвращена на ваш доступный баланс."
            )
            title = "ЗАЯВКА НА ВЫВОД ОТКЛОНЕНА"

        embed = create_monochrome_embed(title, desc)
        try:
            await member.send(embed=embed)
        except discord.HTTPException:
            pass

    @app_commands.command(
        name="withdraw",
        description="Подать заявку на вывод заработанных USDT (минимум 10.00 USDT).",
    )
    @app_commands.describe(
        network="Выберите платежную сеть для получения USDT",
        wallet_address="Адрес вашего криптокошелька в выбранной сети",
        amount="Сумма вывода в USDT (по умолчанию — весь доступный баланс или укажите число от 10)",
    )
    @app_commands.choices(
        network=[
            app_commands.Choice(name="TRON (TRC-20)", value="TRC20"),
            app_commands.Choice(name="BNB Smart Chain (BEP-20)", value="BEP20"),
            app_commands.Choice(name="TON Network (USDT-TON)", value="TON"),
            app_commands.Choice(name="Polygon (POS)", value="POLYGON"),
            app_commands.Choice(name="Arbitrum One", value="ARBITRUM"),
            app_commands.Choice(name="Ethereum (ERC-20)", value="ERC20"),
        ]
    )
    async def withdraw_command(
        self,
        interaction: discord.Interaction,
        network: app_commands.Choice[str],
        wallet_address: str,
        amount: Optional[str] = None,
    ) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Команда доступна только на сервере Discord.", ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)

        ref_cog = self.bot.get_cog("ReferralCog")
        if ref_cog and hasattr(ref_cog, "process_pending_referrals_for_guild"):
            await ref_cog.process_pending_referrals_for_guild(interaction.guild)  # type: ignore

        is_valid_wallet, normalized_or_error = validate_wallet_address(network.value, wallet_address)
        if not is_valid_wallet:
            await interaction.followup.send(normalized_or_error, ephemeral=True)
            return

        stats = await self.db.get_user_referral_stats(
            interaction.guild.id,
            interaction.user.id,
            self.config.referral_reward_micro_usdt,
        )
        available_micro = int(stats["available_micro_usdt"])

        if amount is None or not amount.strip():
            requested_micro = available_micro
        else:
            try:
                requested_micro = parse_usdt_to_micro(amount)
            except ValueError as exc:
                await interaction.followup.send(str(exc), ephemeral=True)
                return

        if requested_micro < self.config.min_withdrawal_micro_usdt:
            await interaction.followup.send(
                f"Минимальная сумма для вывода составляет **{format_usdt(self.config.min_withdrawal_micro_usdt)}**.\n"
                f"Ваш текущий доступный баланс: `{format_usdt(available_micro)}`.",
                ephemeral=True,
            )
            return

        ok, msg, created_req = await self.db.create_withdrawal_request(
            guild_id=interaction.guild.id,
            user_id=interaction.user.id,
            username=interaction.user.name,
            display_name=interaction.user.display_name,
            amount_micro_usdt=requested_micro,
            network=network.value,
            wallet_address=normalized_or_error,
            min_withdrawal_micro_usdt=self.config.min_withdrawal_micro_usdt,
            min_confirmed_refs_first_withdraw=self.config.min_confirmed_referrals_first_withdraw,
        )

        if not ok or not created_req:
            await interaction.followup.send(f"Не удалось создать заявку: {msg}", ephemeral=True)
            return

        settings = await self.db.get_guild_settings(interaction.guild.id)
        staff_cid = settings.get("channel_map", {}).get("staff_withdrawals") if settings else None
        staff_ch: Optional[discord.TextChannel] = None
        if staff_cid:
            c = interaction.guild.get_channel(int(staff_cid))
            if isinstance(c, discord.TextChannel):
                staff_ch = c
        if staff_ch is None:
            staff_ch = discord.utils.find(
                lambda c: isinstance(c, discord.TextChannel) and c.name == "・заявки-на-вывод",
                interaction.guild.text_channels,
            )

        if staff_ch is not None:
            try:
                staff_embed = self.build_staff_withdrawal_embed(created_req)
                view = StaffWithdrawalControlView(self, int(created_req["id"]))
                staff_msg = await staff_ch.send(embed=staff_embed, view=view)
                await self.db.set_withdrawal_staff_message(int(created_req["id"]), staff_msg.id)
            except discord.HTTPException as exc:
                logger.error("Не удалось отправить уведомление о заявке в канал администрации: %s", exc)

        new_available_micro = available_micro - requested_micro
        user_desc = (
            f"Ваша заявка на вывод средств успешно зарегистрирована и передана администрации на ручную обработку.\n\n"
            f"**{BRAND_HEADER_PREFIX} ПАРАМЕТРЫ ЗАЯВКИ**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Номер заявки:** `{created_req['withdrawal_code']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Запрошенная сумма:** **{format_usdt(requested_micro)}**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Сеть:** `{SUPPORTED_NETWORKS.get(network.value, network.value)}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Кошелек:** `{normalized_or_error}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Статус:** `PENDING (Ожидает обработки)`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Остаток доступного баланса:** `{format_usdt(new_available_micro)}`"
        )
        embed = create_monochrome_embed("ЗАЯВКА НА ВЫВОД СОЗДАНА", user_desc, color=COLOR_LIGHT_ACCENT)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(
        name="withdrawals",
        description="[Админ] Показать список активных заявок на вывод USDT (PENDING / PROCESSING).",
    )
    async def withdrawals_command(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Команда доступна только на сервере Discord.", ephemeral=True
            )
            return

        if not self.is_admin(interaction.user):
            await interaction.response.send_message(
                "Доступ запрещен. Команда `/withdrawals` доступна только администраторам.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        pending = await self.db.get_pending_withdrawals(interaction.guild.id, limit=20)

        if not pending:
            embed = create_monochrome_embed(
                "ОЧЕРЕДЬ ЗАЯВОК НА ВЫВОД",
                "Активных заявок на вывод средств в данный момент нет.",
            )
            await interaction.followup.send(embed=embed, ephemeral=True)
            return

        lines: List[str] = []
        for req in pending:
            code = req["withdrawal_code"]
            uid = req["user_id"]
            amt = format_usdt(int(req["amount_micro_usdt"]))
            net = req["network"]
            wallet = req["wallet_address"]
            st = req["status"]
            ts = format_timestamp_ru(int(req["created_at"]))
            lines.append(
                f"**{code}** (ID: `{req['id']}`) │ `{st}` │ **{amt}**\n"
                f"  {DOTTED_PIPE_SYMBOL} Участник: <@{uid}> (`{uid}`)\n"
                f"  {DOTTED_PIPE_SYMBOL} Сеть: `{net}` │ Кошелек: `{wallet}`\n"
                f"  {DOTTED_PIPE_SYMBOL} Создана: {ts}"
            )

        desc = (
            f"**{BRAND_HEADER_PREFIX} АКТИВНЫЕ ЗАЯВКИ ({len(pending)})**\n\n"
            + "\n\n".join(lines)
            + f"\n\n{BULLET_SYMBOL}Для подтверждения выполните: `/approve id:<код_или_ID> tx_hash:<TxID>`\n"
            f"{BULLET_SYMBOL}Для отклонения выполните: `/reject id:<код_или_ID> reason:<причина>`"
        )
        embed = create_monochrome_embed("УПРАВЛЕНИЕ ЗАЯВКАМИ НА ВЫВОД", desc, color=COLOR_LIGHT_ACCENT)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(
        name="approve",
        description="[Админ] Подтвердить выполненную вручную выплату по заявке с указанием хеша транзакции (TxID).",
    )
    @app_commands.describe(
        id="Номер заявки (например, W-00001 или 1)",
        tx_hash="Хеш транзакции (TxID) выполненного перевода",
    )
    async def approve_command(
        self,
        interaction: discord.Interaction,
        id: str,
        tx_hash: str,
    ) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Команда доступна только на сервере Discord.", ephemeral=True
            )
            return

        if not self.is_admin(interaction.user):
            await interaction.response.send_message(
                "Доступ запрещен. Команда `/approve` доступна только администраторам.",
                ephemeral=True,
            )
            return

        req = await self.db.get_withdrawal_by_id_or_code(id)
        if not req:
            await interaction.response.send_message(
                f"Заявка с идентификатором «{id}» не найдена.", ephemeral=True
            )
            return

        await self.handle_approve_action(
            interaction=interaction,
            withdrawal_id=int(req["id"]),
            tx_hash_raw=tx_hash,
        )

    @app_commands.command(
        name="reject",
        description="[Админ] Отклонить заявку на вывод и вернуть зарезервированные средства на баланс участника.",
    )
    @app_commands.describe(
        id="Номер заявки (например, W-00001 или 1)",
        reason="Причина отклонения заявки",
    )
    async def reject_command(
        self,
        interaction: discord.Interaction,
        id: str,
        reason: str,
    ) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Команда доступна только на сервере Discord.", ephemeral=True
            )
            return

        if not self.is_admin(interaction.user):
            await interaction.response.send_message(
                "Доступ запрещен. Команда `/reject` доступна только администраторам.",
                ephemeral=True,
            )
            return

        req = await self.db.get_withdrawal_by_id_or_code(id)
        if not req:
            await interaction.response.send_message(
                f"Заявка с идентификатором «{id}» не найдена.", ephemeral=True
            )
            return

        await self.handle_reject_action(
            interaction=interaction,
            withdrawal_id=int(req["id"]),
            reason=reason,
        )
