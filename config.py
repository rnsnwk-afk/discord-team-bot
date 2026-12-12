"""
Configuration module for MAIN TEAM Discord Bot.
Loads environment variables, validates settings, and defines exact server structure,
role definitions, monetary constants, and wallet validation logic.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from dotenv import load_dotenv

# Load environment variables from .env file if present
load_dotenv()

# Monetary precision: 1 USDT = 1,000,000 micro-USDT
MICRO_USDT_FACTOR: int = 1_000_000
DECIMAL_MICRO_FACTOR: Decimal = Decimal("1000000")
DECIMAL_CENT_QUANTIZE: Decimal = Decimal("0.01")


def format_usdt(micro_amount: int) -> str:
    """
    Format integer micro-USDT into a clean human-readable USDT string (e.g. '12.50 USDT').
    Uses exact Decimal arithmetic and never uses binary floating-point.
    """
    dec_val = (Decimal(micro_amount) / DECIMAL_MICRO_FACTOR).quantize(
        DECIMAL_CENT_QUANTIZE, rounding=ROUND_DOWN
    )
    return f"{dec_val:.2f} USDT"


def parse_usdt_to_micro(amount_str: str) -> int:
    """
    Parse a user-provided USDT string (e.g. '10', '12.5', '12,50') into integer micro-USDT.
    Raises ValueError if invalid, negative, zero, or has more than 2 decimal places.
    """
    cleaned = amount_str.strip().replace(",", ".").replace("USDT", "").strip()
    if not cleaned:
        raise ValueError("Сумма не указана.")
    try:
        dec_val = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError("Некорректный формат суммы. Используйте числа, например: 10 или 12.5") from exc

    if dec_val <= Decimal("0"):
        raise ValueError("Сумма вывода должна быть больше нуля.")

    # Ensure at most 2 decimal places for clean accounting
    if dec_val.as_tuple().exponent < -2:
        raise ValueError("Укажите сумму с точностью не более двух знаков после запятой (например: 10.50).")

    micro = int((dec_val * DECIMAL_MICRO_FACTOR).to_integral_exact(rounding=ROUND_DOWN))
    return micro


# Supported payout networks and strict format validators
SUPPORTED_NETWORKS: Dict[str, str] = {
    "TRC20": "TRON (TRC-20)",
    "BEP20": "BNB Smart Chain (BEP-20)",
    "TON": "TON Network (USDT-TON)",
    "ERC20": "Ethereum (ERC-20)",
    "POLYGON": "Polygon (POS)",
    "ARBITRUM": "Arbitrum One",
}

WALLET_PATTERNS: Dict[str, re.Pattern[str]] = {
    # TRON TRC-20 addresses start with T and have 34 Base58 characters
    "TRC20": re.compile(r"^T[1-9A-HJ-NP-Za-km-z]{33}$"),
    # EVM-compatible networks (0x followed by 40 hex chars)
    "BEP20": re.compile(r"^0x[a-fA-F0-9]{40}$"),
    "ERC20": re.compile(r"^0x[a-fA-F0-9]{40}$"),
    "POLYGON": re.compile(r"^0x[a-fA-F0-9]{40}$"),
    "ARBITRUM": re.compile(r"^0x[a-fA-F0-9]{40}$"),
    # TON user-friendly (EQ/UQ + 46 base64url chars, 48 total) or raw 0:... format
    "TON": re.compile(r"^(?:(?:EQ|UQ)[A-Za-z0-9_-]{46}|0:[a-fA-F0-9]{64})$"),
}

TX_HASH_PATTERN: re.Pattern[str] = re.compile(r"^[A-Za-z0-9_=-]{16,128}$")


def validate_wallet_address(network: str, address: str) -> Tuple[bool, str]:
    """
    Validate a destination wallet address against the selected payment network.
    Returns (is_valid, error_or_normalized_address).
    """
    net_key = network.strip().upper()
    addr = address.strip()

    if net_key not in SUPPORTED_NETWORKS:
        valid_nets = ", ".join(SUPPORTED_NETWORKS.keys())
        return False, f"Неподдерживаемая сеть «{network}». Доступные сети: {valid_nets}."

    pattern = WALLET_PATTERNS.get(net_key)
    if not pattern or not pattern.match(addr):
        hints = {
            "TRC20": "Адрес TRC-20 должен начинаться с символа «T» и содержать ровно 34 символа.",
            "BEP20": "Адрес BEP-20 должен начинаться с «0x» и содержать 42 шестнадцатеричных символа.",
            "ERC20": "Адрес ERC-20 должен начинаться с «0x» и содержать 42 шестнадцатеричных символа.",
            "POLYGON": "Адрес Polygon должен начинаться с «0x» и содержать 42 шестнадцатеричных символа.",
            "ARBITRUM": "Адрес Arbitrum должен начинаться с «0x» и содержать 42 шестнадцатеричных символа.",
            "TON": "Адрес TON должен начинаться с «EQ» или «UQ» (48 символов) либо быть в формате «0:...».",
        }
        return False, f"Неверный формат кошелька для сети {SUPPORTED_NETWORKS[net_key]}. {hints.get(net_key, '')}"

    return True, addr


def mask_wallet_address(address: str) -> str:
    """
    Mask a cryptocurrency wallet address for safe display in public channels.
    Example: 'TXyz1234567890abcdefghijklmnop9876' -> 'TXyz12...9876'
    """
    clean = address.strip()
    if len(clean) <= 12:
        return "***"
    return f"{clean[:6]}...{clean[-4:]}"


def validate_tx_hash(tx_hash: str) -> Tuple[bool, str]:
    """
    Validate a transaction hash or identifier provided by an administrator.
    """
    cleaned = tx_hash.strip()
    if "/" in cleaned:
        parts = [p for p in cleaned.split("/") if p]
        if parts:
            cleaned = parts[-1].split("?")[0]

    if not TX_HASH_PATTERN.match(cleaned):
        return (
            False,
            "Некорректный формат хеша транзакции (TxID). Укажите корректный идентификатор транзакции (от 16 до 128 символов).",
        )
    return True, cleaned


# Exact role hierarchy (from highest to lowest)
ROLE_SPECS: List[Dict[str, object]] = [
    {
        "key": "owner",
        "name": "Owner",
        "color": 0xFFFFFF,
        "hoist": True,
        "mentionable": False,
        "description": "Владелец сообщества MAIN TEAM",
    },
    {
        "key": "admin",
        "name": "Admin",
        "color": 0xD4D4D8,
        "hoist": True,
        "mentionable": False,
        "description": "Администрация сообщества MAIN TEAM",
    },
    {
        "key": "moderator",
        "name": "Moderator",
        "color": 0xA1A1AA,
        "hoist": True,
        "mentionable": True,
        "description": "Модерация сообщества MAIN TEAM",
    },
    {
        "key": "support",
        "name": "Support",
        "color": 0x71717A,
        "hoist": True,
        "mentionable": True,
        "description": "Поддержка участников MAIN TEAM",
    },
    {
        "key": "bot",
        "name": "Bot",
        "color": 0x52525B,
        "hoist": False,
        "mentionable": False,
        "description": "Системные боты MAIN TEAM",
    },
    {
        "key": "member",
        "name": "Member",
        "color": 0x3F3F46,
        "hoist": False,
        "mentionable": False,
        "description": "Участник сообщества MAIN TEAM",
    },
]


@dataclass(frozen=True)
class ChannelSpec:
    """Specification for a server channel to be created/synchronized."""
    key: str
    name: str
    kind: str  # "text" or "voice"
    topic: str
    access_mode: str  # "read_only", "staff_announce", "member_chat", "service_chat", "profits_chat", "staff_only", "voice_all"
    slowmode_delay: int = 0


@dataclass(frozen=True)
class CategorySpec:
    """Specification for a server category and its ordered channels."""
    key: str
    name: str
    channels: List[ChannelSpec]


# Exact required server structure preserving names, category order, and channel order.
SERVER_STRUCTURE: List[CategorySpec] = [
    CategorySpec(
        key="info",
        name="━━ ИНФОРМАЦИЯ",
        channels=[
            ChannelSpec(
                key="start_here",
                name="・начать-здесь",
                kind="text",
                topic="Навигация по сообществу MAIN TEAM, правила и стартовая информация для новых участников.",
                access_mode="read_only",
            ),
            ChannelSpec(
                key="news",
                name="・новости",
                kind="text",
                topic="Официальные объявления, обновления проекта и важные уведомления MAIN TEAM.",
                access_mode="staff_announce",
            ),
            ChannelSpec(
                key="general_chat",
                name="・общение",
                kind="text",
                topic="Общий чат участников сообщества MAIN TEAM. Соблюдайте культуру общения.",
                access_mode="member_chat",
                slowmode_delay=5,
            ),
        ],
    ),
    CategorySpec(
        key="tools",
        name="━━ ИНСТРУМЕНТЫ",
        channels=[
            ChannelSpec(
                key="not_coin_otc",
                name="・not-coin-otc",
                kind="text",
                topic="",
                access_mode="read_only",
            ),
            ChannelSpec(
                key="lolz_otc",
                name="・lolz-otc",
                kind="text",
                topic="",
                access_mode="read_only",
            ),
            ChannelSpec(
                key="blum_otc",
                name="・blum-otc",
                kind="text",
                topic="",
                access_mode="read_only",
            ),
            ChannelSpec(
                key="offers",
                name="・оферы",
                kind="text",
                topic="Оферы, условия работы и обновления.",
                access_mode="read_only",
            ),
            ChannelSpec(
                key="parsers_trackers",
                name="・парсеры-трекеры",
                kind="text",
                topic="Инструменты, парсеры, трекеры, документация и обновления.",
                access_mode="read_only",
            ),
            ChannelSpec(
                key="buy_flash",
                name="・купить-флеш",
                kind="text",
                topic="Информационный раздел продукта «Флеш». Официальные условия и обновления.",
                access_mode="read_only",
            ),
            ChannelSpec(
                key="services_chat",
                name="・чат-услуг",
                kind="text",
                topic="Маркетплейс услуг участников MAIN TEAM. Публикация объявлений через команду /service.",
                access_mode="service_chat",
                slowmode_delay=15,
            ),
        ],
    ),
    CategorySpec(
        key="results",
        name="━━ РЕЗУЛЬТАТЫ",
        channels=[
            ChannelSpec(
                key="profits",
                name="・профиты",
                kind="text",
                topic="Результаты и отчеты участников сообщества MAIN TEAM.",
                access_mode="profits_chat",
                slowmode_delay=10,
            ),
            ChannelSpec(
                key="payouts",
                name="・выплаты",
                kind="text",
                topic="Официальные подтверждения выплат, проверенные администрацией MAIN TEAM.",
                access_mode="profits_chat",
            ),
        ],
    ),
    CategorySpec(
        key="education",
        name="━━ ОБУЧЕНИЕ",
        channels=[
            ChannelSpec(
                key="main_manual",
                name="・основной-мануал",
                kind="text",
                topic="Основное обучающее руководство для участников MAIN TEAM.",
                access_mode="read_only",
            ),
            ChannelSpec(
                key="profile_setup",
                name="・оформление-профиля",
                kind="text",
                topic="Руководство по грамотному оформлению и настройке рабочего профиля.",
                access_mode="read_only",
            ),
            ChannelSpec(
                key="gift_rental",
                name="・аренда-подарков",
                kind="text",
                topic="Обучающее руководство по легитимной аренде коллекционных подарков Telegram.",
                access_mode="read_only",
            ),
        ],
    ),
    CategorySpec(
        key="referrals",
        name="━━ РЕФЕРАЛЬНАЯ СИСТЕМА",
        channels=[
            ChannelSpec(
                key="referral_program",
                name="・реферальная-программа",
                kind="text",
                topic="Условия реферальной программы MAIN TEAM, правила начисления 0.50 USDT и регламент выплат.",
                access_mode="read_only",
            ),
            ChannelSpec(
                key="invite_friend",
                name="・пригласить-друга",
                kind="text",
                topic="Получение личной реферальной ссылки (/ref) и проверка баланса (/balance).",
                access_mode="member_chat",
                slowmode_delay=10,
            ),
            ChannelSpec(
                key="referral_top",
                name="・топ-рефералов",
                kind="text",
                topic="Рейтинг участников MAIN TEAM по количеству подтвержденных рефералов.",
                access_mode="read_only",
            ),
            ChannelSpec(
                key="referral_payouts",
                name="・реферальные-выплаты",
                kind="text",
                topic="Реестр подтвержденных выплат по реферальной программе MAIN TEAM.",
                access_mode="staff_announce",
            ),
            ChannelSpec(
                key="staff_withdrawals",
                name="・заявки-на-вывод",
                kind="text",
                topic="Служебный канал администрации для проверки рефералов и ручной обработки заявок на вывод USDT.",
                access_mode="staff_only",
            ),
        ],
    ),
    CategorySpec(
        key="voice",
        name="━━ ГОЛОСОВЫЕ",
        channels=[
            ChannelSpec(
                key="main_voice",
                name="Основной войс",
                kind="voice",
                topic="Основной голосовой канал сообщества MAIN TEAM",
                access_mode="voice_all",
            ),
            ChannelSpec(
                key="general_voice",
                name="Общение",
                kind="voice",
                topic="Свободное голосовое общение участников",
                access_mode="voice_all",
            ),
        ],
    ),
]


@dataclass
class BotConfig:
    """Validated runtime configuration loaded from environment variables."""
    discord_token: str
    guild_id: int
    owner_id: int
    admin_ids: Set[int] = field(default_factory=set)
    database_path: str = "data/main_team.db"
    log_level: str = "INFO"
    referral_reward_micro_usdt: int = 500_000          # 0.50 USDT
    min_withdrawal_micro_usdt: int = 10_000_000        # 10.00 USDT
    min_confirmed_referrals_first_withdraw: int = 20   # 20 confirmed referrals
    referral_hold_hours: int = 24                      # 24 hours
    background_check_interval_seconds: int = 300       # 5 minutes
    service_cooldown_seconds: int = 3600               # 1 hour

    @property
    def referral_hold_seconds(self) -> int:
        return self.referral_hold_hours * 3600

    def is_authorized_admin_id(self, user_id: int) -> bool:
        """Check whether a Discord user ID is explicitly configured as Owner or Admin."""
        return user_id == self.owner_id or user_id in self.admin_ids


def load_config(require_token: bool = True) -> BotConfig:
    """
    Load and validate configuration from environment variables.
    If require_token is False (e.g., during automated unit tests), placeholder values are allowed.
    """
    token = os.getenv("DISCORD_TOKEN", "").strip()
    guild_id_raw = os.getenv("GUILD_ID", "0").strip()
    owner_id_raw = os.getenv("OWNER_ID", "0").strip()
    admin_ids_raw = os.getenv("ADMIN_IDS", "").strip()

    if require_token:
        if not token or token == "YOUR_BOT_TOKEN_HERE":
            raise RuntimeError(
                "Ошибка конфигурации: переменная DISCORD_TOKEN не задана в файле .env. "
                "Откройте файл .env и укажите токен вашего бота из Discord Developer Portal."
            )
        if not guild_id_raw.isdigit() or int(guild_id_raw) <= 0:
            raise RuntimeError(
                "Ошибка конфигурации: переменная GUILD_ID должна содержать корректный числовой ID вашего Discord-сервера."
            )
        if not owner_id_raw.isdigit() or int(owner_id_raw) <= 0:
            raise RuntimeError(
                "Ошибка конфигурации: переменная OWNER_ID должна содержать ваш числовой Discord User ID."
            )

    guild_id = int(guild_id_raw) if guild_id_raw.isdigit() else 0
    owner_id = int(owner_id_raw) if owner_id_raw.isdigit() else 0

    admin_ids: Set[int] = set()
    if owner_id > 0:
        admin_ids.add(owner_id)
    if admin_ids_raw:
        for part in admin_ids_raw.split(","):
            cleaned = part.strip()
            if cleaned.isdigit() and int(cleaned) > 0:
                admin_ids.add(int(cleaned))

    db_path = os.getenv("DATABASE_PATH", "data/main_team.db").strip() or "data/main_team.db"
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    log_level = os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO"

    def _get_int_env(var_name: str, default: int, min_val: int = 1) -> int:
        raw = os.getenv(var_name, str(default)).strip()
        try:
            val = int(raw)
            return max(val, min_val)
        except ValueError:
            return default

    return BotConfig(
        discord_token=token,
        guild_id=guild_id,
        owner_id=owner_id,
        admin_ids=admin_ids,
        database_path=db_path,
        log_level=log_level,
        referral_reward_micro_usdt=_get_int_env("REFERRAL_REWARD_MICRO_USDT", 500_000, 1),
        min_withdrawal_micro_usdt=_get_int_env("MIN_WITHDRAWAL_MICRO_USDT", 10_000_000, 1),
        min_confirmed_referrals_first_withdraw=_get_int_env("MIN_CONFIRMED_REFERRALS_FIRST_WITHDRAW", 20, 0),
        referral_hold_hours=_get_int_env("REFERRAL_HOLD_HOURS", 24, 1),
        background_check_interval_seconds=_get_int_env("BACKGROUND_CHECK_INTERVAL_SECONDS", 300, 30),
        service_cooldown_seconds=_get_int_env("SERVICE_COOLDOWN_SECONDS", 3600, 10),
    )
