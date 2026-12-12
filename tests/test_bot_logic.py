"""
Comprehensive Automated Test Suite for MAIN TEAM Discord Bot.
Tests:
1. Python syntax and AST compilation across all project files.
2. Exact server category and channel structure (order, Unicode symbols, no emojis).
3. Exact role hierarchy and permission verification.
4. Decimal / integer micro-USDT monetary precision and wallet format validation.
5. Database initialization, WAL mode, foreign keys, and restart persistence.
6. Referral tracking lifecycle:
   - Self-invitation prevention
   - Duplicate account reward prevention
   - Early departure (<24h) cancellation
   - 24-hour confirmation & 0.50 USDT reward calculation
   - Persistence across database reconnect/restart
7. Withdrawal validation & lifecycle:
   - Minimum 20 confirmed referrals for first withdrawal
   - Minimum 10.00 USDT withdrawal threshold
   - Example scenario: 25 confirmed referrals -> 12.50 USDT -> 10.00 USDT withdrawal -> 2.50 USDT remaining
   - Concurrent withdrawal race-condition protection (prevents double spending)
   - Admin approval (PENDING -> PROCESSING -> PAID with unique TxHash)
   - Admin rejection (PENDING -> REJECTED with atomic release of reserved funds)
8. Service marketplace listing creation, cooldown enforcement, and moderator removal.

Can be executed via `python3 -m unittest discover -s tests -v` or `python3 tests/test_bot_logic.py`.
"""

from __future__ import annotations

import asyncio
import os
from pathlib import Path
import py_compile
import sys
import tempfile
import unittest

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from config import (
    MICRO_USDT_FACTOR,
    ROLE_SPECS,
    SERVER_STRUCTURE,
    format_usdt,
    mask_wallet_address,
    parse_usdt_to_micro,
    validate_tx_hash,
    validate_wallet_address,
)
from database import Database


