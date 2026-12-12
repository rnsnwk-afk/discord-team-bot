"""
Asynchronous SQLite database layer for MAIN TEAM Discord Bot.
Uses aiosqlite (with a clean fallback adapter if aiosqlite is unavailable in test environments),
WAL journal mode, foreign keys, and serialized write locking to prevent race conditions,
duplicate referral rewards, or double withdrawals.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sqlite3
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Dict, List, Optional, Tuple

try:
    import aiosqlite
    HAS_AIOSQLITE = True
except ImportError:
    aiosqlite = None  # type: ignore
    HAS_AIOSQLITE = False

logger = logging.getLogger("main_team.database")


class _FallbackAsyncCursor:
    """Minimal async wrapper around sqlite3.Cursor for environments without aiosqlite installed."""

    def __init__(self, cursor: sqlite3.Cursor) -> None:
        self._cursor = cursor

    @property
    def lastrowid(self) -> Optional[int]:
        return self._cursor.lastrowid

    @property
    def rowcount(self) -> int:
        return self._cursor.rowcount

    async def fetchone(self) -> Optional[sqlite3.Row]:
        return self._cursor.fetchone()

    async def fetchall(self) -> List[sqlite3.Row]:
        return self._cursor.fetchall()

    async def close(self) -> None:
        self._cursor.close()


class _FallbackAsyncConnection:
    """Minimal async wrapper around sqlite3.Connection matching aiosqlite's interface."""

    def __init__(self, path: str) -> None:
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row

    @property
    def row_factory(self) -> Any:
        return self._conn.row_factory

    @row_factory.setter
    def row_factory(self, factory: Any) -> None:
        self._conn.row_factory = factory

    async def execute(self, sql: str, parameters: Tuple[Any, ...] = ()) -> _FallbackAsyncCursor:
        cur = self._conn.execute(sql, parameters)
        return _FallbackAsyncCursor(cur)

    async def executescript(self, sql_script: str) -> None:
        self._conn.executescript(sql_script)

    async def commit(self) -> None:
        self._conn.commit()

    async def rollback(self) -> None:
        self._conn.rollback()

    async def close(self) -> None:
        self._conn.close()


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS guild_settings (
    guild_id INTEGER PRIMARY KEY,
    owner_role_id INTEGER,
    admin_role_id INTEGER,
    moderator_role_id INTEGER,
    support_role_id INTEGER,
    member_role_id INTEGER,
    bot_role_id INTEGER,
    channel_map_json TEXT NOT NULL DEFAULT '{}',
    category_map_json TEXT NOT NULL DEFAULT '{}',
    leaderboard_message_id INTEGER,
    setup_completed_at INTEGER,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    username TEXT NOT NULL,
    display_name TEXT NOT NULL,
    account_created_at INTEGER,
    first_seen_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS invitation_links (
    invite_code TEXT PRIMARY KEY,
    guild_id INTEGER NOT NULL,
    inviter_id INTEGER NOT NULL,
    channel_id INTEGER,
    uses INTEGER NOT NULL DEFAULT 0,
    max_uses INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    FOREIGN KEY (inviter_id) REFERENCES users(user_id)
);

CREATE INDEX IF NOT EXISTS idx_invitation_links_guild_inviter
    ON invitation_links(guild_id, inviter_id);

CREATE TABLE IF NOT EXISTS referral_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    invited_user_id INTEGER NOT NULL UNIQUE,
    inviter_user_id INTEGER,
    invite_code TEXT,
    status TEXT NOT NULL CHECK(status IN ('PENDING', 'CONFIRMED', 'LEFT_EARLY', 'FLAGGED', 'UNRESOLVED', 'REJECTED')),
    suspicious_reason TEXT,
    joined_at INTEGER NOT NULL,
    eligible_at INTEGER NOT NULL,
    confirmed_at INTEGER,
    left_at INTEGER,
    reward_micro_usdt INTEGER NOT NULL DEFAULT 0,
    updated_at INTEGER NOT NULL,
    FOREIGN KEY (invited_user_id) REFERENCES users(user_id),
    FOREIGN KEY (inviter_user_id) REFERENCES users(user_id)
);

CREATE INDEX IF NOT EXISTS idx_referral_records_status_eligible
    ON referral_records(status, eligible_at);
CREATE INDEX IF NOT EXISTS idx_referral_records_inviter_status
    ON referral_records(inviter_user_id, status);

CREATE TABLE IF NOT EXISTS referral_rewards (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    referral_id INTEGER NOT NULL UNIQUE,
    inviter_user_id INTEGER NOT NULL,
    invited_user_id INTEGER NOT NULL UNIQUE,
    amount_micro_usdt INTEGER NOT NULL CHECK(amount_micro_usdt > 0),
    created_at INTEGER NOT NULL,
    note TEXT,
    FOREIGN KEY (referral_id) REFERENCES referral_records(id),
    FOREIGN KEY (inviter_user_id) REFERENCES users(user_id),
    FOREIGN KEY (invited_user_id) REFERENCES users(user_id)
);

CREATE INDEX IF NOT EXISTS idx_referral_rewards_inviter
    ON referral_rewards(inviter_user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS user_balances (
    user_id INTEGER PRIMARY KEY,
    available_micro_usdt INTEGER NOT NULL DEFAULT 0 CHECK(available_micro_usdt >= 0),
    reserved_micro_usdt INTEGER NOT NULL DEFAULT 0 CHECK(reserved_micro_usdt >= 0),
    total_earned_micro_usdt INTEGER NOT NULL DEFAULT 0 CHECK(total_earned_micro_usdt >= 0),
    total_withdrawn_micro_usdt INTEGER NOT NULL DEFAULT 0 CHECK(total_withdrawn_micro_usdt >= 0),
    confirmed_referrals INTEGER NOT NULL DEFAULT 0 CHECK(confirmed_referrals >= 0),
    updated_at INTEGER NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

CREATE TABLE IF NOT EXISTS withdrawal_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    withdrawal_code TEXT NOT NULL UNIQUE,
    guild_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    amount_micro_usdt INTEGER NOT NULL CHECK(amount_micro_usdt > 0),
    network TEXT NOT NULL,
    wallet_address TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('PENDING', 'PROCESSING', 'PAID', 'REJECTED')),
    tx_hash TEXT UNIQUE,
    rejection_reason TEXT,
    staff_message_id INTEGER,
    processed_by INTEGER,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    processed_at INTEGER,
    FOREIGN KEY (user_id) REFERENCES users(user_id)
);

