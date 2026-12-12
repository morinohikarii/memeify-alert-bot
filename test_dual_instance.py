"""Dual-instance tests: two bot handles, one panel, isolated state.

Covers: initData validated against BOTH instance tokens, trade/state
routing to the matched instance only, and the notify_admin flag
(secondary instance must not duplicate admin alerts/reports).
No network; all state lives in temp dirs.
"""

import hashlib
import hmac
import json
import os
import sys
import tempfile
import unittest
import urllib.parse
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "panel"))

import bot  # noqa: E402
import panel  # noqa: E402
from paper import get_user_portfolio, topup_portfolio  # noqa: E402
from storage import ADMIN_USER_ID, load_state, save_state  # noqa: E402

PRIMARY_TOKEN = "111111:primary-test-token"
SECONDARY_TOKEN = "222222:secondary-test-token"
UID = 424242


def sign_init_data(token, uid=UID):
    data = {
        "auth_date": "1797000000",
        "query_id": "AAEtest",
        "user": json.dumps({"id": uid, "first_name": "Test"}),
    }
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode(),
                      hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, check.encode(),
                            hashlib.sha256).hexdigest()
    return urllib.parse.urlencode(data)


def make_instance(root, name, token, balance):
    directory = os.path.join(root, name)
    os.makedirs(os.path.join(directory, "data"))
    with open(os.path.join(directory, "token.txt"), "w") as f:
        f.write(token + "\n")
    with open(os.path.join(directory, "config.json"), "w") as f:
        json.dump({"panel_url": "https://example.invalid/app",
                   "paper": {"starting_balance_usd": 110.0}}, f)
    state = {"users": {str(UID): {"balance_usd": balance,
                                  "positions": [], "trades": [],
                                  "topup": {"date": None,
                                            "amount_usd": 0.0}}}}
    save_state(state, os.path.join(directory, "data", "state.json"))
    return directory


class DualInstancePanelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.primary_dir = make_instance(self.tmp.name, "primary",
                                         PRIMARY_TOKEN, 110.0)
        self.secondary_dir = make_instance(self.tmp.name, "secondary",
                                           SECONDARY_TOKEN, 55.0)
        self.cfg = {"extra_instances": [
            {"name": "secondary", "dir": self.secondary_dir}]}
        self._old_bot_dir = panel.BOT_DIR
        panel.BOT_DIR = self.primary_dir

    def tearDown(self):
        panel.BOT_DIR = self._old_bot_dir
        self.tmp.cleanup()

    def test_instances_listed(self):
        insts = panel.instances(self.cfg)
        self.assertEqual([i["name"] for i in insts],
                         ["primary", "secondary"])
        self.assertTrue(insts[1]["state_path"].endswith(
            os.path.join("secondary", "data", "state.json")))

    def test_primary_init_data_matches_primary(self):
        uid, inst = panel.auth_instance(sign_init_data(PRIMARY_TOKEN),
                                        self.cfg)
        self.assertEqual(uid, UID)
        self.assertEqual(inst["name"], "primary")

    def test_secondary_init_data_matches_secondary(self):
        uid, inst = panel.auth_instance(sign_init_data(SECONDARY_TOKEN),
                                        self.cfg)
        self.assertEqual(uid, UID)
        self.assertEqual(inst["name"], "secondary")

    def test_unknown_token_rejected(self):
        uid, inst = panel.auth_instance(sign_init_data("999:evil"),
                                        self.cfg)
        self.assertIsNone(uid)
        self.assertIsNone(inst)

    def test_trade_routes_to_matched_instance_only(self):
        # Simulate the authed endpoint flow for a secondary user:
        # auth -> fresh_for(instance) -> mutate -> save to its path.
        uid, inst = panel.auth_instance(sign_init_data(SECONDARY_TOKEN),
                                        self.cfg)
        cfg, state = panel.fresh_for(inst)
        pf = get_user_portfolio(state, uid, cfg)
        self.assertEqual(pf["balance_usd"], 55.0)
        credited, err, _info = topup_portfolio(pf, 10.0)
        self.assertIsNone(err)
        self.assertEqual(credited, 10.0)
        save_state(state, inst["state_path"])

        secondary = load_state(os.path.join(
            self.secondary_dir, "data", "state.json"))
        primary = load_state(os.path.join(
            self.primary_dir, "data", "state.json"))
        self.assertEqual(
            secondary["users"][str(UID)]["balance_usd"], 65.0)
        self.assertEqual(
            primary["users"][str(UID)]["balance_usd"], 110.0)


