"""
Moderation utilities and anti-spam protection for MAIN TEAM Discord Bot.
Provides staff authorization checks, message sanitization, and moderation actions.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Dict, Tuple

import discord
from discord.ext import commands

from config import BotConfig
from database import Database

logger = logging.getLogger("main_team.moderation")

DISCORD_INVITE_REGEX = re.compile(
    r"(?:https?://)?(?:www\.)?(?:discord\.(?:gg|io|me|li)|discordapp\.com/invite|discord\.com/invite)/[a-zA-Z0-9-]+",
    re.IGNORECASE,
)


def is_staff_moderator(member: discord.abc.User | discord.Member, config: BotConfig) -> bool:
    """
    Check whether a member has Moderator, Admin, or Owner privileges.
    """
    if config.is_authorized_admin_id(member.id):
        return True
    if isinstance(member, discord.Member):
        if member.guild.owner_id == member.id or member.guild_permissions.administrator:
            return True
        if member.guild_permissions.manage_messages:
            return True
        for role in member.roles:
            if role.name in ("Owner", "Admin", "Moderator"):
                return True
    return False


class ModerationCog(commands.Cog):
    """
    Provides automatic anti-spam protection in member channels and staff moderation helpers.
    """

    def __init__(self, bot: commands.Bot, config: BotConfig, db: Database) -> None:
        self.bot = bot
        self.config = config
        self.db = db
        self._message_buckets: Dict[int, Tuple[float, int]] = {}

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild or not isinstance(message.author, discord.Member):
            return

        if is_staff_moderator(message.author, self.config):
            return

        if DISCORD_INVITE_REGEX.search(message.content):
            try:
                await message.delete()
                await message.channel.send(
                    f"{message.author.mention}, размещение сторонних приглашений Discord запрещено правилами **MAIN TEAM**.",
                    delete_after=10,
                )
                logger.info(
                    "Удалена сторонняя ссылка-приглашение от пользователя %s (%s) в канале %s.",
                    message.author,
                    message.author.id,
                    message.channel,
                )
                return
            except discord.HTTPException:
                pass

        now = time.monotonic()
        window_start, count = self._message_buckets.get(message.author.id, (now, 0))
        if now - window_start > 5.0:
            self._message_buckets[message.author.id] = (now, 1)
        else:
            count += 1
            self._message_buckets[message.author.id] = (window_start, count)
            if count > 6:
                try:
                    await message.delete()
                except discord.HTTPException:
                    pass
                if count == 7:
                    try:
                        await message.channel.send(
                            f"{message.author.mention}, пожалуйста, не отправляйте сообщения слишком часто.",
                            delete_after=8,
                        )
                    except discord.HTTPException:
                        pass
