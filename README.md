<p align="center">
  <a id="top"></a>
  <picture>
    <source media="(max-width: 576px) and (prefers-color-scheme: light)" srcset="docs/readme/compact-light.svg">
    <source media="(max-width: 576px)" srcset="docs/readme/compact.svg">
    <source media="(prefers-color-scheme: light)" srcset="docs/readme/cover-light.svg">
    <img src="docs/readme/cover.svg" alt="Discord Team Bot — Управление сообществом" width="100%">
  </picture>
</p>

<p align="center">
  <a href="#start"><img src="docs/readme/start-violet.svg" alt="Запуск" width="112"></a> &nbsp;
  <a href="https://github.com/rnsnwk-afk/discord-team-bot/archive/refs/heads/main.zip"><img src="docs/readme/zip.svg" alt="Скачать ZIP" width="147"></a> &nbsp;
  <a href="https://rnsnwk-afk.github.io/discord-team-bot/"><img src="docs/showcase/site.svg" alt="Обзор" width="115"></a>
</p>

<p align="center"><strong>Discord-бот для команды: автоматизация сервера и реферальная система в USDT</strong></p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/discord-team-bot/actions/workflows/tests.yml"><img src="https://github.com/rnsnwk-afk/discord-team-bot/actions/workflows/tests.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/discord.py-5865F2?logo=discord&logoColor=white" alt="discord.py">
  <img src="https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white" alt="SQLite">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-View_and_Reference-lightgrey" alt="View and Reference License"></a>
</p>

<p align="center">
  <a href="#stats">Статистика</a> · <a href="https://github.com/rnsnwk-afk/discord-team-bot/discussions">Обсуждения</a> · <a href="https://github.com/rnsnwk-afk/discord-team-bot/releases">Релизы</a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/discord-team-bot/#flow"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/demo-light.svg"><img src="docs/showcase/demo.svg" alt="Сообщество → Приглашение → Рефералы" width="100%"></picture></a>
</p>

## <a><img src="docs/readme/people.svg" width="35" alt="" align="absmiddle"></a>О проекте

Производственный асинхронный Discord-бот для сообщества **MAIN TEAM**, разработанный на **Python 3.11+**, **discord.py 2.x** и **SQLite (aiosqlite, режим WAL)**.

Проект полностью адаптирован для запуска как на обычном сервере (Linux/VPS), так и **на смартфоне Android через приложение Termux** без необходимости прав суперпользователя (root).

## <a><img src="docs/readme/book.svg" width="35" alt="" align="absmiddle"></a>━━ ОГЛАВЛЕНИЕ

1. Возможности и архитектура проекта
2. Структура файлов проекта
3. Пошаговая инструкция для новичков: запуск на Android через Termux (Шаги 1–18)
4. Справочник всех слэш-команд бота
5. Редактирование шаблонов «Флеш» и «Аренда подарков»
6. Автоматическое тестирование логики и балансов
7. Устранение частых ошибок (Troubleshooting)

## <a><img src="docs/readme/star.svg" width="35" alt="" align="absmiddle"></a>━━ 1. ВОЗМОЖНОСТИ И АРХИТЕКТУРА ПРОЕКТА

* **Автоматическое развертывание сервера (`/setup` и `/sync`):**
  * Создает 6 категорий в строгом визуальном стиле `━━ НАЗВАНИЕ КАТЕГОРИИ` (без эмодзи) и 17 текстовых/голосовых каналов с префиксом `・`.
  * Создает и настраивает иерархию из 6 ролей: `Owner`, `Admin`, `Moderator`, `Support`, `Member`, `Bot`.
  * Настраивает права доступа: обучающие и новостные каналы открыты обычным участникам только для чтения, публикация официальных выплат и анонсов доступна только администрации, а канал `#・заявки-на-вывод` скрыт от обычных пользователей.
  * Публикует оформленные в минималистичном монохромном стиле информационные карточки во всех разделах.