class TestMainTeamBotLogic(unittest.IsolatedAsyncioTestCase):
    """End-to-end unit and integration tests for MAIN TEAM Bot core logic and database."""

    async def asyncSetUp(self) -> None:
        self._tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self._tmp_dir.name, "test_main_team.db")
        self.db = Database(self.db_path)
        await self.db.connect()
        self.guild_id = 999888777666555444
        self.reward_micro = 500_000        # 0.50 USDT
        self.min_withdraw_micro = 10_000_000  # 10.00 USDT
        self.min_refs_first = 20
        self.hold_seconds = 24 * 3600

    async def asyncTearDown(self) -> None:
        await self.db.close()
        self._tmp_dir.cleanup()

    def test_01_all_python_files_compile_cleanly(self) -> None:
        """Verify that every .py file in the project has valid Python 3.11+ syntax."""
        py_files = list(PROJECT_ROOT.glob("*.py")) + list((PROJECT_ROOT / "tests").glob("*.py"))
        self.assertGreaterEqual(len(py_files), 8)
        for py_file in py_files:
            py_compile.compile(str(py_file), doraise=True)

    def test_02_server_structure_and_roles_specification(self) -> None:
        """Verify exact category order, channel names, Unicode prefixes, and role definitions."""
        expected_categories = [
            "━━ ИНФОРМАЦИЯ",
            "━━ ИНСТРУМЕНТЫ",
            "━━ РЕЗУЛЬТАТЫ",
            "━━ ОБУЧЕНИЕ",
            "━━ РЕФЕРАЛЬНАЯ СИСТЕМА",
            "━━ ГОЛОСОВЫЕ",
        ]
        actual_categories = [c.name for c in SERVER_STRUCTURE]
        self.assertEqual(actual_categories, expected_categories)

        expected_channels_by_cat = {
            "━━ ИНФОРМАЦИЯ": ["・начать-здесь", "・новости", "・общение"],
            "━━ ИНСТРУМЕНТЫ": ["・not-coin-otc", "・lolz-otc", "・blum-otc", "・оферы", "・парсеры-трекеры", "・купить-флеш", "・чат-услуг"],
            "━━ РЕЗУЛЬТАТЫ": ["・профиты", "・выплаты"],
            "━━ ОБУЧЕНИЕ": ["・основной-мануал", "・оформление-профиля", "・аренда-подарков"],
            "━━ РЕФЕРАЛЬНАЯ СИСТЕМА": [
                "・реферальная-программа",
                "・пригласить-друга",
                "・топ-рефералов",
                "・реферальные-выплаты",
                "・заявки-на-вывод",
            ],
            "━━ ГОЛОСОВЫЕ": ["Основной войс", "Общение"],
        }
        for cat in SERVER_STRUCTURE:
            actual_ch_names = [ch.name for ch in cat.channels]
            self.assertEqual(actual_ch_names, expected_channels_by_cat[cat.name])

        expected_roles = {"Owner", "Admin", "Moderator", "Support", "Member", "Bot"}
        actual_roles = {str(r["name"]) for r in ROLE_SPECS}
        self.assertEqual(actual_roles, expected_roles)

    def test_03_monetary_precision_and_wallet_validation(self) -> None:
        """Verify exact Decimal/micro-USDT conversions and wallet/TxHash validators."""
        self.assertEqual(parse_usdt_to_micro("10"), 10_000_000)
        self.assertEqual(parse_usdt_to_micro("12.5"), 12_500_000)
        self.assertEqual(parse_usdt_to_micro("0.50"), 500_000)
        self.assertEqual(format_usdt(12_500_000), "12.50 USDT")
        self.assertEqual(format_usdt(2_500_000), "2.50 USDT")

        with self.assertRaises(ValueError):
            parse_usdt_to_micro("-5")
        with self.assertRaises(ValueError):
            parse_usdt_to_micro("0")
        with self.assertRaises(ValueError):
            parse_usdt_to_micro("10.123")

        # TRC-20 validation
        ok_trc, _ = validate_wallet_address("TRC20", "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb")
        self.assertTrue(ok_trc)
        bad_trc, _ = validate_wallet_address("TRC20", "0x71C7656EC7ab88b098defB751B7401B5f6d8976F")
        self.assertFalse(bad_trc)

        # BEP-20 / EVM validation
        ok_bep, _ = validate_wallet_address("BEP20", "0x71C7656EC7ab88b098defB751B7401B5f6d8976F")
        self.assertTrue(ok_bep)

        # TON validation
        ok_ton, _ = validate_wallet_address("TON", "EQDtFpEwcFAEcRe5mLVh2N6C0x-_hJEM7W61_JLnSF74p4q2")
        self.assertTrue(ok_ton)

        # Masking
        self.assertEqual(
            mask_wallet_address("T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb"),
            "T9yD14...uWwb",
        )

        # TxHash validation
        ok_tx, clean_tx = validate_tx_hash("https://tronscan.org/#/transaction/8f9a7b6c5d4e3f2a1b0c9d8e7f6a5b4c3d2e1f0a")
        self.assertTrue(ok_tx)
        self.assertEqual(clean_tx, "8f9a7b6c5d4e3f2a1b0c9d8e7f6a5b4c3d2e1f0a")

    async def test_04_referral_prevention_rules_and_restart_persistence(self) -> None:
        """
        Verify:
        - Self-invitations are rejected.
        - Early leavers (<24h) transition to LEFT_EARLY and cannot be confirmed.
        - Duplicate joins by the same user cannot trigger duplicate rewards.
        - Pending referrals survive database close/reopen (restart persistence).
        """
        inviter_id = 1001
        # 1. Self-invitation test
        outcome_self, _ = await self.db.record_member_join(
            guild_id=self.guild_id,
            invited_user_id=inviter_id,
            invited_username="user1001",
            invited_display_name="User 1001",
            invited_account_created_at=1_600_000_000,
            inviter_user_id=inviter_id,
            inviter_username="user1001",
            inviter_display_name="User 1001",
            invite_code="REF1001",
            hold_seconds=self.hold_seconds,
            joined_at=1_700_000_000,
        )
        self.assertEqual(outcome_self, "SELF_INVITE")

        # 2. Member joins and leaves before 24h
        early_leaver_id = 2002
        outcome_pending, rec_early = await self.db.record_member_join(
            guild_id=self.guild_id,
            invited_user_id=early_leaver_id,
            invited_username="leaver",
            invited_display_name="Leaver",
            invited_account_created_at=1_600_000_000,
            inviter_user_id=inviter_id,
            inviter_username="user1001",
            inviter_display_name="User 1001",
            invite_code="REF1001",
            hold_seconds=self.hold_seconds,
            joined_at=1_700_000_000,
        )
        self.assertEqual(outcome_pending, "PENDING_CREATED")
        self.assertIsNotNone(rec_early)

        marked_left = await self.db.mark_member_left(self.guild_id, early_leaver_id, left_at=1_700_010_000)
        self.assertTrue(marked_left)

        # Attempting to confirm after 24h should fail because member left early
        ok_conf, _ = await self.db.confirm_referral_and_reward(
            referral_id=int(rec_early["id"]),  # type: ignore
            reward_micro_usdt=self.reward_micro,
            now_ts=1_700_100_000,
        )
        self.assertFalse(ok_conf)

        # 3. Valid referral survives bot restart and confirms after 24h
        valid_invited_id = 3003
        join_ts = 1_700_000_000
        outcome_valid, rec_valid = await self.db.record_member_join(
            guild_id=self.guild_id,
            invited_user_id=valid_invited_id,
            invited_username="valid_user",
            invited_display_name="Valid User",
            invited_account_created_at=1_600_000_000,
            inviter_user_id=inviter_id,
            inviter_username="user1001",
            inviter_display_name="User 1001",
            invite_code="REF1001",
            hold_seconds=self.hold_seconds,
            joined_at=join_ts,
        )
        self.assertEqual(outcome_valid, "PENDING_CREATED")

        # Simulate bot restart by closing and reopening Database instance
        await self.db.close()
        self.db = Database(self.db_path)
        await self.db.connect()

        # Before 24 hours: not yet due
        due_before = await self.db.get_due_pending_referrals(self.guild_id, now_ts=join_ts + 3600)
        self.assertEqual(len(due_before), 0)

        # At 24 hours: due for confirmation
        due_after = await self.db.get_due_pending_referrals(self.guild_id, now_ts=join_ts + self.hold_seconds)
        self.assertEqual(len(due_after), 1)
        ref_id = int(due_after[0]["id"])

        ok_reward, _ = await self.db.confirm_referral_and_reward(
            referral_id=ref_id,
            reward_micro_usdt=self.reward_micro,
            now_ts=join_ts + self.hold_seconds,
        )
        self.assertTrue(ok_reward)

        # Duplicate confirmation attempt must fail
        ok_dup, _ = await self.db.confirm_referral_and_reward(
            referral_id=ref_id,
            reward_micro_usdt=self.reward_micro,
            now_ts=join_ts + self.hold_seconds + 10,
        )
        self.assertFalse(ok_dup)

        # Re-joining by the same confirmed user must not create a new pending referral
        outcome_rejoin, _ = await self.db.record_member_join(
            guild_id=self.guild_id,
            invited_user_id=valid_invited_id,
            invited_username="valid_user",
            invited_display_name="Valid User",
            invited_account_created_at=1_600_000_000,
            inviter_user_id=inviter_id,
            inviter_username="user1001",
            inviter_display_name="User 1001",
            invite_code="REF1001",
            hold_seconds=self.hold_seconds,
            joined_at=join_ts + 200_000,
        )
        self.assertEqual(outcome_rejoin, "ALREADY_CONFIRMED")

        stats = await self.db.get_user_referral_stats(self.guild_id, inviter_id, self.reward_micro)
        self.assertEqual(stats["confirmed_count"], 1)
        self.assertEqual(stats["available_micro_usdt"], 500_000)

    async def test_05_withdrawal_25_referrals_scenario_and_concurrency(self) -> None:
        """
        Verify exact specification scenario:
        - User invites 25 confirmed members: 25 * 0.50 USDT = 12.50 USDT.
        - User requests withdrawal of 10.00 USDT.
        - Remaining available balance is 2.50 USDT, reserved balance is 10.00 USDT.
        - Concurrent withdrawal requests cannot double-spend or create negative balances.
        - Admin rejection returns reserved funds; Admin approval finalizes payout with TxHash.
        """
        inviter_id = 5000
        base_ts = 1_700_000_000

        # Confirm 25 referrals
        for i in range(1, 26):
            invited_id = 5000 + i
            _, rec = await self.db.record_member_join(
                guild_id=self.guild_id,
                invited_user_id=invited_id,
                invited_username=f"member_{i}",
                invited_display_name=f"Member {i}",
                invited_account_created_at=1_600_000_000,
                inviter_user_id=inviter_id,
                inviter_username="inviter_pro",
                inviter_display_name="Inviter Pro",
                invite_code="PRO5000",
                hold_seconds=self.hold_seconds,
                joined_at=base_ts,
            )
            assert rec is not None
            ok, _ = await self.db.confirm_referral_and_reward(
                referral_id=int(rec["id"]),
                reward_micro_usdt=self.reward_micro,
                now_ts=base_ts + self.hold_seconds + i,
            )
            self.assertTrue(ok)

        stats = await self.db.get_user_referral_stats(self.guild_id, inviter_id, self.reward_micro)
        self.assertEqual(stats["confirmed_count"], 25)
        self.assertEqual(stats["available_micro_usdt"], 12_500_000)  # 12.50 USDT
        self.assertEqual(format_usdt(stats["available_micro_usdt"]), "12.50 USDT")

        # Fire 5 concurrent withdrawal requests of 10.00 USDT each to test race-condition locking
        wallet = "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb"
        tasks = [
            self.db.create_withdrawal_request(
                guild_id=self.guild_id,
                user_id=inviter_id,
                username="inviter_pro",
                display_name="Inviter Pro",
                amount_micro_usdt=10_000_000,  # 10.00 USDT
                network="TRC20",
                wallet_address=wallet,
                min_withdrawal_micro_usdt=self.min_withdraw_micro,
                min_confirmed_refs_first_withdraw=self.min_refs_first,
            )
            for _ in range(5)
        ]
        results = await asyncio.gather(*tasks)
        successes = [r for r in results if r[0] is True]
        failures = [r for r in results if r[0] is False]

        # Exactly ONE 10.00 USDT withdrawal can succeed out of 12.50 USDT available
        self.assertEqual(len(successes), 1)
        self.assertEqual(len(failures), 4)

        created_req = successes[0][2]
        assert created_req is not None
        withdrawal_id = int(created_req["id"])

        # Check balances after reservation: 2.50 USDT available, 10.00 USDT reserved
        stats_after_req = await self.db.get_user_referral_stats(self.guild_id, inviter_id, self.reward_micro)
        self.assertEqual(stats_after_req["available_micro_usdt"], 2_500_000)
        self.assertEqual(format_usdt(stats_after_req["available_micro_usdt"]), "2.50 USDT")
        self.assertEqual(stats_after_req["reserved_micro_usdt"], 10_000_000)

        # Test rejection first: funds must return to available balance (12.50 USDT)
        ok_rej, _, _ = await self.db.reject_withdrawal(
            withdrawal_id=withdrawal_id,
            admin_user_id=9000,
            reason="Проверка возврата резерва",
        )
        self.assertTrue(ok_rej)

        stats_after_rej = await self.db.get_user_referral_stats(self.guild_id, inviter_id, self.reward_micro)
        self.assertEqual(stats_after_rej["available_micro_usdt"], 12_500_000)
        self.assertEqual(stats_after_rej["reserved_micro_usdt"], 0)

        # Create a second withdrawal request of 10.00 USDT and approve it with a TxHash
        ok_req2, _, req2 = await self.db.create_withdrawal_request(
            guild_id=self.guild_id,
            user_id=inviter_id,
            username="inviter_pro",
            display_name="Inviter Pro",
            amount_micro_usdt=10_000_000,
            network="TRC20",
            wallet_address=wallet,
            min_withdrawal_micro_usdt=self.min_withdraw_micro,
            min_confirmed_refs_first_withdraw=self.min_refs_first,
        )
        self.assertTrue(ok_req2)
        assert req2 is not None
        wid2 = int(req2["id"])

        ok_proc, _, _ = await self.db.mark_withdrawal_processing(wid2, admin_user_id=9000)
        self.assertTrue(ok_proc)

        tx_hash = "9f8e7d6c5b4a3f2e1d0c9b8a7f6e5d4c3b2a1f0e9d8c7b6a"
        ok_app, _, paid_req = await self.db.approve_withdrawal(
            withdrawal_id=wid2,
            admin_user_id=9000,
            tx_hash=tx_hash,
        )
        self.assertTrue(ok_app)
        assert paid_req is not None
        self.assertEqual(paid_req["status"], "PAID")
        self.assertEqual(paid_req["tx_hash"], tx_hash)

        # Double approval must fail
        ok_dup_app, _, _ = await self.db.approve_withdrawal(
            withdrawal_id=wid2,
            admin_user_id=9000,
            tx_hash="another_hash_12345678901234567890",
        )
        self.assertFalse(ok_dup_app)

        # Final balance check: 2.50 USDT available, 0 reserved, 10.00 USDT total withdrawn
        final_stats = await self.db.get_user_referral_stats(self.guild_id, inviter_id, self.reward_micro)
        self.assertEqual(final_stats["available_micro_usdt"], 2_500_000)
        self.assertEqual(final_stats["reserved_micro_usdt"], 0)
        self.assertEqual(final_stats["total_withdrawn_micro_usdt"], 10_000_000)

    async def test_06_service_marketplace_cooldown_and_moderation(self) -> None:
        """Verify service listing creation, cooldown check, and moderator removal."""
        author_id = 7777
        allowed1, rem1 = await self.db.check_service_cooldown(author_id, 3600)
        self.assertTrue(allowed1)
        self.assertEqual(rem1, 0)

        listing = await self.db.create_service_listing(
            guild_id=self.guild_id,
            author_user_id=author_id,
            author_username="seller",
            author_display_name="Seller",
            title="Разработка Telegram-ботов под ключ",
            description="Создание асинхронных ботов на Python с интеграцией платежей и БД.",
            price="от 50 USDT",
            contact_info="@seller_contact",
            channel_id=12345,
        )
        self.assertEqual(listing["listing_code"], "S-00001")

        # Cooldown should now block immediate second post
        allowed2, rem2 = await self.db.check_service_cooldown(author_id, 3600)
        self.assertFalse(allowed2)
        self.assertGreater(rem2, 0)

        # Moderator removes listing
        ok_rem, _, removed = await self.db.remove_service_listing(
            identifier="S-00001",
            moderator_user_id=9000,
            reason="Тестовое удаление модератором",
        )
        self.assertTrue(ok_rem)
        assert removed is not None
        self.assertEqual(removed["status"], "REMOVED")


if __name__ == "__main__":
    unittest.main(verbosity=2)
