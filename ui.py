"""
Monochrome minimalist visual design helpers for MAIN TEAM Discord Bot.
Enforces strict black/white/neutral-gray palette, clean typography,
and special Unicode structural symbols (━━, ・, │, ┊) without emoji clutter.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

try:
    import discord
except ImportError:
    discord = None  # type: ignore

# Strict monochrome palette colors
COLOR_PRIMARY_DARK: int = 0x18181B
COLOR_NEUTRAL_GRAY: int = 0x27272A
COLOR_LIGHT_ACCENT: int = 0xE4E4E7
COLOR_MUTED_BORDER: int = 0x52525B

BRAND_HEADER_PREFIX: str = "━━"
BULLET_SYMBOL: str = "・"
PIPE_SYMBOL: str = "│"
DOTTED_PIPE_SYMBOL: str = "┊"
FOOTER_TEXT: str = "MAIN TEAM  │  Система управления и учета"
CONTENT_DIR = Path(__file__).resolve().parent / "content"
MAIN_MANUAL_EXAMPLE_PATHS = (
    CONTENT_DIR / "main_manual_examples/1000298322.jpg",
    CONTENT_DIR / "main_manual_examples/1000298323.jpg",
)
PROFILE_EXAMPLE_PATHS = (
    CONTENT_DIR / "profile_examples/profile-example-1.png",
    CONTENT_DIR / "profile_examples/profile-example-2.jpg",
    CONTENT_DIR / "profile_examples/profile-example-3.jpg",
)


def build_channel_initial_files(channel_key: str) -> List["discord.File"]:
    """Open the example attachments for an initial channel message."""
    if channel_key == "main_manual":
        return [discord.File(path, filename=path.name) for path in MAIN_MANUAL_EXAMPLE_PATHS]
    if channel_key == "profile_setup":
        return [discord.File(path, filename=path.name) for path in PROFILE_EXAMPLE_PATHS]
    return []


def format_section_header(title: str) -> str:
    """Format a minimalist uppercase section header using ━━."""
    return f"{BRAND_HEADER_PREFIX} {title.upper()}"


def format_kv_line(label: str, value: str, indent: bool = False) -> str:
    """Format a structured key-value line using ・ or ┊."""
    prefix = f"  {DOTTED_PIPE_SYMBOL} " if indent else f"{BULLET_SYMBOL}"
    return f"{prefix}**{label}:** {value}"


def format_code_block(lines: Sequence[str]) -> str:
    """Format lines inside a clean monospace block."""
    body = "\n".join(lines)
    return f"```\n{body}\n```"


def format_timestamp_ru(unix_ts: Optional[int]) -> str:
    """Format a Unix timestamp into a clean UTC/Discord timestamp representation."""
    if not unix_ts:
        return "—"
    return f"<t:{int(unix_ts)}:f> (<t:{int(unix_ts)}:R>)"


def create_monochrome_embed(
    title: str,
    description: Optional[str] = None,
    *,
    color: int = COLOR_PRIMARY_DARK,
    fields: Optional[Sequence[Tuple[str, str, bool]]] = None,
    footer: Optional[str] = FOOTER_TEXT,
    timestamp: bool = True,
) -> "discord.Embed":
    """
    Build a standardized monochrome Discord Embed following MAIN TEAM design rules.
    """
    if discord is None:
        raise RuntimeError("Библиотека discord.py не установлена.")

    formatted_title = title if title.startswith(BRAND_HEADER_PREFIX) else f"{BRAND_HEADER_PREFIX} {title}"
    embed = discord.Embed(
        title=formatted_title,
        description=description,
        color=discord.Color(color),
        timestamp=datetime.now(timezone.utc) if timestamp else None,
    )
    if fields:
        for name, value, inline in fields:
            field_name = name if name.startswith((BRAND_HEADER_PREFIX, BULLET_SYMBOL, PIPE_SYMBOL)) else f"{BULLET_SYMBOL}{name}"
            embed.add_field(name=field_name, value=value, inline=inline)
    if footer:
        embed.set_footer(text=footer)
    return embed


def build_channel_initial_embeds(
    channel_key: str,
    channel_mentions: Dict[str, str],
) -> List["discord.Embed"]:
    """
    Return the list of official monochrome embeds to publish inside an informational channel
    during /setup or /sync.
    """
    ch_start = channel_mentions.get("start_here", "#・начать-здесь")
    ch_news = channel_mentions.get("news", "#・новости")
    ch_chat = channel_mentions.get("general_chat", "#・общение")
    ch_not_coin = channel_mentions.get("not_coin_otc", "#・not-coin-otc")
    ch_lolz = channel_mentions.get("lolz_otc", "#・lolz-otc")
    ch_blum = channel_mentions.get("blum_otc", "#・blum-otc")
    ch_parsers = channel_mentions.get("parsers_trackers", "#・парсеры-трекеры")
    ch_flash = channel_mentions.get("buy_flash", "#・купить-флеш")
    ch_services = channel_mentions.get("services_chat", "#・чат-услуг")
    ch_profits = channel_mentions.get("profits", "#・профиты")
    ch_payouts = channel_mentions.get("payouts", "#・выплаты")
    ch_manual = channel_mentions.get("main_manual", "#・основной-мануал")
    ch_profile = channel_mentions.get("profile_setup", "#・оформление-профиля")
    ch_gifts = channel_mentions.get("gift_rental", "#・аренда-подарков")
    ch_ref_prog = channel_mentions.get("referral_program", "#・реферальная-программа")
    ch_invite = channel_mentions.get("invite_friend", "#・пригласить-друга")
    ch_top = channel_mentions.get("referral_top", "#・топ-рефералов")
    ch_ref_pay = channel_mentions.get("referral_payouts", "#・реферальные-выплаты")

    if channel_key == "start_here":
        desc = (
            "Добро пожаловать в **MAIN TEAM** — закрытую рабочую экосистему, объединяющую "
            "специализированные инструменты, образовательную базу, маркетплейс услуг и прозрачную "
            "партнерскую программу.\n\n"
            f"**{BRAND_HEADER_PREFIX} НАВИГАЦИЯ ПО СЕРВЕРУ**\n"
            f"{BULLET_SYMBOL}{ch_news} — официальные анонсы, обновления инфраструктуры и важные уведомления.\n"
            f"{BULLET_SYMBOL}{ch_chat} — основная площадка для общения и обмена опытом между участниками.\n"
            f"{BULLET_SYMBOL}{ch_not_coin}, {ch_lolz}, {ch_blum} — разделы OTC.\n"
            f"{BULLET_SYMBOL}{ch_parsers} — парсеры и трекеры.\n"
            f"{BULLET_SYMBOL}{ch_flash} — информационная витрина специализированного продукта «Флеш».\n"
            f"{BULLET_SYMBOL}{ch_services} — маркетплейс проверенных услуг сообщества (команда `/service`).\n"
            f"{BULLET_SYMBOL}{ch_profits} и {ch_payouts} — отчеты о результатах работы и верифицированные выплаты.\n"
            f"{BULLET_SYMBOL}{ch_manual}, {ch_profile}, {ch_gifts} — база знаний и пошаговые руководства.\n"
            f"{BULLET_SYMBOL}{ch_ref_prog}, {ch_invite}, {ch_top}, {ch_ref_pay} — реферальная система с выплатами в USDT.\n\n"
            f"**{BRAND_HEADER_PREFIX} ПРАВИЛА СООБЩЕСТВА**\n"
            f"  {DOTTED_PIPE_SYMBOL} Соблюдайте деловую этику и взаимное уважение во всех текстовых и голосовых каналах.\n"
            f"  {DOTTED_PIPE_SYMBOL} Запрещены спам, флуд, несанкционированная реклама и рассылка ссылок в личные сообщения.\n"
            f"  {DOTTED_PIPE_SYMBOL} Коммерческие предложения размещаются исключительно в {ch_services} через команду `/service`.\n"
            f"  {DOTTED_PIPE_SYMBOL} Любые попытки мошенничества, накрутки рефералов или обмана участников ведут к блокировке.\n\n"
            f"**{BRAND_HEADER_PREFIX} С ЧЕГО НАЧАТЬ**\n"
            f"1. Изучите базовые материалы в разделе {ch_manual}.\n"
            f"2. Настройте рабочий профиль по инструкции в {ch_profile}.\n"
            f"3. Ознакомьтесь с условиями партнерской программы в {ch_ref_prog} и получите личную ссылку через `/ref` в {ch_invite}."
        )
        return [create_monochrome_embed("MAIN TEAM  │  НАЧАТЬ ЗДЕСЬ", desc, color=COLOR_LIGHT_ACCENT)]

    if channel_key == "news":
        desc = (
            "В данном канале публикуются исключительно официальные заявления администрации **MAIN TEAM**, "
            "отчеты об обновлениях инструментов и регламентные изменения.\n\n"
            f"{BULLET_SYMBOL}Рекомендуем включить уведомления для этого канала, чтобы не пропускать важные релизы."
        )
        return [create_monochrome_embed("ОФИЦИАЛЬНЫЕ НОВОСТИ И ОБНОВЛЕНИЯ", desc)]

    if channel_key in {"not_coin_otc", "lolz_otc", "blum_otc", "parsers_trackers", "buy_flash"}:
        return []

    if channel_key == "services_chat":
        desc = (
            "Открытая площадка объявлений для участников сообщества **MAIN TEAM**.\n\n"
            f"**{BRAND_HEADER_PREFIX} ПРАВИЛА ПУБЛИКАЦИИ УСЛУГ**\n"
            f"  {DOTTED_PIPE_SYMBOL} Для размещения структурированного объявления используйте команду `/service`.\n"
            f"  {DOTTED_PIPE_SYMBOL} Обязательно указывайте точное название услуги, подробное описание, стоимость и актуальные контакты.\n"
            f"  {DOTTED_PIPE_SYMBOL} На публикацию карточек действует автоматический тайм-аут для защиты от спама.\n"
            f"  {DOTTED_PIPE_SYMBOL} В канале разрешено задавать уточняющие вопросы авторам объявлений и обсуждать условия сотрудничества.\n\n"
            f"**{BRAND_HEADER_PREFIX} УВЕДОМЛЕНИЕ ОБ ОТВЕТСТВЕННОСТИ**\n"
            f"{BULLET_SYMBOL}Бот и администрация не формируют искусственных рейтингов продавцов и не гарантируют автоматического "
            "исполнения обязательств третьими лицами. Проверяйте контрагентов перед проведением расчетов."
        )
        return [create_monochrome_embed("МАРКЕТПЛЕЙС  │  ЧАТ УСЛУГ", desc)]

    if channel_key == "profits":
        desc = (
            "Канал для публикации достигнутых результатов и практических кейсов участников **MAIN TEAM**.\n\n"
            f"  {DOTTED_PIPE_SYMBOL} Вы можете прикреплять скриншоты и краткие комментарии по выполненной работе.\n"
            f"  {DOTTED_PIPE_SYMBOL} Запрещается публиковать персональные данные третьих лиц, приватные ключи и конфиденциальные реквизиты."
        )
        return [create_monochrome_embed("РЕЗУЛЬТАТЫ  │  ПРОФИТЫ УЧАСТНИКОВ", desc)]

    if channel_key == "payouts":
        desc = (
            "Официальный реестр подтвержденных выплат участникам **MAIN TEAM**.\n\n"
            f"{BULLET_SYMBOL}Сообщения в этом канале публикуются только после фактической проверки и проведения транзакции администрацией."
        )
        return [create_monochrome_embed("РЕЗУЛЬТАТЫ  │  ОФИЦИАЛЬНЫЕ ВЫПЛАТЫ", desc)]

    if channel_key == "main_manual":
        desc = """**🎯 Основной принцип общения с продавцом**