* **Реферальная система с вознаграждением в USDT:**
  * Вознаграждение: **0.50 USDT** за каждого подтвержденного участника.
  * Холд (удержание): приглашенный участник должен находиться на сервере не менее **24 часов** перед начислением награды.
  * Защита: запрет самоприглашений, защита от повторного начисления за один и тот же Discord-аккаунт, автоматическая отмена при выходе участника до 24 часов, пометка подозрительно новых аккаунтов (`FLAGGED`) и неоднозначных переходов (`UNRESOLVED`) для проверки администратором.
  * Точность расчетов: все суммы хранятся в целых микро-единицах (`1 USDT = 1 000 000 micro-USDT`) и обрабатываются через `decimal.Decimal` (никаких погрешностей чисел с плавающей точкой `float`).
* **Ручное администрирование выводов USDT:**
  * Минимальная сумма вывода: **10.00 USDT** (минимум **20 подтвержденных рефералов** для первой выплаты).
  * Атомарное резервирование средств при подаче заявки (`/withdraw`) с защитой от гонки запросов (race conditions) и двойных списаний.
  * Жизненный цикл заявки: `PENDING → PROCESSING → PAID` или `PENDING → REJECTED` (с автоматическим возвратом резерва на доступный баланс).
  * Никаких приватных ключей или сид-фраз в боте: выплаты проводятся администратором вручную, а отчет в `#・реферальные-выплаты` публикуется только после ввода реального хеша транзакции (`TxID`) с маскированием адреса кошелька получателя.
* **Маркетплейс услуг (`#・чат-услуг`):**
  * Команда `/service` для публикации структурированных карточек услуг с проверкой длины полей, анти-спам тайм-аутом и кнопкой удаления для модераторов.

## <a><img src="docs/readme/folder.svg" width="35" alt="" align="absmiddle"></a>━━ 2. СТРУКТУРА ФАЙЛОВ ПРОЕКТА

```text
main-team-bot/
├── main.py                 # Точка входа, логирование, загрузка модулей, синхронизация команд
├── config.py               # Загрузка .env, структура каналов/ролей, точная математика Decimal/USDT
├── ui.py                   # Монохромный дизайн Embed-карточек и русскоязычные шаблоны каналов
├── database.py             # Асинхронный слой SQLite (WAL, внешние ключи, атомарные транзакции)
├── setup_server.py         # Команды /setup, /sync, /status, /help и система приветствий
├── referrals.py            # Отслеживание инвайтов, 24ч подтверждение, /ref, /balance, /top, /refhistory, /refadmin
├── withdrawals.py          # Заявки на вывод и админ-панель: /withdraw, /withdrawals, /approve, /reject
├── services.py             # Маркетплейс услуг: /service и /service_remove
├── moderation.py           # Анти-спам защита и фильтрация сторонних ссылок-приглашений
├── requirements.txt        # Зависимости Python (совместимы с Android Termux)
├── .env.example            # Шаблон файла конфигурации
├── .gitignore              # Защита секретов и файлов БД от попадания в Git
├── README.md               # Полная документация и инструкция по установке в Termux
└── tests/
    └── test_bot_logic.py   # Автоматические тесты балансов, рефералов и конкурентных выводов
```

<a id="start"></a>

## <a><img src="docs/readme/terminal.svg" width="35" alt="" align="absmiddle"></a>━━ 3. ПОШАГОВАЯ ИНСТРУКЦИЯ: ЗАПУСК НА ANDROID ЧЕРЕЗ TERMUX

Эта инструкция написана специально для начинающих. Все команды ниже готовы к копированию и вставке в терминал Termux.

### Шаг 1. Как правильно установить Termux на Android

1. **Важно:** Не скачивайте Termux из Google Play (версия в Google Play устарела и больше не получает обновлений пакетов).
2. Установите официальный каталог открытых приложений **F-Droid** с сайта `https://f-droid.org/` или скачайте APK-файл **Termux** напрямую со страницы официального репозитория разработчиков на GitHub (`https://github.com/termux/termux-app/releases`).
3. Откройте установленное приложение **Termux**.

