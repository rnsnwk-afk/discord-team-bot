"""
Main Entry Point for MAIN TEAM Discord Bot.
Configures comprehensive logging (without exposing secrets), initializes SQLite (WAL mode),
registers Cogs and Slash Commands, handles global application command errors in Russian,
and ensures graceful shutdown and automatic reconnection on Android Termux.
"""

from __future__ import annotations

import asyncio
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import signal
import sys

import discord
from discord import app_commands
from discord.ext import commands

from config import BotConfig, load_config
from database import Database
from moderation import ModerationCog
from referrals import ReferralCog
from services import ServiceMarketplaceCog
from setup_server import ServerSetupCog
from ui import COLOR_MUTED_BORDER, create_monochrome_embed
from withdrawals import WithdrawalsCog


def setup_logging(log_level: str = "INFO") -> logging.Logger:
    """
    Configure console and rotating file logging suitable for Termux mobile storage.
    Never logs tokens or sensitive credentials.
    """
    Path("logs").mkdir(parents=True, exist_ok=True)
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)
    root_logger.handlers.clear()

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    file_handler = RotatingFileHandler(
        filename="logs/main_team_bot.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)

    logging.getLogger("discord").setLevel(logging.INFO)
    logging.getLogger("discord.http").setLevel(logging.WARNING)

    return logging.getLogger("main_team.bot")


class MainTeamBot(commands.Bot):
    """
    Production Discord Bot class for MAIN TEAM.
    """

    def __init__(self, config: BotConfig, db: Database) -> None:
        intents = discord.Intents.default()
        intents.guilds = True
        intents.members = True
        intents.invites = True
        intents.messages = True
        intents.message_content = True
        intents.voice_states = True

        super().__init__(
            command_prefix=commands.when_mentioned,
            intents=intents,
            help_command=None,
        )
        self.config = config
        self.db = db
        self.logger = logging.getLogger("main_team.bot")

    async def setup_hook(self) -> None:
        await self.db.connect()

        await self.add_cog(ServerSetupCog(self, self.config, self.db))
        await self.add_cog(ModerationCog(self, self.config, self.db))
        await self.add_cog(ReferralCog(self, self.config, self.db))
        await self.add_cog(WithdrawalsCog(self, self.config, self.db))
        await self.add_cog(ServiceMarketplaceCog(self, self.config, self.db))

        self.tree.on_error = self.on_app_command_error

        if self.config.guild_id > 0:
            guild_obj = discord.Object(id=self.config.guild_id)
            self.tree.copy_global_to(guild=guild_obj)
            try:
                synced = await self.tree.sync(guild=guild_obj)
                self.logger.info(
                    "Синхронизировано %d слэш-команд для сервера ID=%d.",
                    len(synced),
                    self.config.guild_id,
                )
            except discord.HTTPException as exc:
                self.logger.warning(
                    "Не удалось синхронизировать команды для сервера %d (проверьте GUILD_ID и присутствие бота на сервере): %s",
                    self.config.guild_id,
                    exc,
                )
                await self.tree.sync()
        else:
            await self.tree.sync()

    async def on_ready(self) -> None:
        if self.user:
            self.logger.info(
                "Бот MAIN TEAM запущен как %s (ID: %d). Подключено серверов: %d.",
                self.user,
                self.user.id,
                len(self.guilds),
            )
        activity = discord.Activity(
            type=discord.ActivityType.watching,
            name="MAIN TEAM  │  /help",
        )
        await self.change_presence(status=discord.Status.online, activity=activity)

    async def on_app_command_error(
        self,
        interaction: discord.Interaction,
        error: app_commands.AppCommandError,
    ) -> None:
        if isinstance(error, app_commands.CommandOnCooldown):
            msg = f"Пожалуйста, подождите `{error.retry_after:.1f} сек.` перед повторным использованием этой команды."
        elif isinstance(error, app_commands.MissingPermissions):
            msg = "У вас недостаточно прав для выполнения этой команды."
        elif isinstance(error, app_commands.CheckFailure):
            msg = "Доступ к данной команде ограничен."
        else:
            self.logger.exception("Необработанная ошибка в слэш-команде: %s", error)
            msg = "Произошла внутренняя ошибка при обработке команды. Информация записана в журнал."

        embed = create_monochrome_embed("ОШИБКА ВЫПОЛНЕНИЯ КОМАНДЫ", msg, color=COLOR_MUTED_BORDER)
        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except discord.HTTPException:
            pass

    async def close(self) -> None:
        self.logger.info("Завершение работы бота MAIN TEAM...")
        await self.db.close()
        await super().close()


async def run_bot() -> None:
    config = load_config(require_token=True)
    logger = setup_logging(config.log_level)

    db = Database(config.database_path)
    bot = MainTeamBot(config=config, db=db)

    loop = asyncio.get_running_loop()

    def _signal_handler() -> None:
        logger.info("Получен сигнал остановки (SIGINT/SIGTERM). Выполняется корректное закрытие...")
        asyncio.create_task(bot.close())

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _signal_handler)
        except NotImplementedError:
            pass

    try:
        async with bot:
            await bot.start(config.discord_token, reconnect=True)
    finally:
        await db.close()


if __name__ == "__main__":
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        pass
    except RuntimeError as cfg_err:
        print(f"\n[ОШИБКА ЗАПУСКА] {cfg_err}\n", file=sys.stderr)
        sys.exit(1)