Главная задача — заинтересовать продавца в проведении сделки через @актуальный_бот, объяснить преимущества сервиса и убедиться, что обе стороны понимают условия сделки.

**Ваша позиция:** Вы — покупатель NFT-подарков, который предпочитает проводить сделки через бота-гаранта для безопасного обмена.

**🔥 Аргументы в пользу сервиса**

**1. Популярность и доверие**

«У этого бота большая ежемесячная аудитория. Я предпочитаю пользоваться популярными сервисами, у которых можно проверить репутацию и историю работы».

Примечание: Используйте этот аргумент только при наличии подтверждённой статистики. Популярность сама по себе не гарантирует безопасность.

---

**🛡️ Ответы на предложения использовать другие площадки**

**1. Отказ от TG Market**

«Мне не очень подходит покупка через Stars, поскольку для их вывода предусмотрен период ожидания. Кроме того, у меня есть ограничения при использовании Fragment. Поэтому предпочитаю рассмотреть другой способ проведения сделки».

**2. Отказ от Portal / Tunnel / MRKT**

«У меня уже около недели не открываются мини-приложения Portal, Tunnel и MRKT. Пробовал заходить и с VPN, и без него — ничего не помогает. Поэтому сейчас ищу продавцов напрямую и договариваюсь о покупке подарков в личных сообщениях. Занимаюсь перепродажей NFT-подарков и зарабатываю на разнице в цене».