### Шаг 2. Установка Python и системных утилит в Termux

Скопируйте и вставьте следующую команду в Termux, затем нажмите `Enter`. Если во время обновления терминал спросит подтверждение (`Y/n` или выбор версии конфига), нажимайте `y` и `Enter`:

```bash
pkg update -y && pkg upgrade -y && pkg install -y python git nano tmux termux-tools
```

Проверьте, что Python установлен и его версия **3.11 или выше**:

```bash
python3 --version
```

Также разрешите Termux доступ к памяти телефона (чтобы легко распаковать архив из папки «Загрузки» / `Downloads`):

```bash
termux-setup-storage
```

*(На экране телефона появится всплывающее окно Android — нажмите «Разрешить»).*

### Шаг 3. Создание директории проекта и размещение файлов

Если вы скачали архив `main-team-bot.zip` в папку «Загрузки» (`Downloads`) на телефоне, выполните следующие команды, чтобы скопировать и распаковать проект в домашнюю папку Termux:

```bash
pkg install -y unzip
mkdir -p ~/main-team-bot
unzip -o ~/storage/downloads/main-team-bot.zip -d ~/
cd ~/main-team-bot
ls -la
```

*(Если архив распаковался сразу в текущую папку или во вложенную `~/main-team-bot`, убедитесь, что команда `ls -la` показывает файлы `main.py`, `config.py`, `requirements.txt`).*

### Шаг 4. Установка зависимостей Python

Все используемые библиотеки (`discord.py`, `aiosqlite`, `python-dotenv`) не требуют сложной компиляции и устанавливаются за несколько секунд. Выполните внутри папки `~/main-team-bot`:

```bash
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### Шаг 5. Создание приложения в Discord Developer Portal

1. Откройте браузер на телефоне (Chrome / Firefox) и перейдите по адресу:
   `https://discord.com/developers/applications`
2. Войдите в свой аккаунт Discord.
3. Нажмите синюю кнопку **«New Application»** (в правом верхнем углу).
4. В поле **Name** введите: `MAIN TEAM`
5. Поставьте галочку согласия с условиями и нажмите **«Create»**.

### Шаг 6. Создание пользователя-бота (Bot)

1. В меню слева (на телефоне нажмите на иконку меню `☰` в левом верхнем углу) выберите вкладку **«Bot»**.
2. В поле **Username** убедитесь, что указано `MAIN TEAM` (при желании загрузите монохромный аватар).
3. Прокрутите страницу немного вниз до переключателя **«Public Bot»**:
   * Рекомендуется **выключить** `Public Bot`, чтобы никто посторонний не мог добавить вашего бота на чужие серверы.

### Шаг 7. Безопасное получение токена бота (Bot Token)

1. На той же вкладке **«Bot»** найдите кнопку **«Reset Token»** (Сбросить токен) и нажмите её.
2. Подтвердите действие (если включена двухфакторная аутентификация 2FA, введите 6-значный код из приложения-аутентификатора).
3. На экране появится длинная строка символов — это ваш **DISCORD_TOKEN**.
4. Нажмите **«Copy»** и временно сохраните его в надежные заметки на телефоне.
   * **Предупреждение безопасности:** Никогда и никому не отправляйте этот токен! Любой, кто знает токен, получает полный контроль над ботом. Если токен случайно попал в чужие руки, немедленно нажмите **«Reset Token»** в панели разработчика.

### Шаг 8. Включение обязательных Gateway Intents (Server Members Intent)

Без этого шага бот не сможет отслеживать вход новых участников по реферальным ссылкам и выдавать роль `Member`!