CREATE INDEX IF NOT EXISTS idx_withdrawal_requests_status
    ON withdrawal_requests(status, created_at ASC);
CREATE INDEX IF NOT EXISTS idx_withdrawal_requests_user
    ON withdrawal_requests(user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS withdrawal_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    withdrawal_id INTEGER NOT NULL,
    actor_user_id INTEGER NOT NULL,
    previous_status TEXT,
    new_status TEXT NOT NULL,
    details TEXT,
    created_at INTEGER NOT NULL,
    FOREIGN KEY (withdrawal_id) REFERENCES withdrawal_requests(id)
);

CREATE TABLE IF NOT EXISTS admin_actions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id INTEGER NOT NULL,
    admin_user_id INTEGER NOT NULL,
    action_type TEXT NOT NULL,
    target_id TEXT,
    details TEXT,
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS service_listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_code TEXT NOT NULL UNIQUE,
    guild_id INTEGER NOT NULL,
    author_user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    price TEXT NOT NULL,
    contact_info TEXT NOT NULL,
    channel_id INTEGER,
    message_id INTEGER,
    status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK(status IN ('ACTIVE', 'REMOVED')),
    removed_by INTEGER,
    removal_reason TEXT,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    FOREIGN KEY (author_user_id) REFERENCES users(user_id)
);

CREATE INDEX IF NOT EXISTS idx_service_listings_author
    ON service_listings(author_user_id, created_at DESC);
