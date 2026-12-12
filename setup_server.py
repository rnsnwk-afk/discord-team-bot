"""
Automatic Discord server configuration, role creation, permission matrix,
and welcome system for MAIN TEAM Bot.
Implements /setup, /sync, /status, and /help commands.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional, Tuple

import discord
from discord import app_commands
from discord.ext import commands

from config import (
    BotConfig,
    ROLE_SPECS,
    SERVER_STRUCTURE,
    format_usdt,
)
from database import Database
from ui import (
    BRAND_HEADER_PREFIX,
    BULLET_SYMBOL,
    COLOR_LIGHT_ACCENT,
    COLOR_MUTED_BORDER,
    DOTTED_PIPE_SYMBOL,
    build_channel_initial_embeds,
    build_channel_initial_files,
    create_monochrome_embed,
)

logger = logging.getLogger("main_team.setup_server")


def build_role_permissions(role_key: str) -> discord.Permissions:
    """
    Construct the exact Discord permission set for each role in MAIN TEAM.
    Strictly avoids granting Administrator permission to ordinary roles.
    """
    perms = discord.Permissions.none()

    if role_key in ("owner", "admin"):
        perms.update(
            view_channel=True,
            manage_channels=True,
            manage_roles=True,
            manage_guild=True,
            view_audit_log=True,
            kick_members=True,
            ban_members=True,
            moderate_members=True,
            manage_messages=True,
            manage_threads=True,
            send_messages=True,
            send_messages_in_threads=True,
            embed_links=True,
            attach_files=True,
            read_message_history=True,
            mention_everyone=True,
            use_external_emojis=True,
            add_reactions=True,
            connect=True,
            speak=True,
            mute_members=True,
            deafen_members=True,
            move_members=True,
            use_voice_activation=True,
            create_instant_invite=True,
            use_application_commands=True,
        )
        return perms

    if role_key == "moderator":
        perms.update(
            view_channel=True,
            kick_members=True,
            moderate_members=True,
            manage_messages=True,
            manage_threads=True,
            view_audit_log=True,
            send_messages=True,
            send_messages_in_threads=True,
            embed_links=True,
            attach_files=True,
            read_message_history=True,
            add_reactions=True,
            connect=True,
            speak=True,
            mute_members=True,
            move_members=True,
            use_voice_activation=True,
            create_instant_invite=True,
            use_application_commands=True,
        )
        return perms

    if role_key == "support":
        perms.update(
            view_channel=True,
            send_messages=True,
            send_messages_in_threads=True,
            embed_links=True,
            attach_files=True,
            read_message_history=True,
            add_reactions=True,
            connect=True,
            speak=True,
            use_voice_activation=True,
            create_instant_invite=True,
            use_application_commands=True,
        )
        return perms

    if role_key == "bot":
        perms.update(
            view_channel=True,
            manage_channels=True,
            manage_roles=True,
            manage_guild=True,
            manage_messages=True,
            send_messages=True,
            send_messages_in_threads=True,
            embed_links=True,
            attach_files=True,
            read_message_history=True,
            add_reactions=True,
            create_instant_invite=True,
            connect=True,
            speak=True,
            use_application_commands=True,
        )
        return perms

    # Default: "member" role (never receives Administrator or moderation permissions)
    perms.update(
        view_channel=True,
        send_messages=True,
        send_messages_in_threads=True,
        read_message_history=True,
        add_reactions=True,
        connect=True,
        speak=True,
        use_voice_activation=True,
        create_instant_invite=True,
        use_application_commands=True,
    )
    return perms


def build_channel_overwrites(
    guild: discord.Guild,
    roles: Dict[str, discord.Role],
    access_mode: str,
) -> Dict[discord.abc.Snowflake, discord.PermissionOverwrite]:
    """
    Build fine-grained channel permission overwrites for each access_mode.
    """
    overwrites: Dict[discord.abc.Snowflake, discord.PermissionOverwrite] = {}

    everyone_role = guild.default_role
    owner_role = roles.get("owner")
    admin_role = roles.get("admin")
    mod_role = roles.get("moderator")
    support_role = roles.get("support")
    member_role = roles.get("member")
    bot_role = roles.get("bot")

    if bot_role:
        overwrites[bot_role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            embed_links=True,
            attach_files=True,
            manage_messages=True,
            manage_channels=True,
            read_message_history=True,
            create_instant_invite=True,
        )
    if guild.me:
        overwrites[guild.me] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            embed_links=True,
            attach_files=True,
            manage_messages=True,
            manage_channels=True,
            read_message_history=True,
            create_instant_invite=True,
        )

    if access_mode == "staff_only":
        overwrites[everyone_role] = discord.PermissionOverwrite(view_channel=False)
        if member_role:
            overwrites[member_role] = discord.PermissionOverwrite(view_channel=False)
        if support_role:
            overwrites[support_role] = discord.PermissionOverwrite(view_channel=False)
        if mod_role:
            overwrites[mod_role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=False,
                read_message_history=True,
            )
        for r in (owner_role, admin_role):
            if r:
                overwrites[r] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    embed_links=True,
                    attach_files=True,
                    read_message_history=True,
                    manage_messages=True,
                )
        return overwrites

    if access_mode in ("read_only", "staff_announce"):
        overwrites[everyone_role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=False,
            create_public_threads=False,
            create_private_threads=False,
            send_messages_in_threads=False,
            add_reactions=True,
            read_message_history=True,
        )
        if member_role:
            overwrites[member_role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=False,
                create_public_threads=False,
                create_private_threads=False,
                send_messages_in_threads=False,
                add_reactions=True,
                read_message_history=True,
            )
        for r in (mod_role, support_role):
            if r:
                overwrites[r] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=False,
                    read_message_history=True,
                )
        for r in (owner_role, admin_role):
            if r:
                overwrites[r] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    embed_links=True,
                    attach_files=True,
                    mention_everyone=True,
                    manage_messages=True,
                    read_message_history=True,
                )
        return overwrites

    if access_mode == "profits_chat":
        overwrites[everyone_role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            send_messages_in_threads=True,
            add_reactions=True,
            use_application_commands=True,
            attach_files=True,
            embed_links=True,
            read_message_history=True,
        )
        if member_role:
            overwrites[member_role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                attach_files=True,
                embed_links=True,
                add_reactions=True,
                read_message_history=True,
                mention_everyone=False,
            )
        for r in (owner_role, admin_role, mod_role):
            if r:
                overwrites[r] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    attach_files=True,
                    embed_links=True,
                    manage_messages=True,
                    read_message_history=True,
                )
        return overwrites

    if access_mode in ("member_chat", "service_chat"):
        overwrites[everyone_role] = discord.PermissionOverwrite(
            view_channel=True,
            send_messages=True,
            send_messages_in_threads=True,
            add_reactions=True,
            use_application_commands=True,
            attach_files=(access_mode == "service_chat"),
            embed_links=(access_mode == "service_chat"),
            read_message_history=True,
        )
        if member_role:
            overwrites[member_role] = discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                embed_links=(access_mode == "service_chat"),
                attach_files=(access_mode == "service_chat"),
                add_reactions=True,
                read_message_history=True,
                mention_everyone=False,
                use_application_commands=True,
            )
        for r in (owner_role, admin_role, mod_role, support_role):
            if r:
                overwrites[r] = discord.PermissionOverwrite(
                    view_channel=True,
                    send_messages=True,
                    embed_links=True,
                    attach_files=True,
                    manage_messages=(r in (owner_role, admin_role, mod_role)),
                    read_message_history=True,
                )
        return overwrites

    if access_mode == "voice_all":
        overwrites[everyone_role] = discord.PermissionOverwrite(
            view_channel=True,
            connect=False,
        )
        if member_role:
            overwrites[member_role] = discord.PermissionOverwrite(
                view_channel=True,
                connect=True,
                speak=True,
                use_voice_activation=True,
            )
        for r in (owner_role, admin_role, mod_role, support_role):
            if r:
                overwrites[r] = discord.PermissionOverwrite(
                    view_channel=True,
                    connect=True,
                    speak=True,
                    mute_members=(r in (owner_role, admin_role, mod_role)),
                    move_members=(r in (owner_role, admin_role, mod_role)),
                )
        return overwrites

    return overwrites


class ServerSetupCog(commands.Cog):
    """
    Handles automatic server setup (/setup), structural synchronization (/sync),
    operational health reporting (/status), command directory (/help),
    and the member welcome system.
    """

    def __init__(self, bot: commands.Bot, config: BotConfig, db: Database) -> None:
        self.bot = bot
        self.config = config
        self.db = db
        self._setup_lock = asyncio.Lock()

    def is_authorized_admin(self, member: discord.abc.User | discord.Member) -> bool:
        """
        Check if a user is authorized to execute administrative commands.
        """
        if self.config.is_authorized_admin_id(member.id):
            return True
        if isinstance(member, discord.Member):
            if member.guild.owner_id == member.id:
                return True
            if member.guild_permissions.administrator:
                return True
            for role in member.roles:
                if role.name in ("Owner", "Admin"):
                    return True
        return False

    async def _ensure_roles(
        self,
        guild: discord.Guild,
    ) -> Tuple[Dict[str, discord.Role], List[str], List[str]]:
        roles_by_key: Dict[str, discord.Role] = {}
        created_names: List[str] = []
        existing_names: List[str] = []

        existing_by_name = {r.name.lower(): r for r in guild.roles}

        try:
            everyone_perms = discord.Permissions.none()
            everyone_perms.update(
                view_channel=True,
                read_message_history=True,
                use_application_commands=True,
                create_instant_invite=True,
            )
            await guild.default_role.edit(
                permissions=everyone_perms,
                reason="MAIN TEAM: Базовая настройка прав @everyone",
            )
        except discord.HTTPException as exc:
            logger.warning("Не удалось обновить права роли @everyone: %s", exc)

        for spec in ROLE_SPECS:
            key = str(spec["key"])
            name = str(spec["name"])
            color_val = int(spec["color"])  # type: ignore
            hoist = bool(spec["hoist"])
            mentionable = bool(spec["mentionable"])
            target_perms = build_role_permissions(key)

            role = existing_by_name.get(name.lower())
            if role is None:
                try:
                    role = await guild.create_role(
                        name=name,
                        permissions=target_perms,
                        color=discord.Color(color_val),
                        hoist=hoist,
                        mentionable=mentionable,
                        reason=f"MAIN TEAM Setup: Создание роли {name}",
                    )
                    created_names.append(name)
                    await asyncio.sleep(0.35)
                except discord.HTTPException as exc:
                    logger.error("Ошибка создания роли %s: %s", name, exc)
                    continue
            else:
                existing_names.append(name)
                try:
                    await role.edit(
                        permissions=target_perms,
                        color=discord.Color(color_val),
                        hoist=hoist,
                        mentionable=mentionable,
                        reason=f"MAIN TEAM Sync: Синхронизация прав роли {name}",
                    )
                    await asyncio.sleep(0.25)
                except discord.Forbidden:
                    logger.warning("Недостаточно прав (иерархия ролей) для редактирования роли %s.", name)
                except discord.HTTPException as exc:
                    logger.warning("Ошибка обновления роли %s: %s", name, exc)

            roles_by_key[key] = role

        owner_role = roles_by_key.get("owner")
        if owner_role and self.config.owner_id:
            owner_member = guild.get_member(self.config.owner_id)
            if owner_member is None:
                try:
                    owner_member = await guild.fetch_member(self.config.owner_id)
                except discord.HTTPException:
                    owner_member = None
            if owner_member and owner_role not in owner_member.roles:
                try:
                    await owner_member.add_roles(
                        owner_role,
                        reason="MAIN TEAM Setup: Назначение роли Owner владельцу сервера",
                    )
                except discord.HTTPException as exc:
                    logger.warning("Не удалось назначить роль Owner владельцу (%s): %s", self.config.owner_id, exc)

        bot_role = roles_by_key.get("bot")
        if bot_role and guild.me and bot_role not in guild.me.roles:
            try:
                await guild.me.add_roles(bot_role, reason="MAIN TEAM Setup: Назначение системной роли Bot")
            except discord.HTTPException as exc:
                logger.warning("Не удалось назначить роль Bot самому боту: %s", exc)

        return roles_by_key, created_names, existing_names

    async def _ensure_categories_and_channels(
        self,
        guild: discord.Guild,
        roles: Dict[str, discord.Role],
        populate_initial_messages: bool = True,
    ) -> Dict[str, Any]:
        created_categories: List[str] = []
        existing_categories: List[str] = []
        created_channels: List[str] = []
        existing_channels: List[str] = []

        category_map: Dict[str, int] = {}
        channel_map: Dict[str, int] = {}
        channel_objects: Dict[str, discord.abc.GuildChannel] = {}

        for cat_position, cat_spec in enumerate(SERVER_STRUCTURE):
            category = discord.utils.find(
                lambda c, target=cat_spec.name: c.name.strip().lower() == target.strip().lower(),
                guild.categories,
            )
            if category is None:
                category = await guild.create_category(
                    name=cat_spec.name,
                    position=cat_position,
                    reason=f"MAIN TEAM Setup: Создание категории {cat_spec.name}",
                )
                created_categories.append(cat_spec.name)
                await asyncio.sleep(0.35)
            else:
                existing_categories.append(cat_spec.name)

            category_map[cat_spec.key] = category.id

            for ch_position, ch_spec in enumerate(cat_spec.channels):
                overwrites = build_channel_overwrites(guild, roles, ch_spec.access_mode)

                if ch_spec.kind == "text":
                    channel = discord.utils.find(
                        lambda c, target=ch_spec.name: isinstance(c, discord.TextChannel)
                        and c.name.strip().lower() == target.strip().lower(),
                        category.text_channels,
                    )
                    if channel is None:
                        channel = discord.utils.find(
                            lambda c, target=ch_spec.name: isinstance(c, discord.TextChannel)
                            and c.name.strip().lower() == target.strip().lower(),
                            guild.text_channels,
                        )

                    if channel is None:
                        channel = await guild.create_text_channel(
                            name=ch_spec.name,
                            category=category,
                            position=ch_position,
                            topic=ch_spec.topic,
                            slowmode_delay=ch_spec.slowmode_delay,
                            overwrites=overwrites,
                            reason=f"MAIN TEAM Setup: Создание текстового канала {ch_spec.name}",
                        )
                        created_channels.append(ch_spec.name)
                        await asyncio.sleep(0.4)
                    else:
                        existing_channels.append(ch_spec.name)
                        try:
                            await channel.edit(
                                category=category,
                                topic=ch_spec.topic,
                                slowmode_delay=ch_spec.slowmode_delay,
                                overwrites=overwrites,
                                reason=f"MAIN TEAM Sync: Обновление прав и описания канала {ch_spec.name}",
                            )
                            await asyncio.sleep(0.25)
                        except discord.HTTPException as exc:
                            logger.warning("Не удалось обновить параметры канала %s: %s", ch_spec.name, exc)

                    channel_map[ch_spec.key] = channel.id
                    channel_objects[ch_spec.key] = channel

                elif ch_spec.kind == "voice":
                    vchannel = discord.utils.find(
                        lambda c, target=ch_spec.name: isinstance(c, discord.VoiceChannel)
                        and c.name.strip().lower() == target.strip().lower(),
                        category.voice_channels,
                    )
                    if vchannel is None:
                        vchannel = discord.utils.find(
                            lambda c, target=ch_spec.name: isinstance(c, discord.VoiceChannel)
                            and c.name.strip().lower() == target.strip().lower(),
                            guild.voice_channels,
                        )

                    if vchannel is None:
                        vchannel = await guild.create_voice_channel(
                            name=ch_spec.name,
                            category=category,
                            position=ch_position,
                            overwrites=overwrites,
                            reason=f"MAIN TEAM Setup: Создание голосового канала {ch_spec.name}",
                        )
                        created_channels.append(ch_spec.name)
                        await asyncio.sleep(0.4)
                    else:
                        existing_channels.append(ch_spec.name)
                        try:
                            await vchannel.edit(
                                category=category,
                                overwrites=overwrites,
                                reason=f"MAIN TEAM Sync: Обновление прав голосового канала {ch_spec.name}",
                            )
                            await asyncio.sleep(0.25)
                        except discord.HTTPException as exc:
                            logger.warning("Не удалось обновить голосовой канал %s: %s", ch_spec.name, exc)

                    channel_map[ch_spec.key] = vchannel.id
                    channel_objects[ch_spec.key] = vchannel

        channel_mentions: Dict[str, str] = {}
        for key, ch_obj in channel_objects.items():
            if isinstance(ch_obj, discord.TextChannel):
                channel_mentions[key] = ch_obj.mention

        populated_messages = 0
        if populate_initial_messages:
            for cat_spec in SERVER_STRUCTURE:
                for ch_spec in cat_spec.channels:
                    if ch_spec.kind != "text":
                        continue
                    ch_obj = channel_objects.get(ch_spec.key)
                    if not isinstance(ch_obj, discord.TextChannel):
                        continue

                    embeds = build_channel_initial_embeds(ch_spec.key, channel_mentions)
                    if not embeds:
                        continue

                    has_bot_message = False
                    try:
                        async for msg in ch_obj.history(limit=15):
                            if self.bot.user and msg.author.id == self.bot.user.id:
                                has_bot_message = True
                                break
                    except discord.HTTPException as exc:
                        logger.warning("Не удалось проверить историю канала %s: %s", ch_obj.name, exc)

                    if not has_bot_message:
                        files = build_channel_initial_files(ch_spec.key)
                        try:
                            await ch_obj.send(embeds=embeds, files=files)
                            populated_messages += 1
                            await asyncio.sleep(0.4)
                        except discord.HTTPException as exc:
                            logger.error("Ошибка публикации стартового сообщения в %s: %s", ch_obj.name, exc)
                        finally:
                            for file in files:
                                file.close()

        return {
            "category_map": category_map,
            "channel_map": channel_map,
            "created_categories": created_categories,
            "existing_categories": existing_categories,
            "created_channels": created_channels,
            "existing_channels": existing_channels,
            "populated_messages": populated_messages,
        }

    async def execute_full_setup(self, guild: discord.Guild, actor_id: int, action_label: str = "SETUP") -> discord.Embed:
        async with self._setup_lock:
            roles_by_key, created_roles, existing_roles = await self._ensure_roles(guild)
            struct_res = await self._ensure_categories_and_channels(
                guild, roles_by_key, populate_initial_messages=True
            )

            role_ids = {k: r.id for k, r in roles_by_key.items()}
            await self.db.save_guild_settings(
                guild_id=guild.id,
                role_ids=role_ids,
                channel_map=struct_res["channel_map"],
                category_map=struct_res["category_map"],
            )
            await self.db.log_admin_action(
                guild_id=guild.id,
                admin_user_id=actor_id,
                action_type=action_label,
                target_id=str(guild.id),
                details=(
                    f"Создано ролей: {len(created_roles)}, категорий: {len(struct_res['created_categories'])}, "
                    f"каналов: {len(struct_res['created_channels'])}"
                ),
            )

            ref_cog = self.bot.get_cog("ReferralCog")
            if ref_cog and hasattr(ref_cog, "update_leaderboard_channel"):
                try:
                    await ref_cog.update_leaderboard_channel(guild)  # type: ignore
                except Exception as exc:
                    logger.warning("Не удалось инициализировать сообщение лидерборда: %s", exc)
            if ref_cog and hasattr(ref_cog, "cache_guild_invites"):
                try:
                    await ref_cog.cache_guild_invites(guild)  # type: ignore
                except Exception as exc:
                    logger.warning("Не удалось обновить кэш инвайтов: %s", exc)

            desc = (
                f"Конфигурация инфраструктуры сервера **{guild.name}** успешно завершена.\n\n"
                f"**{BRAND_HEADER_PREFIX} СВОДКА ВЫПОЛНЕННЫХ ОПЕРАЦИЙ**\n"
                f"  {DOTTED_PIPE_SYMBOL} **Создано новых ролей:** `{len(created_roles)}` "
                f"(проверено существующих: `{len(existing_roles)}`)\n"
                f"  {DOTTED_PIPE_SYMBOL} **Создано новых категорий:** `{len(struct_res['created_categories'])}` "
                f"(проверено существующих: `{len(struct_res['existing_categories'])}`)\n"
                f"  {DOTTED_PIPE_SYMBOL} **Создано новых каналов:** `{len(struct_res['created_channels'])}` "
                f"(проверено существующих: `{len(struct_res['existing_channels'])}`)\n"
                f"  {DOTTED_PIPE_SYMBOL} **Опубликовано информационных блоков:** `{struct_res['populated_messages']}`\n\n"
                f"**{BRAND_HEADER_PREFIX} СТАТУС БЕЗОПАСНОСТИ**\n"
                f"{BULLET_SYMBOL}Права доступа для информационных, обучающих и служебных разделов синхронизированы.\n"
                f"{BULLET_SYMBOL}Обычным участникам (`Member`) закрыта возможность публикации в новостных и обучающих каналах."
            )
            return create_monochrome_embed("КОНФИГУРАЦИЯ СЕРВЕРА ЗАВЕРШЕНА", desc, color=COLOR_LIGHT_ACCENT)

    @app_commands.command(
        name="setup",
        description="[Админ] Автоматическая настройка структуры сервера, ролей, прав и информационных каналов.",
    )
    async def setup_command(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Команда доступна только внутри сервера Discord.", ephemeral=True
            )
            return

        if not self.is_authorized_admin(interaction.user):
            await interaction.response.send_message(
                "Доступ запрещен. Команда `/setup` доступна только владельцу и уполномоченным администраторам.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            embed = await self.execute_full_setup(interaction.guild, interaction.user.id, action_label="SETUP")
            await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as exc:
            logger.exception("Критическая ошибка при выполнении /setup:")
            err_embed = create_monochrome_embed(
                "ОШИБКА НАСТРОЙКИ СЕРВЕРА",
                f"Во время выполнения `/setup` произошла ошибка:\n`{exc}`\n\n"
                "Убедитесь, что роль бота находится выше остальных ролей в настройках сервера и имеет права на управление каналами и ролями.",
                color=COLOR_MUTED_BORDER,
            )
            await interaction.followup.send(embed=err_embed, ephemeral=True)

    @app_commands.command(
        name="sync",
        description="[Админ] Проверить структуру сервера и восстановить недостающие категории, каналы или роли.",
    )
    async def sync_command(self, interaction: discord.Interaction) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Команда доступна только внутри сервера Discord.", ephemeral=True
            )
            return

        if not self.is_authorized_admin(interaction.user):
            await interaction.response.send_message(
                "Доступ запрещен. Команда `/sync` доступна только администраторам.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            embed = await self.execute_full_setup(interaction.guild, interaction.user.id, action_label="SYNC")
            await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as exc:
            logger.exception("Ошибка при выполнении /sync:")
            await interaction.followup.send(
                f"Ошибка синхронизации структуры сервера: `{exc}`", ephemeral=True
            )

    @app_commands.command(
        name="status",
        description="Показать технический статус бота, доступность базы данных и статистику сервера.",
    )
    async def status_command(self, interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        db_ok = await self.db.is_healthy()
        guild = interaction.guild
        guild_id = guild.id if guild else self.config.guild_id
        summary = await self.db.get_referral_system_summary(guild_id)
        latency_ms = round(self.bot.latency * 1000) if self.bot.latency else 0

        desc = (
            f"**{BRAND_HEADER_PREFIX} СОСТОЯНИЕ СИСТЕМЫ**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Статус бота:** `Активен (Online)`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Задержка Discord Gateway:** `{latency_ms} мс`\n"
            f"  {DOTTED_PIPE_SYMBOL} **База данных SQLite (WAL):** `{'Доступна' if db_ok else 'Ошибка соединения'}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Подключенный сервер:** `{guild.name if guild else 'Не определен'}` (`{guild_id}`)\n"
            f"  {DOTTED_PIPE_SYMBOL} **Участников на сервере:** `{guild.member_count if guild else '—'}`\n\n"
            f"**{BRAND_HEADER_PREFIX} ОПЕРАЦИОННАЯ СВОДКА**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Подтвержденных рефералов:** `{summary['confirmed_referrals']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Рефералов на холде (24ч):** `{summary['pending_referrals']}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Активных заявок на вывод:** `{summary['pending_withdrawals_count']}` "
            f"(`{format_usdt(summary['pending_withdrawals_micro'])}`)\n"
            f"  {DOTTED_PIPE_SYMBOL} **Выплачено всего:** `{format_usdt(summary['paid_withdrawals_micro'])}` "
            f"(`{summary['paid_withdrawals_count']}` транзакций)"
        )
        embed = create_monochrome_embed("СТАТУС СИСТЕМЫ MAIN TEAM", desc)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(
        name="help",
        description="Справочник доступных команд бота MAIN TEAM.",
    )
    async def help_command(self, interaction: discord.Interaction) -> None:
        is_admin = isinstance(interaction.user, discord.Member) and self.is_authorized_admin(interaction.user)

        member_cmds = (
            f"  {DOTTED_PIPE_SYMBOL} `/ref` — получить личную реферальную ссылку и краткую статистику.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/balance` — проверить баланс USDT (доступно, в ожидании, статистика рефералов).\n"
            f"  {DOTTED_PIPE_SYMBOL} `/top` — таблица лидеров по количеству подтвержденных приглашений.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/refhistory` — история начислений наград и заявок на вывод средств.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/withdraw` — создать заявку на вывод средств в USDT (от 10.00 USDT).\n"
            f"  {DOTTED_PIPE_SYMBOL} `/service` — опубликовать объявление в канале услуг `#・чат-услуг`.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/status` — проверить состояние бота и базы данных.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/help` — открыть данный справочник команд."
        )

        desc = f"**{BRAND_HEADER_PREFIX} КОМАНДЫ УЧАСТНИКА**\n{member_cmds}"

        if is_admin:
            admin_cmds = (
                f"  {DOTTED_PIPE_SYMBOL} `/setup` — полная автоматическая настройка категорий, каналов и ролей сервера.\n"
                f"  {DOTTED_PIPE_SYMBOL} `/sync` — проверка структуры сервера и создание недостающих элементов без дублирования.\n"
                f"  {DOTTED_PIPE_SYMBOL} `/refadmin` — расширенная статистика реферальной системы и подозрительных инвайтов.\n"
                f"  {DOTTED_PIPE_SYMBOL} `/withdrawals` — просмотр и управление очередью заявок на вывод USDT.\n"
                f"  {DOTTED_PIPE_SYMBOL} `/approve` — подтвердить выплату по заявке с указанием хеша транзакции (TxID).\n"
                f"  {DOTTED_PIPE_SYMBOL} `/reject` — отклонить заявку на вывод с возвратом средств на баланс участника.\n"
                f"  {DOTTED_PIPE_SYMBOL} `/service_remove` — удалить объявление из маркетплейса услуг (для модераторов и админов)."
            )
            desc += f"\n\n**{BRAND_HEADER_PREFIX} КОМАНДЫ АДМИНИСТРАЦИИ И МОДЕРАЦИИ**\n{admin_cmds}"

        embed = create_monochrome_embed("СПРАВОЧНИК КОМАНД  │  MAIN TEAM", desc)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    async def handle_new_member_welcome(self, member: discord.Member) -> None:
        if member.bot:
            return

        guild = member.guild
        settings = await self.db.get_guild_settings(guild.id)

        member_role: Optional[discord.Role] = None
        if settings and settings.get("member_role_id"):
            member_role = guild.get_role(int(settings["member_role_id"]))
        if member_role is None:
            member_role = discord.utils.find(lambda r: r.name.lower() == "member", guild.roles)

        if member_role and member_role not in member.roles:
            try:
                await member.add_roles(member_role, reason="MAIN TEAM: Автоматическая выдача роли Member новому участнику")
            except discord.HTTPException as exc:
                logger.warning("Не удалось выдать роль Member участнику %s: %s", member.id, exc)

        channel_map = settings.get("channel_map", {}) if settings else {}

        def _mention(key: str, fallback: str) -> str:
            cid = channel_map.get(key)
            if cid:
                ch = guild.get_channel(int(cid))
                if ch:
                    return ch.mention
            found = discord.utils.find(lambda c: c.name == fallback.lstrip("#"), guild.text_channels)
            return found.mention if found else fallback

        ch_start = _mention("start_here", "#・начать-здесь")
        ch_manual = _mention("main_manual", "#・основной-мануал")
        ch_services = _mention("services_chat", "#・чат-услуг")
        ch_ref_prog = _mention("referral_program", "#・реферальная-программа")
        ch_invite = _mention("invite_friend", "#・пригласить-друга")

        welcome_desc = (
            f"Приветствуем на сервере **MAIN TEAM**, {member.mention}.\n\n"
            f"**{BRAND_HEADER_PREFIX} ОСНОВНЫЕ РАЗДЕЛЫ СЕРВЕРА**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Навигация и правила:** {ch_start}\n"
            f"  {DOTTED_PIPE_SYMBOL} **Базовое обучение:** {ch_manual}\n"
            f"  {DOTTED_PIPE_SYMBOL} **Маркетплейс услуг:** {ch_services}\n\n"
            f"**{BRAND_HEADER_PREFIX} ПАРТНЕРСКАЯ ПРОГРАММА (USDT)**\n"
            f"{BULLET_SYMBOL}Приглашайте участников по личной ссылке (команда `/ref` в {ch_invite}) и получайте "
            f"**0.50 USDT** за каждого подтвержденного участника, оставшегося на сервере более 24 часов. "
            f"Подробные условия доступны в {ch_ref_prog}.\n\n"
            f"{BULLET_SYMBOL}Рекомендуем начать работу с изучения руководства в {ch_manual}."
        )
        embed = create_monochrome_embed("НОВЫЙ УЧАСТНИК СООБЩЕСТВА", welcome_desc)

        target_channel: Optional[discord.TextChannel] = None
        chat_cid = channel_map.get("general_chat")
        if chat_cid:
            ch = guild.get_channel(int(chat_cid))
            if isinstance(ch, discord.TextChannel):
                target_channel = ch
        if target_channel is None:
            target_channel = discord.utils.find(
                lambda c: isinstance(c, discord.TextChannel) and c.name == "・общение",
                guild.text_channels,
            )

        if target_channel is not None:
            try:
                await target_channel.send(content=member.mention, embed=embed)
            except discord.HTTPException as exc:
                logger.warning("Не удалось отправить приветствие в канал %s: %s", target_channel.name, exc)