1. Оставаясь на вкладке **«Bot»**, прокрутите страницу ниже до раздела **«Privileged Gateway Intents»**.
2. Включите (переведите в активное положение) все три переключателя:
   * **Presence Intent** — ВКЛЮЧЕНО
   * **Server Members Intent** — ВКЛЮЧЕНО *(критически важно для рефералов и приветствий!)*
   * **Message Content Intent** — ВКЛЮЧЕНО *(необходимо для анти-спам защиты чата)*
3. Нажмите зеленую кнопку **«Save Changes»** внизу экрана.

### Шаг 9 и 10. Приглашение бота на сервер MAIN TEAM и необходимые права

1. В меню слева (`☰`) откройте раздел **«OAuth2»**.
2. Прокрутите страницу вниз до блока **«OAuth2 URL Generator»**.
3. В блоке **Scopes** отметьте две галочки:
   * `bot`
   * `applications.commands`
4. Ниже появится блок **Bot Permissions** (Права бота). Отметьте следующие права, необходимые для работы бота:
   * `Manage Roles` (Управлять ролями)
   * `Manage Channels` (Управлять каналами)
   * `Manage Server` / `Manage Guild` (Управлять сервером — необходимо для чтения счетчиков реферальных ссылок)
   * `Create Instant Invite` (Создание приглашения)
   * `Kick Members`, `Ban Members`, `Moderate Members` (Для модерации)
   * `View Channels` (Просмотр каналов)
   * `Send Messages`, `Send Messages in Threads` (Отправка сообщений)
   * `Manage Messages`, `Manage Threads` (Управление сообщениями)
   * `Embed Links` (Встраивание ссылок)
   * `Attach Files` (Прикрепление файлов)
   * `Read Message History` (Чтение истории сообщений)
   * `Add Reactions` (Добавление реакций)
   * `Connect`, `Speak`, `Mute Members`, `Move Members` (Для голосовых каналов)
5. В самом низу страницы скопируйте сгенерированную ссылку в поле **Generated URL** и откройте её в браузере.
6. Выберите ваш сервер **MAIN TEAM**, нажмите **«Продолжить»** и **«Авторизовать»**.
7. **Важный момент по иерархии ролей Discord:**
   Зайдите в настройки вашего сервера в приложении Discord → **Роли** → зажмите роль вашего бота (`MAIN TEAM`) и перетащите её **на самый верх списка ролей**. В Discord бот может управлять только теми ролями, которые находятся *ниже* его собственной роли в списке.

### Шаг 11 и 12. Как узнать ID сервера (GUILD_ID) и ваш личный ID (OWNER_ID)

1. Откройте приложение **Discord** на телефоне.
2. Перейдите в профиль (иконка в правом нижнем углу) → нажмите на шестеренку **«Настройки»** вверху справа.
3. Прокрутите вниз до раздела **«Расширенные»** (Advanced) и включите **«Режим разработчика»** (Developer Mode).
4. **Чтобы узнать ID сервера (`GUILD_ID`):**
   Откройте ваш сервер MAIN TEAM, нажмите на название сервера вверху экрана → прокрутите меню в самый низ и нажмите **«Копировать ID сервера»** (Copy Server ID). Это число из 17–19 цифр.
5. **Чтобы узнать ваш личный ID владельца (`OWNER_ID`):**
   Нажмите на свой профиль (или свое сообщение в любом чате) → нажмите на три точки `...` в правом верхнем углу карточки профиля и выберите **«Копировать ID пользователя»** (Copy User ID).

### Шаг 13. Настройка файла `.env` в Termux

Вернитесь в приложение **Termux** и выполните команды для создания файла `.env` из шаблона:

```bash
cd ~/main-team-bot
cp .env.example .env
nano .env
```

Откроется текстовый редактор `nano`. С помощью стрелок на экране переместите курсор и замените значения в первых трех строках на ваши реальные данные (без пробелов и без кавычек):

```ini
DISCORD_TOKEN=вставьте_сюда_ваш_токен_из_шага_7
GUILD_ID=вставьте_сюда_ID_сервера_из_шага_11
OWNER_ID=вставьте_сюда_ваш_личный_ID_из_шага_12
```