"""


class Database:
    """
    Thread-safe, async-safe SQLite database manager for MAIN TEAM Bot.
    All mutating transactions acquire an asyncio.Lock and execute inside an explicit
    BEGIN IMMEDIATE ... COMMIT/ROLLBACK transaction block to prevent race conditions.
    """

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path
        self._conn: Optional[Any] = None
        self._write_lock = asyncio.Lock()

    async def connect(self) -> None:
        """Open connection, enable WAL mode and foreign keys, and initialize schema."""
        if self._conn is not None:
            return

        if HAS_AIOSQLITE:
            self._conn = await aiosqlite.connect(self.db_path, isolation_level=None)
            self._conn.row_factory = aiosqlite.Row
        else:
            logger.warning("aiosqlite не найден, используется встроенный асинхронный адаптер sqlite3.")
            self._conn = _FallbackAsyncConnection(self.db_path)

        await self._conn.execute("PRAGMA journal_mode = WAL;")
        await self._conn.execute("PRAGMA synchronous = NORMAL;")
        await self._conn.execute("PRAGMA foreign_keys = ON;")
        await self._conn.execute("PRAGMA busy_timeout = 5000;")
        await self._conn.executescript(SCHEMA_SQL)
        await self._conn.execute("PRAGMA foreign_keys = ON;")
        logger.info("База данных успешно инициализирована: %s", self.db_path)

    async def close(self) -> None:
        """Gracefully close the SQLite database connection."""
        async with self._write_lock:
            if self._conn is not None:
                await self._conn.close()
                self._conn = None
                logger.info("Соединение с базой данных закрыто.")

    async def is_healthy(self) -> bool:
        """Check whether the database connection is active and responsive."""
        if self._conn is None:
            return False
        try:
            cur = await self._conn.execute("SELECT 1;")
            row = await cur.fetchone()
            await cur.close()
            return row is not None and row[0] == 1
        except Exception as exc:
            logger.error("Ошибка проверки доступности БД: %s", exc)
            return False

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[Any]:
        """
        Execute an atomic write transaction serialized by an asyncio.Lock
        and SQLite's BEGIN IMMEDIATE transaction boundary.
        """
        if self._conn is None:
            await self.connect()
        assert self._conn is not None

        async with self._write_lock:
            await self._conn.execute("BEGIN IMMEDIATE;")
            try:
                yield self._conn
                await self._conn.execute("COMMIT;")
            except Exception:
                await self._conn.execute("ROLLBACK;")
                raise

    async def _fetchone_dict(self, sql: str, params: Tuple[Any, ...] = ()) -> Optional[Dict[str, Any]]:
        if self._conn is None:
            await self.connect()
        assert self._conn is not None
        cur = await self._conn.execute(sql, params)
        row = await cur.fetchone()
        await cur.close()
        return dict(row) if row is not None else None

    async def _fetchall_dicts(self, sql: str, params: Tuple[Any, ...] = ()) -> List[Dict[str, Any]]:
        if self._conn is None:
            await self.connect()
        assert self._conn is not None
        cur = await self._conn.execute(sql, params)
        rows = await cur.fetchall()
        await cur.close()
        return [dict(r) for r in rows]

    async def _upsert_user_in_tx(
        self,
        conn: Any,
        user_id: int,
        username: str,
        display_name: str,
        account_created_at: Optional[int] = None,
        now_ts: Optional[int] = None,
    ) -> None:
        now = now_ts or int(time.time())
        await conn.execute(
            """
            INSERT INTO users (user_id, username, display_name, account_created_at, first_seen_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                username = excluded.username,
                display_name = excluded.display_name,
                account_created_at = COALESCE(excluded.account_created_at, users.account_created_at),
                updated_at = excluded.updated_at;
            """,
            (user_id, username, display_name, account_created_at, now, now),
        )
        await conn.execute(
            """
            INSERT INTO user_balances (
                user_id, available_micro_usdt, reserved_micro_usdt,
                total_earned_micro_usdt, total_withdrawn_micro_usdt,
                confirmed_referrals, updated_at
            )
            VALUES (?, 0, 0, 0, 0, 0, ?)
            ON CONFLICT(user_id) DO NOTHING;
            """,
            (user_id, now),
        )

    async def upsert_user(
        self,
        user_id: int,
        username: str,
        display_name: str,
        account_created_at: Optional[int] = None,
    ) -> None:
        """Register or update a Discord user and ensure their balance record exists."""
        async with self.transaction() as conn:
            await self._upsert_user_in_tx(conn, user_id, username, display_name, account_created_at)

    async def save_guild_settings(
        self,
        guild_id: int,
        role_ids: Dict[str, int],
        channel_map: Dict[str, int],
        category_map: Dict[str, int],
        leaderboard_message_id: Optional[int] = None,
    ) -> None:
        now = int(time.time())
        async with self.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO guild_settings (
                    guild_id, owner_role_id, admin_role_id, moderator_role_id,
                    support_role_id, member_role_id, bot_role_id,
                    channel_map_json, category_map_json, leaderboard_message_id,
                    setup_completed_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    owner_role_id = COALESCE(excluded.owner_role_id, guild_settings.owner_role_id),
                    admin_role_id = COALESCE(excluded.admin_role_id, guild_settings.admin_role_id),
                    moderator_role_id = COALESCE(excluded.moderator_role_id, guild_settings.moderator_role_id),
                    support_role_id = COALESCE(excluded.support_role_id, guild_settings.support_role_id),
                    member_role_id = COALESCE(excluded.member_role_id, guild_settings.member_role_id),
                    bot_role_id = COALESCE(excluded.bot_role_id, guild_settings.bot_role_id),
                    channel_map_json = excluded.channel_map_json,
                    category_map_json = excluded.category_map_json,
                    leaderboard_message_id = COALESCE(excluded.leaderboard_message_id, guild_settings.leaderboard_message_id),
                    setup_completed_at = COALESCE(guild_settings.setup_completed_at, excluded.setup_completed_at),
                    updated_at = excluded.updated_at;
                """,
                (
                    guild_id,
                    role_ids.get("owner"),
                    role_ids.get("admin"),
                    role_ids.get("moderator"),
                    role_ids.get("support"),
                    role_ids.get("member"),
                    role_ids.get("bot"),
                    json.dumps(channel_map),
                    json.dumps(category_map),
                    leaderboard_message_id,
                    now,
                    now,
                ),
            )

    async def update_leaderboard_message_id(self, guild_id: int, message_id: int) -> None:
        now = int(time.time())
        async with self.transaction() as conn:
            await conn.execute(
                "UPDATE guild_settings SET leaderboard_message_id = ?, updated_at = ? WHERE guild_id = ?;",
                (message_id, now, guild_id),
            )

    async def get_guild_settings(self, guild_id: int) -> Optional[Dict[str, Any]]:
        row = await self._fetchone_dict("SELECT * FROM guild_settings WHERE guild_id = ?;", (guild_id,))
        if not row:
            return None
        row["channel_map"] = json.loads(row.get("channel_map_json") or "{}")
        row["category_map"] = json.loads(row.get("category_map_json") or "{}")
        return row

    async def save_invitation_link(
        self,
        invite_code: str,
        guild_id: int,
        inviter_id: int,
        inviter_username: str,
        inviter_display_name: str,
        channel_id: Optional[int],
        uses: int = 0,
        max_uses: int = 0,
    ) -> None:
        now = int(time.time())
        async with self.transaction() as conn:
            await self._upsert_user_in_tx(conn, inviter_id, inviter_username, inviter_display_name, now_ts=now)
            await conn.execute(
                """
                INSERT INTO invitation_links (
                    invite_code, guild_id, inviter_id, channel_id, uses, max_uses, is_active, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                ON CONFLICT(invite_code) DO UPDATE SET
                    uses = excluded.uses,
                    is_active = 1,
                    updated_at = excluded.updated_at;
                """,
                (invite_code, guild_id, inviter_id, channel_id, uses, max_uses, now, now),
            )

    async def get_user_active_invite(self, guild_id: int, inviter_id: int) -> Optional[Dict[str, Any]]:
        return await self._fetchone_dict(
            """
            SELECT * FROM invitation_links
            WHERE guild_id = ? AND inviter_id = ? AND is_active = 1
            ORDER BY created_at DESC LIMIT 1;
            """,
            (guild_id, inviter_id),
        )

    async def get_guild_invites(self, guild_id: int) -> List[Dict[str, Any]]:
        return await self._fetchall_dicts(
            "SELECT * FROM invitation_links WHERE guild_id = ? AND is_active = 1;",
            (guild_id,),
        )

    async def update_invite_uses(self, invite_code: str, uses: int) -> None:
        now = int(time.time())
        async with self.transaction() as conn:
            await conn.execute(
                "UPDATE invitation_links SET uses = ?, updated_at = ? WHERE invite_code = ?;",
                (uses, now, invite_code),
            )

    async def deactivate_invite(self, invite_code: str) -> None:
        now = int(time.time())
        async with self.transaction() as conn:
            await conn.execute(
                "UPDATE invitation_links SET is_active = 0, updated_at = ? WHERE invite_code = ?;",
                (now, invite_code),
            )

    async def record_member_join(
        self,
        guild_id: int,
        invited_user_id: int,
        invited_username: str,
        invited_display_name: str,
        invited_account_created_at: Optional[int],
        inviter_user_id: Optional[int],
        inviter_username: Optional[str],
        inviter_display_name: Optional[str],
        invite_code: Optional[str],
        hold_seconds: int,
        joined_at: Optional[int] = None,
        unresolved: bool = False,
        suspicious_reason: Optional[str] = None,
    ) -> Tuple[str, Optional[Dict[str, Any]]]:
        now = joined_at if joined_at is not None else int(time.time())
        eligible_at = now + hold_seconds

        async with self.transaction() as conn:
            await self._upsert_user_in_tx(
                conn,
                invited_user_id,
                invited_username,
                invited_display_name,
                account_created_at=invited_account_created_at,
                now_ts=now,
            )
            if inviter_user_id is not None:
                await self._upsert_user_in_tx(
                    conn,
                    inviter_user_id,
                    inviter_username or str(inviter_user_id),
                    inviter_display_name or str(inviter_user_id),
                    now_ts=now,
                )

            cur = await conn.execute(
                "SELECT * FROM referral_records WHERE invited_user_id = ?;",
                (invited_user_id,),
            )
            existing = await cur.fetchone()
            await cur.close()

            if existing is not None:
                existing_dict = dict(existing)
                if existing_dict["status"] == "CONFIRMED":
                    return "ALREADY_CONFIRMED", existing_dict
                return "ALREADY_TRACKED", existing_dict

            if inviter_user_id is not None and inviter_user_id == invited_user_id:
                await conn.execute(
                    """
                    INSERT INTO referral_records (
                        guild_id, invited_user_id, inviter_user_id, invite_code,
                        status, suspicious_reason, joined_at, eligible_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, 'REJECTED', 'Самоприглашение (Self-invite)', ?, ?, ?);
                    """,
                    (guild_id, invited_user_id, inviter_user_id, invite_code, now, eligible_at, now),
                )
                return "SELF_INVITE", None

            if unresolved or inviter_user_id is None:
                status = "UNRESOLVED"
                reason = suspicious_reason or "Не удалось однозначно определить использованную ссылку приглашения."
            elif suspicious_reason:
                status = "FLAGGED"
                reason = suspicious_reason
            else:
                status = "PENDING"
                reason = None

            await conn.execute(
                """
                INSERT INTO referral_records (
                    guild_id, invited_user_id, inviter_user_id, invite_code,
                    status, suspicious_reason, joined_at, eligible_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?);
                """,
                (guild_id, invited_user_id, inviter_user_id, invite_code, status, reason, now, eligible_at, now),
            )

            cur2 = await conn.execute(
                "SELECT * FROM referral_records WHERE invited_user_id = ?;",
                (invited_user_id,),
            )
            created_row = await cur2.fetchone()
            await cur2.close()
            created_dict = dict(created_row) if created_row else None

            if status == "UNRESOLVED":
                return "UNRESOLVED", created_dict
            if status == "FLAGGED":
                return "FLAGGED", created_dict
            return "PENDING_CREATED", created_dict

    async def mark_member_left(self, guild_id: int, invited_user_id: int, left_at: Optional[int] = None) -> bool:
        now = left_at if left_at is not None else int(time.time())
        async with self.transaction() as conn:
            cur = await conn.execute(
                """
                UPDATE referral_records
                SET status = 'LEFT_EARLY', left_at = ?, updated_at = ?
                WHERE guild_id = ? AND invited_user_id = ? AND status = 'PENDING';
                """,
                (now, now, guild_id, invited_user_id),
            )
            changed = (cur.rowcount or 0) > 0
            await cur.close()
            return changed

    async def get_due_pending_referrals(self, guild_id: int, now_ts: Optional[int] = None) -> List[Dict[str, Any]]:
        now = now_ts if now_ts is not None else int(time.time())
        return await self._fetchall_dicts(
            """
            SELECT * FROM referral_records
            WHERE guild_id = ? AND status = 'PENDING' AND eligible_at <= ?
            ORDER BY eligible_at ASC;
            """,
            (guild_id, now),
        )

    async def confirm_referral_and_reward(
        self,
        referral_id: int,
        reward_micro_usdt: int,
        now_ts: Optional[int] = None,
    ) -> Tuple[bool, str]:
        now = now_ts if now_ts is not None else int(time.time())
        async with self.transaction() as conn:
            cur = await conn.execute(
                "SELECT * FROM referral_records WHERE id = ?;",
                (referral_id,),
            )
            ref = await cur.fetchone()
            await cur.close()

            if ref is None:
                return False, "Запись реферала не найдена."

            ref_dict = dict(ref)
            if ref_dict["status"] == "CONFIRMED":
                return False, "Реферал уже был подтвержден ранее."
            if ref_dict["status"] != "PENDING":
                return False, f"Невозможно подтвердить реферала в статусе {ref_dict['status']}."

            inviter_id = ref_dict["inviter_user_id"]
            invited_id = ref_dict["invited_user_id"]
            if not inviter_id or inviter_id == invited_id:
                return False, "Некорректный пригласивший пользователь."

            cur_rew = await conn.execute(
                "SELECT id FROM referral_rewards WHERE invited_user_id = ? OR referral_id = ?;",
                (invited_id, referral_id),
            )
            existing_rew = await cur_rew.fetchone()
            await cur_rew.close()
            if existing_rew is not None:
                return False, "Награда за этого участника уже начислялась."

            await conn.execute(
                """
                UPDATE referral_records
                SET status = 'CONFIRMED', confirmed_at = ?, reward_micro_usdt = ?, updated_at = ?
                WHERE id = ? AND status = 'PENDING';
                """,
                (now, reward_micro_usdt, now, referral_id),
            )

            await conn.execute(
                """
                INSERT INTO referral_rewards (
                    referral_id, inviter_user_id, invited_user_id, amount_micro_usdt, created_at, note
                )
                VALUES (?, ?, ?, ?, ?, 'Подтверждение реферала после 24 часов на сервере');
                """,
                (referral_id, inviter_id, invited_id, reward_micro_usdt, now),
            )

            await conn.execute(
                """
                INSERT INTO user_balances (
                    user_id, available_micro_usdt, reserved_micro_usdt,
                    total_earned_micro_usdt, total_withdrawn_micro_usdt,
                    confirmed_referrals, updated_at
                )
                VALUES (?, ?, 0, ?, 0, 1, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    available_micro_usdt = user_balances.available_micro_usdt + excluded.available_micro_usdt,
                    total_earned_micro_usdt = user_balances.total_earned_micro_usdt + excluded.total_earned_micro_usdt,
                    confirmed_referrals = user_balances.confirmed_referrals + 1,
                    updated_at = excluded.updated_at;
                """,
                (inviter_id, reward_micro_usdt, reward_micro_usdt, now),
            )

            return True, "Награда успешно начислена."

    async def get_user_referral_stats(self, guild_id: int, user_id: int, reward_per_ref_micro: int) -> Dict[str, Any]:
        bal = await self._fetchone_dict(
            "SELECT * FROM user_balances WHERE user_id = ?;",
            (user_id,),
        )
        counts = await self._fetchall_dicts(
            """
            SELECT status, COUNT(*) as cnt
            FROM referral_records
            WHERE guild_id = ? AND inviter_user_id = ?
            GROUP BY status;
            """,
            (guild_id, user_id),
        )
        status_map = {row["status"]: int(row["cnt"]) for row in counts}
        pending_count = status_map.get("PENDING", 0)
        confirmed_count = bal["confirmed_referrals"] if bal else status_map.get("CONFIRMED", 0)

        return {
            "available_micro_usdt": int(bal["available_micro_usdt"]) if bal else 0,
            "reserved_micro_usdt": int(bal["reserved_micro_usdt"]) if bal else 0,
            "pending_reward_micro_usdt": pending_count * reward_per_ref_micro,
            "total_earned_micro_usdt": int(bal["total_earned_micro_usdt"]) if bal else 0,
            "total_withdrawn_micro_usdt": int(bal["total_withdrawn_micro_usdt"]) if bal else 0,
            "confirmed_count": int(confirmed_count),
            "pending_count": int(pending_count),
            "flagged_count": int(status_map.get("FLAGGED", 0)),
            "left_early_count": int(status_map.get("LEFT_EARLY", 0)),
        }

    async def get_top_inviters(self, limit: int = 10) -> List[Dict[str, Any]]:
        return await self._fetchall_dicts(
            """
            SELECT
                b.user_id,
                u.username,
                u.display_name,
                b.confirmed_referrals,
                b.total_earned_micro_usdt,
                b.available_micro_usdt
            FROM user_balances b
            JOIN users u ON u.user_id = b.user_id
            WHERE b.confirmed_referrals > 0
            ORDER BY b.confirmed_referrals DESC, b.total_earned_micro_usdt DESC, b.user_id ASC
            LIMIT ?;
            """,
            (limit,),
        )

    async def get_user_history(self, user_id: int, limit: int = 10) -> Dict[str, List[Dict[str, Any]]]:
        rewards = await self._fetchall_dicts(
            """
            SELECT r.*, u.username AS invited_username, u.display_name AS invited_display_name
            FROM referral_rewards r
            LEFT JOIN users u ON u.user_id = r.invited_user_id
            WHERE r.inviter_user_id = ?
            ORDER BY r.created_at DESC
            LIMIT ?;
            """,
            (user_id, limit),
        )
        withdrawals = await self._fetchall_dicts(
            """
            SELECT *
            FROM withdrawal_requests
            WHERE user_id = ?
            ORDER BY created_at DESC
            LIMIT ?;
            """,
            (user_id, limit),
        )
        return {"rewards": rewards, "withdrawals": withdrawals}

    async def create_withdrawal_request(
        self,
        guild_id: int,
        user_id: int,
        username: str,
        display_name: str,
        amount_micro_usdt: int,
        network: str,
        wallet_address: str,
        min_withdrawal_micro_usdt: int,
        min_confirmed_refs_first_withdraw: int,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        if amount_micro_usdt < min_withdrawal_micro_usdt:
            return (
                False,
                "Сумма меньше минимального порога для вывода.",
                None,
            )

        now = int(time.time())
        async with self.transaction() as conn:
            await self._upsert_user_in_tx(conn, user_id, username, display_name, now_ts=now)

            cur = await conn.execute(
                "SELECT * FROM user_balances WHERE user_id = ?;",
                (user_id,),
            )
            bal_row = await cur.fetchone()
            await cur.close()
            if bal_row is None:
                return False, "Баланс пользователя не найден.", None

            bal = dict(bal_row)
            available = int(bal["available_micro_usdt"])
            confirmed_refs = int(bal["confirmed_referrals"])
            total_withdrawn = int(bal["total_withdrawn_micro_usdt"])

            if total_withdrawn == 0 and confirmed_refs < min_confirmed_refs_first_withdraw:
                return (
                    False,
                    f"Для первого вывода необходимо минимум {min_confirmed_refs_first_withdraw} подтвержденных рефералов "
                    f"(у вас подтверждено: {confirmed_refs}).",
                    None,
                )

            if available < amount_micro_usdt:
                return (
                    False,
                    "Недостаточно доступных средств на балансе для вывода запрошенной суммы.",
                    None,
                )

            cur_pend = await conn.execute(
                """
                SELECT COUNT(*) AS cnt FROM withdrawal_requests
                WHERE user_id = ? AND status IN ('PENDING', 'PROCESSING');
                """,
                (user_id,),
            )
            pend_row = await cur_pend.fetchone()
            await cur_pend.close()
            if pend_row and int(pend_row["cnt"]) >= 3:
                return (
                    False,
                    "У вас уже есть 3 активные заявки на вывод в обработке. Дождитесь решения администрации.",
                    None,
                )

            cur_upd = await conn.execute(
                """
                UPDATE user_balances
                SET available_micro_usdt = available_micro_usdt - ?,
                    reserved_micro_usdt = reserved_micro_usdt + ?,
                    updated_at = ?
                WHERE user_id = ? AND available_micro_usdt >= ?;
                """,
                (amount_micro_usdt, amount_micro_usdt, now, user_id, amount_micro_usdt),
            )
            if (cur_upd.rowcount or 0) == 0:
                await cur_upd.close()
                return False, "Не удалось зарезервировать средства (недостаточный баланс).", None
            await cur_upd.close()

            cur_ins = await conn.execute(
                """
                INSERT INTO withdrawal_requests (
                    withdrawal_code, guild_id, user_id, amount_micro_usdt,
                    network, wallet_address, status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, 'PENDING', ?, ?);
                """,
                (f"TMP-{now}-{user_id}", guild_id, user_id, amount_micro_usdt, network, wallet_address, now, now),
            )
            withdrawal_id = int(cur_ins.lastrowid or 0)
            await cur_ins.close()

            withdrawal_code = f"W-{withdrawal_id:05d}"
            await conn.execute(
                "UPDATE withdrawal_requests SET withdrawal_code = ? WHERE id = ?;",
                (withdrawal_code, withdrawal_id),
            )

            await conn.execute(
                """
                INSERT INTO withdrawal_audit_logs (
                    withdrawal_id, actor_user_id, previous_status, new_status, details, created_at
                )
                VALUES (?, ?, NULL, 'PENDING', ?, ?);
                """,
                (
                    withdrawal_id,
                    user_id,
                    f"Создана заявка на вывод ({network}, {wallet_address})",
                    now,
                ),
            )

            cur_get = await conn.execute("SELECT * FROM withdrawal_requests WHERE id = ?;", (withdrawal_id,))
            created_req = await cur_get.fetchone()
            await cur_get.close()

            return True, "Заявка на вывод успешно создана.", dict(created_req) if created_req else None

    async def set_withdrawal_staff_message(self, withdrawal_id: int, message_id: int) -> None:
        now = int(time.time())
        async with self.transaction() as conn:
            await conn.execute(
                "UPDATE withdrawal_requests SET staff_message_id = ?, updated_at = ? WHERE id = ?;",
                (message_id, now, withdrawal_id),
            )

    async def mark_withdrawal_processing(
        self,
        withdrawal_id: int,
        admin_user_id: int,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        now = int(time.time())
        async with self.transaction() as conn:
            cur = await conn.execute("SELECT * FROM withdrawal_requests WHERE id = ?;", (withdrawal_id,))
            req = await cur.fetchone()
            await cur.close()
            if req is None:
                return False, f"Заявка #{withdrawal_id} не найдена.", None

            req_dict = dict(req)
            if req_dict["status"] != "PENDING":
                return False, f"Заявка #{withdrawal_id} уже находится в статусе {req_dict['status']}.", req_dict

            await conn.execute(
                """
                UPDATE withdrawal_requests
                SET status = 'PROCESSING', processed_by = ?, updated_at = ?
                WHERE id = ? AND status = 'PENDING';
                """,
                (admin_user_id, now, withdrawal_id),
            )
            await conn.execute(
                """
                INSERT INTO withdrawal_audit_logs (
                    withdrawal_id, actor_user_id, previous_status, new_status, details, created_at
                )
                VALUES (?, ?, 'PENDING', 'PROCESSING', 'Взята в обработку администратором', ?);
                """,
                (withdrawal_id, admin_user_id, now),
            )
            cur2 = await conn.execute("SELECT * FROM withdrawal_requests WHERE id = ?;", (withdrawal_id,))
            updated = await cur2.fetchone()
            await cur2.close()
            return True, "Заявка переведена в статус PROCESSING.", dict(updated) if updated else None

    async def approve_withdrawal(
        self,
        withdrawal_id: int,
        admin_user_id: int,
        tx_hash: str,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        now = int(time.time())
        clean_hash = tx_hash.strip()

        async with self.transaction() as conn:
            cur = await conn.execute("SELECT * FROM withdrawal_requests WHERE id = ?;", (withdrawal_id,))
            req = await cur.fetchone()
            await cur.close()

            if req is None:
                return False, f"Заявка #{withdrawal_id} не найдена.", None

            req_dict = dict(req)
            prev_status = req_dict["status"]
            if prev_status == "PAID":
                return False, f"Заявка {req_dict['withdrawal_code']} уже была оплачена ранее.", req_dict
            if prev_status == "REJECTED":
                return False, f"Заявка {req_dict['withdrawal_code']} была отклонена и не может быть оплачена.", req_dict

            cur_tx = await conn.execute(
                "SELECT id, withdrawal_code FROM withdrawal_requests WHERE tx_hash = ?;",
                (clean_hash,),
            )
            dup_tx = await cur_tx.fetchone()
            await cur_tx.close()
            if dup_tx is not None:
                return (
                    False,
                    f"Транзакция с хешем «{clean_hash}» уже привязана к заявке {dup_tx['withdrawal_code']}.",
                    None,
                )

            user_id = int(req_dict["user_id"])
            amount = int(req_dict["amount_micro_usdt"])

            cur_bal = await conn.execute(
                """
                UPDATE user_balances
                SET reserved_micro_usdt = reserved_micro_usdt - ?,
                    total_withdrawn_micro_usdt = total_withdrawn_micro_usdt + ?,
                    updated_at = ?
                WHERE user_id = ? AND reserved_micro_usdt >= ?;
                """,
                (amount, amount, now, user_id, amount),
            )
            if (cur_bal.rowcount or 0) == 0:
                await cur_bal.close()
                return False, "Ошибка целостности резерва баланса пользователя.", None
            await cur_bal.close()

            if prev_status == "PENDING":
                await conn.execute(
                    """
                    INSERT INTO withdrawal_audit_logs (
                        withdrawal_id, actor_user_id, previous_status, new_status, details, created_at
                    )
                    VALUES (?, ?, 'PENDING', 'PROCESSING', 'Автоматический переход при подтверждении выплаты', ?);
                    """,
                    (withdrawal_id, admin_user_id, now),
                )

            await conn.execute(
                """
                UPDATE withdrawal_requests
                SET status = 'PAID',
                    tx_hash = ?,
                    processed_by = ?,
                    processed_at = ?,
                    updated_at = ?
                WHERE id = ?;
                """,
                (clean_hash, admin_user_id, now, now, withdrawal_id),
            )

            await conn.execute(
                """
                INSERT INTO withdrawal_audit_logs (
                    withdrawal_id, actor_user_id, previous_status, new_status, details, created_at
                )
                VALUES (?, ?, ?, 'PAID', ?, ?);
                """,
                (
                    withdrawal_id,
                    admin_user_id,
                    "PROCESSING" if prev_status == "PENDING" else prev_status,
                    f"Выплата подтверждена. TxHash: {clean_hash}",
                    now,
                ),
            )

            await conn.execute(
                """
                INSERT INTO admin_actions (guild_id, admin_user_id, action_type, target_id, details, created_at)
                VALUES (?, ?, 'APPROVE_WITHDRAWAL', ?, ?, ?);
                """,
                (
                    int(req_dict["guild_id"]),
                    admin_user_id,
                    req_dict["withdrawal_code"],
                    f"Оплачено {amount} micro-USDT, TxHash={clean_hash}",
                    now,
                ),
            )

            cur_final = await conn.execute("SELECT * FROM withdrawal_requests WHERE id = ?;", (withdrawal_id,))
            final_row = await cur_final.fetchone()
            await cur_final.close()

            return True, "Выплата успешно подтверждена.", dict(final_row) if final_row else None

    async def reject_withdrawal(
        self,
        withdrawal_id: int,
        admin_user_id: int,
        reason: str,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        now = int(time.time())
        clean_reason = reason.strip() or "Причина не указана администратором."

        async with self.transaction() as conn:
            cur = await conn.execute("SELECT * FROM withdrawal_requests WHERE id = ?;", (withdrawal_id,))
            req = await cur.fetchone()
            await cur.close()

            if req is None:
                return False, f"Заявка #{withdrawal_id} не найдена.", None

            req_dict = dict(req)
            prev_status = req_dict["status"]
            if prev_status == "PAID":
                return False, f"Заявка {req_dict['withdrawal_code']} уже оплачена и не может быть отклонена.", req_dict
            if prev_status == "REJECTED":
                return False, f"Заявка {req_dict['withdrawal_code']} уже была отклонена ранее.", req_dict

            user_id = int(req_dict["user_id"])
            amount = int(req_dict["amount_micro_usdt"])

            cur_bal = await conn.execute(
                """
                UPDATE user_balances
                SET reserved_micro_usdt = reserved_micro_usdt - ?,
                    available_micro_usdt = available_micro_usdt + ?,
                    updated_at = ?
                WHERE user_id = ? AND reserved_micro_usdt >= ?;
                """,
                (amount, amount, now, user_id, amount),
            )
            if (cur_bal.rowcount or 0) == 0:
                await cur_bal.close()
                return False, "Ошибка возврата средств из резерва баланса.", None
            await cur_bal.close()

            await conn.execute(
                """
                UPDATE withdrawal_requests
                SET status = 'REJECTED',
                    rejection_reason = ?,
                    processed_by = ?,
                    processed_at = ?,
                    updated_at = ?
                WHERE id = ?;
                """,
                (clean_reason, admin_user_id, now, now, withdrawal_id),
            )

            await conn.execute(
                """
                INSERT INTO withdrawal_audit_logs (
                    withdrawal_id, actor_user_id, previous_status, new_status, details, created_at
                )
                VALUES (?, ?, ?, 'REJECTED', ?, ?);
                """,
                (withdrawal_id, admin_user_id, prev_status, f"Отклонено: {clean_reason}", now),
            )

            await conn.execute(
                """
                INSERT INTO admin_actions (guild_id, admin_user_id, action_type, target_id, details, created_at)
                VALUES (?, ?, 'REJECT_WITHDRAWAL', ?, ?, ?);
                """,
                (
                    int(req_dict["guild_id"]),
                    admin_user_id,
                    req_dict["withdrawal_code"],
                    f"Отклонено ({clean_reason}), средства возвращены на баланс",
                    now,
                ),
            )

            cur_final = await conn.execute("SELECT * FROM withdrawal_requests WHERE id = ?;", (withdrawal_id,))
            final_row = await cur_final.fetchone()
            await cur_final.close()

            return True, "Заявка отклонена, средства возвращены на доступный баланс участника.", dict(final_row) if final_row else None

    async def get_pending_withdrawals(self, guild_id: int, limit: int = 25) -> List[Dict[str, Any]]:
        return await self._fetchall_dicts(
            """
            SELECT w.*, u.username, u.display_name
            FROM withdrawal_requests w
            LEFT JOIN users u ON u.user_id = w.user_id
            WHERE w.guild_id = ? AND w.status IN ('PENDING', 'PROCESSING')
            ORDER BY w.created_at ASC
            LIMIT ?;
            """,
            (guild_id, limit),
        )

    async def get_withdrawal_by_id_or_code(self, identifier: str) -> Optional[Dict[str, Any]]:
        cleaned = identifier.strip().upper()
        if cleaned.startswith("#"):
            cleaned = cleaned[1:].strip()
        if cleaned.startswith("W-") and cleaned[2:].isdigit():
            wid = int(cleaned[2:])
            return await self._fetchone_dict("SELECT * FROM withdrawal_requests WHERE id = ?;", (wid,))
        if cleaned.isdigit():
            return await self._fetchone_dict("SELECT * FROM withdrawal_requests WHERE id = ?;", (int(cleaned),))
        return await self._fetchone_dict("SELECT * FROM withdrawal_requests WHERE withdrawal_code = ?;", (cleaned,))

    async def get_referral_system_summary(self, guild_id: int) -> Dict[str, Any]:
        ref_counts = await self._fetchall_dicts(
            """
            SELECT status, COUNT(*) AS cnt
            FROM referral_records
            WHERE guild_id = ?
            GROUP BY status;
            """,
            (guild_id,),
        )
        status_map = {r["status"]: int(r["cnt"]) for r in ref_counts}

        withdraw_stats = await self._fetchone_dict(
            """
            SELECT
                COUNT(CASE WHEN status IN ('PENDING', 'PROCESSING') THEN 1 END) AS pending_withdrawals_count,
                COALESCE(SUM(CASE WHEN status IN ('PENDING', 'PROCESSING') THEN amount_micro_usdt ELSE 0 END), 0) AS pending_withdrawals_micro,
                COUNT(CASE WHEN status = 'PAID' THEN 1 END) AS paid_withdrawals_count,
                COALESCE(SUM(CASE WHEN status = 'PAID' THEN amount_micro_usdt ELSE 0 END), 0) AS paid_withdrawals_micro
            FROM withdrawal_requests
            WHERE guild_id = ?;
            """,
            (guild_id,),
        )

        suspicious_rows = await self._fetchall_dicts(
            """
            SELECT r.*, u.username AS invited_username
            FROM referral_records r
            LEFT JOIN users u ON u.user_id = r.invited_user_id
            WHERE r.guild_id = ? AND r.status IN ('FLAGGED', 'UNRESOLVED')
            ORDER BY r.joined_at DESC
            LIMIT 10;
            """,
            (guild_id,),
        )

        return {
            "pending_referrals": status_map.get("PENDING", 0),
            "confirmed_referrals": status_map.get("CONFIRMED", 0),
            "left_early_referrals": status_map.get("LEFT_EARLY", 0),
            "flagged_referrals": status_map.get("FLAGGED", 0),
            "unresolved_referrals": status_map.get("UNRESOLVED", 0),
            "rejected_referrals": status_map.get("REJECTED", 0),
            "pending_withdrawals_count": int(withdraw_stats["pending_withdrawals_count"]) if withdraw_stats else 0,
            "pending_withdrawals_micro": int(withdraw_stats["pending_withdrawals_micro"]) if withdraw_stats else 0,
            "paid_withdrawals_count": int(withdraw_stats["paid_withdrawals_count"]) if withdraw_stats else 0,
            "paid_withdrawals_micro": int(withdraw_stats["paid_withdrawals_micro"]) if withdraw_stats else 0,
            "recent_suspicious": suspicious_rows,
        }

    async def log_admin_action(
        self,
        guild_id: int,
        admin_user_id: int,
        action_type: str,
        target_id: Optional[str] = None,
        details: Optional[str] = None,
    ) -> None:
        now = int(time.time())
        async with self.transaction() as conn:
            await conn.execute(
                """
                INSERT INTO admin_actions (guild_id, admin_user_id, action_type, target_id, details, created_at)
                VALUES (?, ?, ?, ?, ?, ?);
                """,
                (guild_id, admin_user_id, action_type, target_id, details, now),
            )

    async def check_service_cooldown(self, user_id: int, cooldown_seconds: int) -> Tuple[bool, int]:
        now = int(time.time())
        row = await self._fetchone_dict(
            """
            SELECT created_at FROM service_listings
            WHERE author_user_id = ?
            ORDER BY created_at DESC LIMIT 1;
            """,
            (user_id,),
        )
        if not row:
            return True, 0
        elapsed = now - int(row["created_at"])
        if elapsed < cooldown_seconds:
            return False, cooldown_seconds - elapsed
        return True, 0

    async def create_service_listing(
        self,
        guild_id: int,
        author_user_id: int,
        author_username: str,
        author_display_name: str,
        title: str,
        description: str,
        price: str,
        contact_info: str,
        channel_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        now = int(time.time())
        async with self.transaction() as conn:
            await self._upsert_user_in_tx(conn, author_user_id, author_username, author_display_name, now_ts=now)
            cur = await conn.execute(
                """
                INSERT INTO service_listings (
                    listing_code, guild_id, author_user_id, title, description,
                    price, contact_info, channel_id, status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?);
                """,
                (
                    f"TMP-S-{now}-{author_user_id}",
                    guild_id,
                    author_user_id,
                    title,
                    description,
                    price,
                    contact_info,
                    channel_id,
                    now,
                    now,
                ),
            )
            listing_id = int(cur.lastrowid or 0)
            await cur.close()

            listing_code = f"S-{listing_id:05d}"
            await conn.execute(
                "UPDATE service_listings SET listing_code = ? WHERE id = ?;",
                (listing_code, listing_id),
            )

            cur2 = await conn.execute("SELECT * FROM service_listings WHERE id = ?;", (listing_id,))
            row = await cur2.fetchone()
            await cur2.close()
            return dict(row)

    async def set_service_listing_message(self, listing_id: int, channel_id: int, message_id: int) -> None:
        now = int(time.time())
        async with self.transaction() as conn:
            await conn.execute(
                "UPDATE service_listings SET channel_id = ?, message_id = ?, updated_at = ? WHERE id = ?;",
                (channel_id, message_id, now, listing_id),
            )

    async def remove_service_listing(
        self,
        identifier: str,
        moderator_user_id: int,
        reason: str,
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        now = int(time.time())
        cleaned = identifier.strip().upper().lstrip("#")
        async with self.transaction() as conn:
            if cleaned.startswith("S-") and cleaned[2:].isdigit():
                cur = await conn.execute("SELECT * FROM service_listings WHERE id = ?;", (int(cleaned[2:]),))
            elif cleaned.isdigit():
                cur = await conn.execute("SELECT * FROM service_listings WHERE id = ?;", (int(cleaned),))
            else:
                cur = await conn.execute("SELECT * FROM service_listings WHERE listing_code = ?;", (cleaned,))
            row = await cur.fetchone()
            await cur.close()

            if row is None:
                return False, f"Объявление «{identifier}» не найдено.", None

            listing = dict(row)
            if listing["status"] == "REMOVED":
                return False, f"Объявление {listing['listing_code']} уже было удалено ранее.", listing

            await conn.execute(
                """
                UPDATE service_listings
                SET status = 'REMOVED', removed_by = ?, removal_reason = ?, updated_at = ?
                WHERE id = ?;
                """,
                (moderator_user_id, reason.strip() or "Нарушение правил площадки", now, int(listing["id"])),
            )
            await conn.execute(
                """
                INSERT INTO admin_actions (guild_id, admin_user_id, action_type, target_id, details, created_at)
                VALUES (?, ?, 'REMOVE_SERVICE_LISTING', ?, ?, ?);
                """,
                (
                    int(listing["guild_id"]),
                    moderator_user_id,
                    listing["listing_code"],
                    reason.strip() or "Нарушение правил площадки",
                    now,
                ),
            )
            cur2 = await conn.execute("SELECT * FROM service_listings WHERE id = ?;", (int(listing["id"]),))
            updated = await cur2.fetchone()
            await cur2.close()
            return True, f"Объявление {listing['listing_code']} помечено как удаленное.", dict(updated) if updated else None