class NotifyAdminTest(unittest.TestCase):
    def test_default_true(self):
        self.assertTrue(bot.notify_admin({}))
        self.assertTrue(bot.notify_admin({"notify_admin": True}))
        self.assertFalse(bot.notify_admin({"notify_admin": False}))

    def test_broadcast_chats_excludes_admin_on_secondary(self):
        state = {"chats": [int(ADMIN_USER_ID), 111, 222]}
        self.assertEqual(bot.broadcast_chats({}, state),
                         [int(ADMIN_USER_ID), 111, 222])
        self.assertEqual(
            bot.broadcast_chats({"notify_admin": False}, state),
            [111, 222])

    def test_scheduled_admin_sends_skipped_on_secondary(self):
        class FakeTG:
            def __init__(self):
                self.sent = []

            def send(self, chat_id, text, markup=None):
                self.sent.append((chat_id, text))

        # 21:30 Tehran on a Friday -> daily + weekly both due.
        now = datetime(2026, 12, 11, 18, 0, tzinfo=timezone.utc)
        for cfg, expect_admin in (({}, True),
                                  ({"notify_admin": False}, False)):
            state = {"users": {}, "chats": []}
            tg = FakeTG()
            # maybe_send_scheduled saves state via storage.save_state
            # (default path) — patch it out so tests never touch the
            # real data/state.json.
            old_save = bot.save_state
            bot.save_state = lambda s, *a, **k: None
            try:
                sent = bot.maybe_send_scheduled(cfg, state, tg, now=now)
            finally:
                bot.save_state = old_save
            admin_sends = [s for s in sent
                           if s[0] == int(ADMIN_USER_ID)]
            self.assertEqual(bool(admin_sends), expect_admin,
                             f"cfg={cfg} sent={sent}")


if __name__ == "__main__":
    unittest.main()


class PnlCardAutoSendTest(unittest.TestCase):
    TRADE = {"mint": "Mint111", "symbol": "ABC", "pnl_usd": 5.0,
             "pnl_pct": 50.0, "reason": "take_profit",
             "entry_price": 0.001, "exit_price": 0.0015,
             "size_usd": 10.0}

    class FakeTG:
        def __init__(self, fail=False):
            self.photos = []
            self.fail = fail

        def send_photo(self, chat_id, png, caption=None, markup=None):
            if self.fail:
                raise RuntimeError("telegram down")
            self.photos.append((chat_id, png, caption))

    def test_full_close_detection(self):
        self.assertTrue(bot.is_full_close({"positions": []}, self.TRADE))
        self.assertFalse(bot.is_full_close(
            {"positions": [{"mint": "Mint111"}]}, self.TRADE))
        partial = dict(self.TRADE, reason="manual_partial")
        self.assertFalse(bot.is_full_close({"positions": []}, partial))

    def test_card_sent_to_user(self):
        tg = self.FakeTG()
        state = {"users": {}, "user_lang": {str(UID): "en"}}
        self.assertTrue(bot.send_pnl_card(tg, {}, state, UID, self.TRADE))
        self.assertEqual(len(tg.photos), 1)
        self.assertEqual(tg.photos[0][0], UID)
        self.assertTrue(tg.photos[0][1].startswith(b"\x89PNG"))

    def test_card_skipped_for_admin_on_secondary(self):
        tg = self.FakeTG()
        state = {"users": {}, "user_lang": {}}
        self.assertFalse(bot.send_pnl_card(
            tg, {"notify_admin": False}, state, int(ADMIN_USER_ID),
            self.TRADE))
        self.assertEqual(tg.photos, [])
        # ...but sent on the primary (flag on / absent)
        self.assertTrue(bot.send_pnl_card(
            tg, {}, state, int(ADMIN_USER_ID), self.TRADE))

    def test_card_failure_never_raises(self):
        tg = self.FakeTG(fail=True)
        self.assertFalse(bot.send_pnl_card(
            tg, {}, {"users": {}}, UID, self.TRADE))

    def test_panel_card_partial_and_admin_rules(self):
        import panel as panel_mod
        inst = {"name": "secondary", "dir": "/nonexistent",
                "token_path": "/nonexistent/token.txt",
                "config_path": "/nonexistent/config.json",
                "state_path": "/nonexistent/data/state.json"}
        state = {"users": {str(UID): {"balance_usd": 100.0,
                                      "positions": [{"mint": "Mint111"}],
                                      "trades": []}}}
        # position still open -> partial -> no card
        self.assertFalse(panel_mod.send_pnl_card_photo(
            inst, {}, state, UID, self.TRADE))
        # admin + notify_admin=false -> no card
        state2 = {"users": {ADMIN_USER_ID: {"balance_usd": 100.0,
                                           "positions": [],
                                           "trades": []}}}
        self.assertFalse(panel_mod.send_pnl_card_photo(
            inst, {"notify_admin": False}, state2,
            int(ADMIN_USER_ID), self.TRADE))