Как сохранить файл в редакторе `nano` в Termux:
1. Нажмите кнопку `CTRL` на дополнительной панели над клавиатурой Termux, затем нажмите английскую букву `O` (сохранить) и нажмите `Enter`.
2. Нажмите `CTRL`, затем английскую букву `X` (выйти из редактора).

### Шаг 14. Первый запуск бота

Убедитесь, что виртуальное окружение активно, и запустите бота:

```bash
cd ~/main-team-bot
source venv/bin/activate
python3 main.py
```

Если всё настроено верно, в терминале появятся строки:
* `База данных успешно инициализирована: data/main_team.db`
* `Синхронизировано 13 слэш-команд для сервера ID=...`
* `Бот MAIN TEAM запущен как MAIN TEAM#...`

### Шаг 15. Выполнение команды `/setup` в Discord

1. Откройте ваш сервер **MAIN TEAM** в приложении Discord.
2. В любом текстовом канале введите символ `/` и выберите команду **`/setup`**.
3. Нажмите отправить.
4. Бот автоматически создаст все 6 категорий, 17 каналов, 6 ролей, настроит права доступа и опубликует информационные сообщения на русском языке во всех разделах. По завершении вы получите сводный отчет.

### Шаг 16. Проверка категорий, ролей, каналов и реферальной системы

После выполнения `/setup` проверьте:
1. **Категории и каналы:** на сервере должны появиться категории `━━ ИНФОРМАЦИЯ`, `━━ ИНСТРУМЕНТЫ`, `━━ РЕЗУЛЬТАТЫ`, `━━ ОБУЧЕНИЕ`, `━━ РЕФЕРАЛЬНАЯ СИСТЕМА`, `━━ ГОЛОСОВЫЕ` со всеми каналами в точном порядке.
2. **Роли:** в настройках сервера созданы роли `Owner` (выдана вам), `Admin`, `Moderator`, `Support`, `Member`, `Bot`.
3. **Проверка рефералов:**
   * Перейдите в канал `#・пригласить-друга` и введите команду `/ref`. Бот создаст вашу уникальную бесконечную ссылку `https://discord.gg/...`.
   * Введите команду `/balance` — вы увидите ваш текущий баланс (`0.00 USDT`) и счетчики приглашений.
   * Введите команду `/status` — бот покажет статус базы данных SQLite (`Доступна`) и задержку соединения.

### Шаг 17. Как перезапустить бота после ошибки или изменения настроек

Если вы хотите остановить бота в терминале Termux:
* Нажмите комбинацию клавиш `CTRL` + `C`. Бот корректно закроет соединение с базой данных SQLite и завершит работу.
* Чтобы запустить его снова, выполните:

```bash
cd ~/main-team-bot
source venv/bin/activate
python3 main.py
```

Посмотреть подробный журнал событий и ошибок можно в любой момент командой:

```bash
tail -n 50 ~/main-team-bot/logs/main_team_bot.log
```

### Шаг 18. Как поддерживать постоянную работу бота в Termux и ограничения Android

Операционная система Android агрессивно экономит заряд батареи и может принудительно закрывать фоновые приложения, когда экран телефона выключен. Чтобы бот работал стабильно в фоновом режиме на телефоне, выполните три действия:

1. **Включите блокировку сна процессора (WakeLock) в Termux:**
   Выполните в Termux команду:
   ```bash
   termux-wake-lock
   ```
   *(Или опустите шторку уведомлений Android и на уведомлении Termux нажмите кнопку **«Acquire wakelock»**).*
2. **Отключите оптимизацию батареи для приложения Termux в настройках Android:**
   * Откройте **Настройки телефона** → **Приложения** → **Termux** → **Батарея** (или «Контроль активности»).
   * Выберите **«Без ограничений»** (Unrestricted / Не экономить заряд) и разрешите работу в фоновом режиме.