**3. Отказ от сторонних гарантов**

«Я не всем сторонним гарантам доверяю. Предпочитаю сначала проверить репутацию сервиса, условия проведения сделки и реальные отзывы пользователей. Поэтому предлагаю рассмотреть @актуальный_бот, но можем вместе проверить его надёжность».

**4. Отказ от других OTC-ботов**

«Я предпочитаю пользоваться сервисами, с которыми уже знаком и условия которых мне понятны. Мне удобнее @актуальный_бот, но перед сделкой можем проверить его механизм защиты, комиссии и порядок перевода NFT».

---

**💬 Рекомендации по общению**

1. **Общайтесь естественно.** Не используйте одинаковые шаблонные ответы в каждом диалоге.
2. **Объясняйте свой выбор.** Продавец должен понимать, почему вы предлагаете конкретный сервис.
3. **Не торопите собеседника.** Дайте ему возможность самостоятельно проверить информацию.
4. **Не придумывайте доказательства.** Утверждения о количестве пользователей, безопасности и недостатках конкурентов должны быть достоверными.
5. **Согласовывайте условия заранее.** До передачи NFT обе стороны должны понимать, когда и каким способом поступит оплата.

**Главный принцип:** Доверие должно строиться на прозрачных условиях и проверяемых гарантиях, а не на давлении или неподтверждённых обещаниях."""
        embeds = [create_monochrome_embed("ОБУЧЕНИЕ  │  ОСНОВНОЙ МАНУАЛ", desc)]
        for index, path in enumerate(MAIN_MANUAL_EXAMPLE_PATHS, start=1):
            example = create_monochrome_embed(
                f"СКРИНШОТ {index}", footer=None, timestamp=False,
            )
            example.set_image(url=f"attachment://{path.name}")
            embeds.append(example)
        return embeds

    if channel_key == "profile_setup":
        sections = (CONTENT_DIR / "profile_setup.md").read_text(encoding="utf-8").split("\n---\n")
        embeds = [
            create_monochrome_embed(
                "ОБУЧЕНИЕ  │  ОФОРМЛЕНИЕ ПРОФИЛЯ" if index == 0 else f"ОФОРМЛЕНИЕ ПРОФИЛЯ  │  ЧАСТЬ {index + 1}",
                section.strip(),
                footer=None,
                timestamp=False,
            )
            for index, section in enumerate(sections)
        ]
        for index, path in enumerate(PROFILE_EXAMPLE_PATHS, start=1):
            example = create_monochrome_embed(
                f"ПРИМЕР ОФОРМЛЕНИЯ {index}", footer=None, timestamp=False,
            )
            example.set_image(url=f"attachment://{path.name}")
            embeds.append(example)
        return embeds

    if channel_key == "gift_rental":
        desc = (CONTENT_DIR / "gift_rental.md").read_text(encoding="utf-8").strip()
        return [create_monochrome_embed("ОБУЧЕНИЕ  │  АРЕНДА ПОДАРКОВ TELEGRAM", desc)]

    if channel_key == "referral_program":
        desc = (
            "Партнерская система **MAIN TEAM** позволяет участникам получать вознаграждение в **USDT** "
            "за приглашение новых целевых участников на сервер.\n\n"
            f"**{BRAND_HEADER_PREFIX} ФИНАНСОВЫЕ УСЛОВИЯ**\n"
            f"  {DOTTED_PIPE_SYMBOL} **Вознаграждение за 1 подтвержденного реферала:** `0.50 USDT`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Минимальная сумма вывода:** `10.00 USDT`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Минимум подтвержденных рефералов для первого вывода:** `20 человек`\n"
            f"  {DOTTED_PIPE_SYMBOL} **Холд (время удержания для подтверждения):** `24 часа` непрерывного нахождения на сервере\n\n"
            f"**{BRAND_HEADER_PREFIX} ПРАВИЛА УЧЕТА И ОГРАНИЧЕНИЯ**\n"
            f"  {DOTTED_PIPE_SYMBOL} Приглашение засчитывается только при переходе по вашей персональной ссылке, созданной командой `/ref`.\n"
            f"  {DOTTED_PIPE_SYMBOL} Если участник покидает сервер до истечения 24 часов, реферал аннулируется.\n"
            f"  {DOTTED_PIPE_SYMBOL} Самоприглашения, боты и повторные входы одних и тех же аккаунтов не оплачиваются.\n"
            f"  {DOTTED_PIPE_SYMBOL} Примечание: техническое отслеживание приглашений Discord основано на сравнении счетчиков инвайтов API. "
            "В редких случаях одновременных входов или использования сторонних ссылок источник может быть помечен как «Не определен» "
            "и передан на ручную проверку администрации.\n\n"
            f"**{BRAND_HEADER_PREFIX} КАК ВЫВЕСТИ СРЕДСТВА**\n"
            f"1. Накопите от `10.00 USDT` (не менее 20 подтвержденных рефералов для первой выплаты).\n"
            f"2. Вызовите команду `/withdraw`, укажите сумму, платежную сеть (например, TRC20, BEP20, TON) и адрес кошелька.\n"
            f"3. Запрошенная сумма будет зарезервирована, а заявка поступит администрации на ручную проверку и выплату."
        )
        return [create_monochrome_embed("РЕФЕРАЛЬНАЯ ПРОГРАММА MAIN TEAM", desc, color=COLOR_LIGHT_ACCENT)]

    if channel_key == "invite_friend":
        desc = (
            "Используйте слэш-команды бота в этом канале для управления вашей партнерской статистикой:\n\n"
            f"  {DOTTED_PIPE_SYMBOL} `/ref` — создать или получить вашу персональную ссылку приглашения и краткую сводку.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/balance` — проверить доступный баланс USDT, сумму в ожидании и количество рефералов.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/top` — открыть текущую таблицу лидеров реферальной программы.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/refhistory` — просмотреть историю начислений и заявок на вывод.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/withdraw` — подать заявку на вывод средств в USDT."
        )
        return [create_monochrome_embed("УПРАВЛЕНИЕ РЕФЕРАЛАМИ  │  КОМАНДЫ", desc)]

    if channel_key == "referral_payouts":
        desc = (
            "В данном разделе автоматически публикуются отчеты о выполненных реферальных выплатах "
            "после их ручного подтверждения администратором и указания хеша транзакции (TxID).\n\n"
            f"{BULLET_SYMBOL}В целях конфиденциальности адреса кошельков получателей публикуются в маскированном виде."
        )
        return [create_monochrome_embed("РЕЕСТР РЕФЕРАЛЬНЫХ ВЫПЛАТ", desc)]

    if channel_key == "staff_withdrawals":
        desc = (
            "Служебный канал администрации **MAIN TEAM** для контроля реферальной системы и выплат.\n\n"
            f"**{BRAND_HEADER_PREFIX} КОМАНДЫ АДМИНИСТРАТОРА**\n"
            f"  {DOTTED_PIPE_SYMBOL} `/withdrawals` — список активных заявок на вывод средств.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/approve` — подтвердить выплату по ID заявки с обязательным указанием TxID.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/reject` — отклонить заявку с указанием причины и возвратом средств на баланс участника.\n"
            f"  {DOTTED_PIPE_SYMBOL} `/refadmin` — сводная аналитика реферальной системы и подозрительной активности."
        )
        return [create_monochrome_embed("АДМИНИСТРИРОВАНИЕ ВЫПЛАТ  │  STAFF ONLY", desc)]

    return []
