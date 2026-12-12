"""
Service Marketplace Module for MAIN TEAM Discord Bot.
Implements the /service command for publishing structured service listings in #・чат-услуг
with anti-spam cooldowns, strict length validation, and moderator removal tools.
Never fabricates seller reputation or transaction guarantees.
"""

from __future__ import annotations

import logging
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from config import BotConfig
from database import Database
from moderation import is_staff_moderator
from ui import (
    BRAND_HEADER_PREFIX,
    BULLET_SYMBOL,
    COLOR_LIGHT_ACCENT,
    DOTTED_PIPE_SYMBOL,
    create_monochrome_embed,
)

logger = logging.getLogger("main_team.services")


class ModeratorListingView(discord.ui.View):
    """
    Attached to each published service listing so moderators can remove inappropriate offers
    directly with one click.
    """

    def __init__(self, cog: "ServiceMarketplaceCog", listing_code: str) -> None:
        super().__init__(timeout=None)
        self.cog = cog
        self.listing_code = listing_code

    @discord.ui.button(
        label="Удалить объявление (Модерация)",
        style=discord.ButtonStyle.secondary,
    )
    async def remove_listing_button(
        self, interaction: discord.Interaction, button: discord.ui.Button
    ) -> None:
        if not isinstance(interaction.user, discord.Member) or not is_staff_moderator(
            interaction.user, self.cog.config
        ):
            await interaction.response.send_message(
                "Удалять объявления могут только модераторы и администраторы **MAIN TEAM**.",
                ephemeral=True,
            )
            return

        ok, msg, _ = await self.cog.db.remove_service_listing(
            identifier=self.listing_code,
            moderator_user_id=interaction.user.id,
            reason="Удалено модератором через панель управления",
        )
        if not ok:
            await interaction.response.send_message(msg, ephemeral=True)
            return

        try:
            if interaction.message:
                await interaction.message.delete()
        except discord.HTTPException:
            pass

        await interaction.response.send_message(
            f"Объявление `{self.listing_code}` успешно удалено.", ephemeral=True
        )