3. **Запускайте бота внутри сессии `tmux` с циклом автоперезапуска:**
   Утилита `tmux` позволяет боту продолжать работу, даже если вы случайно смахнули окно Termux.
   Создайте фоновую сессию `mainteam` и запустите бота с автоматическим перезапуском при обрывах связи:

   ```bash
   tmux new -s mainteam
   ```

   Внутри открывшегося окна `tmux` выполните:

   ```bash
   cd ~/main-team-bot
   source venv/bin/activate
   while true; do python3 main.py; echo "Перезапуск через 5 секунд..."; sleep 5; done
   ```

   * Чтобы свернуть сессию `tmux` (оставив бота работать): нажмите `CTRL` + `B`, отпустите и нажмите английскую букву `D`.
   * Чтобы снова подключиться к работающему боту и посмотреть логи:
     ```bash
     tmux attach -t mainteam
     ```
   * **Ограничения Android:** Помните, что при полном выключении телефона, пропаже мобильного интернета/Wi-Fi или принудительной выгрузке приложений оболочками Xiaomi (MIUI/HyperOS), Samsung или Realme бот будет недоступен до восстановления сети. При восстановлении интернета бот автоматически переподключится к Discord, а все ожидающие 24-часового подтверждения рефералы и заявки на вывод сохранятся в базе данных `data/main_team.db`.

## <a><img src="docs/readme/chat.svg" width="35" alt="" align="absmiddle"></a>━━ 4. СПРАВОЧНИК ВСЕХ СЛЭШ-КОМАНД БОТА

### Команды участников

* **`/ref`** — Генерирует или возвращает существующую персональную ссылку приглашения участника, показывает количество переходов по данным Discord API, число подтвержденных рефералов и доступный баланс.
* **`/balance`** — Отображает финансовую сводку: доступный к выводу баланс USDT, ожидаемый баланс (рефералы на 24-часовом холде), сумму в резерве по активным заявкам на вывод и статистику приглашений.
* **`/top`** — Отображает таблицу лидеров сообщества по числу подтвержденных рефералов.
* **`/refhistory`** — Показывает последние начисления по реферальной программе и историю заявок на вывод средств со статусами и хешами транзакций (`TxID`).
* **`/withdraw`** — Подача заявки на вывод USDT. Принимает платежную сеть (`TRC20`, `BEP20`, `TON`, `POLYGON`, `ARBITRUM`, `ERC20`), адрес кошелька (с автоматической проверкой формата) и сумму (от `10.00 USDT`, при наличии минимум 20 подтвержденных рефералов для первого вывода).
* **`/service`** — Публикует форматированную карточку услуги в канале `#・чат-услуг` (название, описание, цена, контакты, автор) с анти-спам тайм-аутом.
* **`/status`** — Показывает статус соединения бота, пинг, работоспособность базы данных SQLite и общую статистику сервера.
* **`/help`** — Открывает справочник команд с разделением на пользовательские и административные.

### Команды администрации и модерации

* **`/setup`** — Автоматически создает структуру категорий, каналов и ролей, настраивает матрицу прав доступа и публикует стартовые информационные блоки.
* **`/sync`** — Проверяет структуру сервера, досоздает недостающие каналы или роли и синхронизирует права доступа без удаления существующих сообщений и без создания дубликатов.
* **`/refadmin`** — Сводная аналитическая панель реферальной системы: подтвержденные, ожидающие, вышедшие раньше 24 часов, подозрительные (`FLAGGED`) и неопределенные (`UNRESOLVED`) инвайты, а также суммы выплат.
* **`/withdrawals`** — Отображает очередь активных заявок на вывод средств (`PENDING` и `PROCESSING`) с полными реквизитами кошельков.
* **`/approve`** — Подтверждает выполненную вручную выплату по коду заявки (например, `W-00001`), требует обязательного ввода хеша транзакции (`TxID`), списывает сумму из резерва и публикует официальный отчет с маскированным кошельком в `#・реферальные-выплаты` и `#・выплаты`.
* **`/reject`** — Отклоняет заявку на вывод с указанием причины и атомарно возвращает зарезервированные средства обратно на доступный баланс участника.
* **`/service_remove`** — Удаляет объявление из канала `#・чат-услуг` по его коду (например, `S-00001`) с записью в журнал действий модерации.

## <a><img src="docs/readme/gear.svg" width="35" alt="" align="absmiddle"></a>━━ 5. КАК ОБНОВИТЬ ОПИСАНИЕ «ФЛЕШ» И «АРЕНДА ПОДАРКОВ»

В каналах `#・купить-флеш` и `#・аренда-подарков` созданы аккуратные шаблоны-заглушки без вымышленных деталей. Когда вы будете готовы разместить свой авторский текст:
1. Откройте файл `ui.py` в редакторе (`nano ~/main-team-bot/ui.py`).
2. Найдите блоки `if channel_key == "buy_flash":` и `if channel_key == "gift_rental":`.
3. Вставьте ваш текст в переменную `desc`, сохраните файл (`CTRL+O`, `Enter`, `CTRL+X`), удалите старое сообщение-шаблон в соответствующем канале Discord и выполните команду `/sync` — бот опубликует обновленное описание.

## <a><img src="docs/readme/check.svg" width="35" alt="" align="absmiddle"></a>━━ 6. АВТОМАТИЧЕСКОЕ ТЕСТИРОВАНИЕ

В проект включен набор автоматических тестов `tests/test_bot_logic.py`, проверяющий синтаксис всех модулей, точность расчетов `Decimal` / `micro-USDT`, защиту от самоприглашений, отмену при выходе до 24 часов, сохранение состояния после перезапуска БД и защиту от конкурентных двойных выводов (включая сценарий: 25 рефералов = 12.50 USDT -> вывод 10.00 USDT -> остаток 2.50 USDT).

Для запуска тестов выполните:

```bash
cd ~/main-team-bot
python3 tests/test_bot_logic.py
```

## <a><img src="docs/readme/book.svg" width="35" alt="" align="absmiddle"></a>━━ 7. УСТРАНЕНИЕ ЧАСТЫХ ОШИБОК (TROUBLESHOOTING)

* **Ошибка `PrivilegedIntentsRequired` при запуске:**
  Вы не включили переключатели `Server Members Intent` и `Message Content Intent` в Discord Developer Portal (см. Шаг 8). Включите их и нажмите `Save Changes`.
* **Команды `/` не появляются на сервере:**
  Убедитесь, что в файле `.env` указан правильный `GUILD_ID` вашего сервера, а при приглашении бота (Шаг 9) была отмечена галочка `applications.commands`. Перезапустите бота и перезайдите в приложение Discord.
* **Ошибка `Forbidden (403): Missing Permissions` во время `/setup`:**
  Откройте настройки сервера Discord → **Роли** и перетащите роль бота на самый верх списка ролей (выше ролей `Owner` и `Admin`).

---

<p align="center">
  <a href="https://t.me/cunemu"><img src="docs/readme/dm-violet.svg" alt="Написать в Telegram" width="222"></a>
</p>

<p align="center">
  <img src="docs/showcase/line.svg" alt="" width="100%">
</p>

<a id="stats"></a>