class ServiceMarketplaceCog(commands.Cog):
    """
    Provides `/service` for publishing structured service offers in `#・чат-услуг`
    and `/service_remove` for staff moderation.
    """

    def __init__(self, bot: commands.Bot, config: BotConfig, db: Database) -> None:
        self.bot = bot
        self.config = config
        self.db = db

    @app_commands.command(
        name="service",
        description="Опубликовать форматированное объявление об услуге в канале #・чат-услуг.",
    )
    @app_commands.describe(
        title="Краткое и точное название услуги (от 5 до 100 символов)",
        description="Подробное описание услуги, условий и сроков (от 20 до 1000 символов)",
        price="Стоимость услуги (например: 25 USDT, от 15 USDT, Договорная)",
        contact="Контактные данные для связи (например: Discord ЛС или @username)",
    )
    async def service_command(
        self,
        interaction: discord.Interaction,
        title: str,
        description: str,
        price: str,
        contact: str,
    ) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Команда доступна только на сервере Discord.", ephemeral=True
            )
            return

        clean_title = title.strip()
        clean_desc = description.strip()
        clean_price = price.strip()
        clean_contact = contact.strip()

        if len(clean_title) < 5 or len(clean_title) > 100:
            await interaction.response.send_message(
                "Ошибка валидации: название услуги должно содержать от 5 до 100 символов.",
                ephemeral=True,
            )
            return

        if len(clean_desc) < 20 or len(clean_desc) > 1000:
            await interaction.response.send_message(
                "Ошибка валидации: описание услуги должно содержать от 20 до 1000 символов.",
                ephemeral=True,
            )
            return

        if len(clean_price) < 2 or len(clean_price) > 80:
            await interaction.response.send_message(
                "Ошибка валидации: укажите корректную стоимость (от 2 до 80 символов).",
                ephemeral=True,
            )
            return

        if len(clean_contact) < 3 or len(clean_contact) > 120:
            await interaction.response.send_message(
                "Ошибка валидации: укажите корректные контактные данные (от 3 до 120 символов).",
                ephemeral=True,
            )
            return

        if not is_staff_moderator(interaction.user, self.config):
            allowed, remaining = await self.db.check_service_cooldown(
                interaction.user.id, self.config.service_cooldown_seconds
            )
            if not allowed:
                mins = max(1, remaining // 60)
                await interaction.response.send_message(
                    f"Анти-спам защита: вы сможете опубликовать следующее объявление через **{mins} мин.**",
                    ephemeral=True,
                )
                return

        await interaction.response.defer(ephemeral=True)

        settings = await self.db.get_guild_settings(interaction.guild.id)
        service_cid = settings.get("channel_map", {}).get("services_chat") if settings else None
        target_ch: Optional[discord.TextChannel] = None
        if service_cid:
            ch = interaction.guild.get_channel(int(service_cid))
            if isinstance(ch, discord.TextChannel):
                target_ch = ch
        if target_ch is None:
            target_ch = discord.utils.find(
                lambda c: isinstance(c, discord.TextChannel) and c.name == "・чат-услуг",
                interaction.guild.text_channels,
            )

        if target_ch is None:
            await interaction.followup.send(
                "Канал `#・чат-услуг` не найден. Администратор должен сначала выполнить `/setup` или `/sync`.",
                ephemeral=True,
            )
            return

        listing = await self.db.create_service_listing(
            guild_id=interaction.guild.id,
            author_user_id=interaction.user.id,
            author_username=interaction.user.name,
            author_display_name=interaction.user.display_name,
            title=clean_title,
            description=clean_desc,
            price=clean_price,
            contact_info=clean_contact,
            channel_id=target_ch.id,
        )

        listing_code = listing["listing_code"]
        embed_desc = (
            f"**{BRAND_HEADER_PREFIX} ОПИСАНИЕ ПРЕДЛОЖЕНИЯ**\n"
            f"{clean_desc}\n\n"
            f"**{BRAND_HEADER_PREFIX} УСЛОВИЯ И КОНТАКТЫ**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Стоимость:** `{clean_price}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Контакты для связи:** `{clean_contact}`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Автор объявления:** {interaction.user.mention} (`{interaction.user.id}`)\n"
            f"  {DOTTED_PIPE_SYMBOL} **Код объявления:** `{listing_code}`\n\n"
            f"{BULLET_SYMBOL}*Уведомление: объявление размещено участником сообщества. "
            f"Сервер не присваивает автоматических статусов репутации и не выступает автоматическим гарантом сделок.*"
        )

        embed = create_monochrome_embed(
            f"УСЛУГА  │  {clean_title}",
            embed_desc,
            color=COLOR_LIGHT_ACCENT,
        )
        view = ModeratorListingView(self, listing_code)

        try:
            pub_msg = await target_ch.send(embed=embed, view=view)
            await self.db.set_service_listing_message(int(listing["id"]), target_ch.id, pub_msg.id)
        except discord.HTTPException as exc:
            logger.error("Ошибка публикации объявления в #・чат-услуг: %s", exc)
            await interaction.followup.send(
                "Не удалось опубликовать объявление в канале `#・чат-услуг`. Проверьте права бота.",
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            f"Ваше объявление `{listing_code}` успешно опубликовано в канале {target_ch.mention}.",
            ephemeral=True,
        )

    @app_commands.command(
        name="service_remove",
        description="[Модератор] Удалить объявление из канала услуг по его коду (например, S-00001).",
    )
    @app_commands.describe(
        listing_id="Код объявления (например, S-00001 или 1)",
        reason="Причина удаления объявления",
    )
    async def service_remove_command(
        self,
        interaction: discord.Interaction,
        listing_id: str,
        reason: str = "Нарушение правил публикации услуг",
    ) -> None:
        if not interaction.guild or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message(
                "Команда доступна только на сервере Discord.", ephemeral=True
            )
            return

        if not is_staff_moderator(interaction.user, self.config):
            await interaction.response.send_message(
                "Доступ запрещен. Команда доступна только модераторам и администраторам.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)
        ok, msg, listing = await self.db.remove_service_listing(
            identifier=listing_id,
            moderator_user_id=interaction.user.id,
            reason=reason,
        )
        if not ok or not listing:
            await interaction.followup.send(msg, ephemeral=True)
            return

        if listing.get("channel_id") and listing.get("message_id"):
            ch = interaction.guild.get_channel(int(listing["channel_id"]))
            if isinstance(ch, discord.TextChannel):
                try:
                    discord_msg = await ch.fetch_message(int(listing["message_id"]))
                    await discord_msg.delete()
                except discord.HTTPException:
                    pass

        await interaction.followup.send(
            f"Объявление `{listing['listing_code']}` удалено (причина: {reason}).",
            ephemeral=True,
        )