<details>
<summary><strong>Статистика проекта · языки, коммиты и календарь</strong></summary>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/discord-team-bot/stargazers"><img src="https://img.shields.io/github/stars/rnsnwk-afk/discord-team-bot?style=flat&amp;label=%D0%B7%D0%B2%D1%91%D0%B7%D0%B4%D1%8B&amp;labelColor=202E3D&amp;color=bd99ff" alt="Звёзды GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/discord-team-bot/forks"><img src="https://img.shields.io/github/forks/rnsnwk-afk/discord-team-bot?style=flat&amp;label=%D1%84%D0%BE%D1%80%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=bd99ff" alt="Форки GitHub"></a>
  <a href="https://github.com/rnsnwk-afk/discord-team-bot/commits/main/"><img src="https://img.shields.io/github/last-commit/rnsnwk-afk/discord-team-bot/main?style=flat&amp;label=%D0%BA%D0%BE%D0%BC%D0%BC%D0%B8%D1%82&amp;labelColor=202E3D&amp;color=bd99ff" alt="Последнее изменение в main"></a>
  <a href="https://github.com/rnsnwk-afk/discord-team-bot/tree/main"><img src="https://img.shields.io/github/repo-size/rnsnwk-afk/discord-team-bot?style=flat&amp;label=%D1%80%D0%B0%D0%B7%D0%BC%D0%B5%D1%80&amp;labelColor=202E3D&amp;color=bd99ff" alt="Размер репозитория"></a>
  <a href="https://github.com/rnsnwk-afk/discord-team-bot/releases"><img src="https://img.shields.io/github/downloads/rnsnwk-afk/discord-team-bot/total?style=flat&amp;label=%D0%B7%D0%B0%D0%B3%D1%80%D1%83%D0%B7%D0%BA%D0%B8&amp;labelColor=202E3D&amp;color=bd99ff" alt="Загрузки вложений релизов"></a>
  <a href="https://github.com/rnsnwk-afk/discord-team-bot/actions"><img src="https://github.com/rnsnwk-afk/discord-team-bot/actions/workflows/pages/pages-build-deployment/badge.svg" alt="Публикация сайта"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/discord-team-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chart-light.svg"><img src="docs/showcase/chart.svg" alt="8 коммитов в main. Языки проекта — Python" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/discord-team-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/grid-light.svg"><img src="docs/showcase/grid.svg" alt="Календарь активности. Активных дней — 2, рекорд подряд — 1" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/discord-team-bot/#stats"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/events-light.svg"><img src="docs/showcase/events.svg" alt="Коммиты за последние 30 дней — 8" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/discord-team-bot/tree/main"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/terminal-light.svg"><img src="docs/showcase/terminal.svg" alt="Клонировать discord-team-bot через Git" width="100%"></picture></a>
</p>

Данные на 19 декабря 2026 г. Учтены коммиты в [основной ветке](https://github.com/rnsnwk-afk/discord-team-bot/commits/main/). Доли языков рассчитаны по объёму кода в GitHub Linguist.

<p align="center">
  <a href="https://rnsnwk-afk.github.io/discord-team-bot/#stats">Статистика на сайте</a> · <a href="https://github.com/rnsnwk-afk/discord-team-bot/activity">Активность</a> · <a href="https://github.com/rnsnwk-afk/discord-team-bot/actions">Сборки</a> · <a href="https://github.com/rnsnwk-afk/discord-team-bot/releases">Релизы</a>
</p>

</details>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/chase-light.svg"><img src="docs/showcase/chase.svg" alt="Все проекты severom" width="100%"></picture></a>
</p>

<p align="center">
  <a href="https://github.com/rnsnwk-afk/discord-team-bot/discussions"><img src="docs/showcase/discuss.svg" alt="Обсудить" width="133"></a> &nbsp; <a href="https://github.com/rnsnwk-afk/discord-team-bot/releases/tag/showcase-2026.12"><img src="docs/showcase/assets.svg" alt="Оформление" width="161"></a>
</p>

<p align="center">
  <a href="https://rnsnwk-afk.github.io/rnsnwk-afk/">Портфолио</a> · <a href="https://github.com/rnsnwk-afk/discord-team-bot/releases">Релизы</a> · <a href="LICENSE">Лицензия</a> · <a href="docs/showcase/README.md">Об оформлении</a>
</p>

<p align="center">
  <a href="#top"><picture><source media="(prefers-color-scheme: light)" srcset="docs/showcase/footer-light.svg"><img src="docs/showcase/footer.svg" alt="Наверх" width="100%"></picture></a>
</p>
