"""Tests for the Memeify bot feature pack (rules/limits/palerts/rug
guard/report/pnl-card/smart-money + discovery + alert enrichment).

Pure/in-memory only: mocked clients, synthetic state, NO network and
NEVER writes data/state.json (save_state is patched where needed).
"""

import copy
import os
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bot as botmod  # noqa: E402
import i18n  # noqa: E402
import pnl_card  # noqa: E402
import report as reportmod  # noqa: E402
import smart_money  # noqa: E402
from storage import ADMIN_USER_ID, default_state, load_config  # noqa: E402

MINT = "A" * 40
MINT2 = "B" * 40
WALLET = "C" * 40
ADMIN = int(ADMIN_USER_ID)


class FakeDexClient:
    """DexScreener stand-in: token_pairs_multi -> canned pairs."""

    def __init__(self, prices=None, liquidities=None, pools=None):
        self.prices = prices or {}
        self.liquidities = liquidities or {}
        self.pools = pools or {}
        self.calls = []

    def token_pairs_multi(self, mints):
        self.calls.append(list(mints))
        pairs = []
        for mint in mints:
            pairs.append({
                "chainId": "solana", "dexId": "pumpswap",
                "pairAddress": self.pools.get(mint, "POOL" + mint[:6]),
                "priceUsd": str(self.prices.get(mint, 0.001)),
                "liquidity": {"usd": self.liquidities.get(mint, 20000)},
                "baseToken": {"address": mint, "name": "Test",
                              "symbol": "ABC" if mint == MINT else "XYZ"},
                "url": "https://dexscreener.com/solana/x",
            })
        return pairs


def make_state(with_position=True):
    state = default_state()
    pf = {"balance_usd": 100.0, "positions": [], "trades": [],
          "topup": {"date": None, "amount_usd": 0.0}}
    if with_position:
        pf["positions"].append({
            "mint": MINT, "name": "Test", "symbol": "ABC",
            "entry_price": 0.001, "size_usd": 10.0, "amount": 10000.0,
            "opened_at_ms": 0, "stop_loss_price": 0.00092,
            "take_profit_price": 0.0015, "manual": True,
            "entry_liquidity_usd": 20000.0})
    state["users"]["111"] = pf
    return state


class TestRules(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.state = make_state()

    def test_rules_command_sets_and_shows(self):
        out = botmod.cmd_rules(self.cfg, self.state, 111,
                               ["/rules", "ABC", "-5", "30", "10"])
        pos = self.state["users"]["111"]["positions"][0]
        self.assertEqual(pos["sl_pct"], -5.0)
        self.assertEqual(pos["tp_pct"], 30.0)
        self.assertEqual(pos["trailing_pct"], 10.0)
        self.assertIn("تریلینگ", out)
        shown = botmod.cmd_rules(self.cfg, self.state, 111,
                                 ["/rules", "ABC"], lang="en")
        self.assertIn("Trailing 10.0%", shown)

    def test_rules_positive_sl_and_trailing_off(self):
        botmod.cmd_rules(self.cfg, self.state, 111,
                         ["/rules", MINT, "5", "-", "0"])
        pos = self.state["users"]["111"]["positions"][0]
        self.assertEqual(pos["sl_pct"], -5.0)
        self.assertIsNone(pos["trailing_pct"])

    def test_rules_errors(self):
        self.assertIn("/rules", botmod.cmd_rules(
            self.cfg, self.state, 111, ["/rules"]))
        self.assertIn("عدد", botmod.cmd_rules(
            self.cfg, self.state, 111, ["/rules", "ABC", "x"]))
        out = botmod.cmd_rules(self.cfg, self.state, 111,
                               ["/rules", "NOPE", "-5"], lang="en")
        self.assertIn("don't own", out)

    def test_preset_and_keyboard_callback_lengths(self):
        out = botmod.apply_rule_preset(self.cfg, self.state, 111, MINT,
                                       "trailing", 5, lang="en")
        self.assertIn("Trailing 5.0%", out)
        kb = botmod.rules_keyboard(MINT, "fa")
        for row in kb["inline_keyboard"]:
            for btn in row:
                self.assertLessEqual(len(btn["callback_data"].encode()), 64)
        pf = self.state["users"]["111"]
        pkb = botmod.portfolio_keyboard(pf, "fa")
        self.assertEqual(pkb["inline_keyboard"][0][0]["callback_data"],
                         f"rules:{MINT}")
        self.assertIn("SL -8.0%", botmod.portfolio_text(
            self.cfg, pf, "en"))


class TestLimitsAndAlerts(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.state = make_state()
        self.client = FakeDexClient({MINT: 0.001, MINT2: 0.002})

    def test_limit_buy_and_list(self):
        out = botmod.cmd_limit(self.cfg, self.state, 111,
                               ["/limit", "buy", MINT2, "10", "0.0015"],
                               client=self.client, lang="en")
        self.assertIn("Limit buy placed", out)
        text, order_list = botmod.limits_text(self.cfg, self.state, 111,
                                              "en")
        self.assertEqual(len(order_list), 1)
        self.assertIn("XYZ", text)

    def test_limit_sell_all_and_bad_input(self):
        out = botmod.cmd_limit(self.cfg, self.state, 111,
                               ["/limit", "sell", "ABC", "all", "0.002"],
                               client=self.client, lang="en")
        self.assertIn("all", out)
        self.assertIn("/limit buy", botmod.cmd_limit(
            self.cfg, self.state, 111, ["/limit"], lang="en"))
        self.assertIn("numbers", botmod.cmd_limit(
            self.cfg, self.state, 111,
            ["/limit", "buy", MINT, "x", "1"], client=self.client,
            lang="en"))

    def test_palert_direction_auto(self):
        out = botmod.cmd_palert(self.cfg, self.state, 111,
                                ["/palert", MINT, "0.002"],
                                client=self.client, lang="en")
        self.assertIn("above", out)
        out = botmod.cmd_palert(self.cfg, self.state, 111,
                                ["/palert", MINT, "0.0005"],
                                client=self.client, lang="en")
        self.assertIn("below", out)
        _text, alerts = botmod.palerts_text(self.cfg, self.state, 111, "en")
        self.assertEqual([a["direction"] for a in alerts],
                         ["above", "below"])

    def test_orders_cycle_fills_limit_and_price_alert(self):
        botmod.cmd_limit(self.cfg, self.state, 111,
                         ["/limit", "buy", MINT2, "10", "0.0015"],
                         client=self.client)
        botmod.cmd_palert(self.cfg, self.state, 111,
                          ["/palert", MINT, "0.0005"], client=self.client)
        cheap = FakeDexClient({MINT: 0.0004, MINT2: 0.001})
        events = botmod.process_orders_cycle(self.cfg, self.state, cheap)
        kinds = sorted(e["kind"] for e in events)
        self.assertEqual(kinds, ["limit_filled", "price_alert"])
        self.assertEqual(len(cheap.calls), 1)  # one batched call
        for event in events:
            self.assertTrue(botmod.event_text(event, "en"))

    def test_orders_cycle_skips_when_nothing_relevant(self):
        state = make_state(with_position=False)
        client = FakeDexClient()
        self.assertEqual(botmod.process_orders_cycle(
            self.cfg, state, client), [])
        self.assertEqual(client.calls, [])

    def test_rug_guard_alert_then_auto_exit(self):
        crashed = FakeDexClient({MINT: 0.0009}, {MINT: 500.0})
        events = botmod.process_orders_cycle(self.cfg, self.state, crashed)
        self.assertEqual([e["kind"] for e in events], ["rug_alert"])
        self.assertIn("هشدار راگ", botmod.event_text(events[0], "fa"))
        value, _text = botmod.toggle_setting(
            self.cfg, self.state, 111, "rug_auto_exit", "fa")
        self.assertTrue(value)
        events = botmod.process_orders_cycle(self.cfg, self.state, crashed)
        self.assertEqual([e["kind"] for e in events], ["rug_exit"])
        self.assertEqual(self.state["users"]["111"]["positions"], [])
        self.assertIn("Rug guard", botmod.event_text(events[0], "en"))


class TestReportAndScheduler(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.state = make_state()
        now_utc = datetime.now(timezone.utc)
        self.state["users"]["111"]["trades"] = [
            {"symbol": "ABC", "pnl_usd": 5.0, "pnl_pct": 50.0,
             "closed_at": now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")},
            {"symbol": "OLD", "pnl_usd": 99.0, "pnl_pct": 9.0,
             "closed_at": "2020-01-01T00:00:00Z"},
        ]

    def test_daily_report_contents(self):
        text = reportmod.build_daily_report(self.cfg, self.state, 111,
                                            lang="en")
        self.assertIn("daily report", text)
        self.assertIn("$110.00", text)          # 100 cash + 10 position
        self.assertIn("$+5.00", text)           # only today's trade
        self.assertNotIn("99", text)
        self.assertIn("ABC", text)

    def test_admin_report_has_league_and_itachi_skip(self):
        text = botmod.cmd_report(self.cfg, self.state, ADMIN, ADMIN,
                                 lang="en",
                                 fetch_prices=False)  # admin forced to fa
        self.assertIn("گزارش روزانه", text)
        self.assertIn("جدول لیگ", text)
        self.assertIn("ایتاچی", text)
        # On a host with Itachi ledgers they exist (real numbers shown); elsewhere
        # they don't (graceful "not available" line). Either is correct.
        self.assertTrue("در دسترس نیست" in text or "Itachi v1" in text)

    def test_itachi_reader_with_fixture(self):
        import json
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ledger.json")
            with open(path, "w") as f:
                json.dump({"balance_usd": 60.0,
                           "starting_balance_usd": 50.0,
                           "closed_trades": [{}, {}]}, f)
            rows = reportmod.read_itachi((("Itachi v1", (path,)),))
        self.assertEqual(rows[0]["balance"], 60.0)
        self.assertEqual(rows[0]["trades"], 2)
        self.assertAlmostEqual(rows[0]["ret"], 20.0)

    def test_scheduler_guards(self):
        friday_21 = datetime(2026, 12, 11, 21, 5,
                             tzinfo=reportmod.TEHRAN_TZ)
        self.assertEqual(friday_21.weekday(), 4)
        state = {}
        self.assertTrue(reportmod.should_send_daily(state, friday_21))
        self.assertTrue(reportmod.should_send_weekly(state, friday_21))
        state["last_daily_report_date"] = "2026-12-11"
        state["last_weekly_league_date"] = "2026-12-11"
        self.assertFalse(reportmod.should_send_daily(state, friday_21))
        self.assertFalse(reportmod.should_send_weekly(state, friday_21))
        morning = friday_21.replace(hour=9)
        self.assertFalse(reportmod.should_send_daily({}, morning))
        saturday = friday_21 + timedelta(days=1)
        self.assertFalse(reportmod.should_send_weekly({}, saturday))

    def test_maybe_send_scheduled_once(self):
        sent = []

        class FakeTG:
            def send(self, chat_id, text, reply_markup=None):
                sent.append((chat_id, text))
                return {"ok": True}

        state = make_state()
        botmod.toggle_setting(self.cfg, state, 111, "daily_report")
        friday_21 = datetime(2026, 12, 11, 21, 5,
                             tzinfo=reportmod.TEHRAN_TZ)
        with mock.patch.object(botmod, "save_state", lambda s: None), \
                mock.patch.object(botmod, "_fetch_prices",
                                  lambda *a, **k: ({}, {})):
            first = botmod.maybe_send_scheduled(
                self.cfg, state, FakeTG(), now=friday_21)
            second = botmod.maybe_send_scheduled(
                self.cfg, state, FakeTG(), now=friday_21)
        self.assertEqual(sorted(k for _c, k in first),
                         ["daily", "daily", "weekly"])
        self.assertEqual(second, [])  # restart-safe: no spam
        admin_texts = [tx for cid, tx in sent if cid == ADMIN]
        self.assertTrue(any("گزارش روزانه" in tx for tx in admin_texts))


class TestPnlCard(unittest.TestCase):
    def test_trade_card_png(self):
        png = pnl_card.render_pnl_card({
            "symbol": "ABC", "pnl_usd": 5.2, "pnl_pct": 52.0,
            "entry_price": 0.001, "exit_price": 0.00152,
            "reason": "take_profit"})
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        self.assertGreater(len(png), 2000)
        self.assertLess(len(png), 200_000)

    def test_portfolio_card_and_payload_paths(self):
        cfg, state = load_config(), make_state(with_position=False)
        png, msg = botmod.pnlcard_payload(cfg, state, 111, "en")
        self.assertIsNone(png)
        self.assertIn("no closed trades", msg)
        state["users"]["111"]["trades"] = [{
            "symbol": "ABC", "pnl_usd": -0.8, "pnl_pct": -8.0,
            "entry_price": 0.001, "exit_price": 0.00092,
            "reason": "stop_loss"}]
        png, caption = botmod.pnlcard_payload(cfg, state, 111, "en")
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertIn("Virtual/Paper", caption)
        stats_png = pnl_card.render_pnl_card(
            {"equity_usd": 118.09, "total_return_pct": 7.35,
             "trades": 4, "wins": 2, "losses": 2, "cash_usd": 100.0})
        self.assertTrue(stats_png.startswith(b"\x89PNG"))


class TestSmartMoneyAdmin(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.state = default_state()

    def test_smartadd_validation_and_admin_only(self):
        out = botmod.cmd_smartadd(self.cfg, self.state, 999,
                                  ["/smartadd", WALLET], lang="en")
        self.assertIn("admin-only", out)
        out = botmod.cmd_smartadd(self.cfg, self.state, ADMIN,
                                  ["/smartadd", "not-an-address"],
                                  lang="en")
        self.assertIn("invalid", out)
        out = botmod.cmd_smartadd(self.cfg, self.state, ADMIN,
                                  ["/smartadd", WALLET], lang="en")
        self.assertIn("added", out)
        self.assertEqual(self.state["smart_watchlist"], [WALLET])
        out = botmod.cmd_smartadd(self.cfg, self.state, ADMIN,
                                  ["/smartadd", WALLET], lang="en")
        self.assertIn("already", out)
        out = botmod.cmd_smartdel(self.cfg, self.state, ADMIN,
                                  ["/smartdel", WALLET], lang="en")
        self.assertIn("removed", out)
        self.assertEqual(botmod.merged_watchlist(self.cfg, self.state), [])

    def test_cluster_threshold(self):
        buys = [{"mint": MINT, "wallet": w, "symbol": "ABC"}
                for w in ("w1", "w2")]
        self.assertEqual(smart_money.find_clusters(buys), [])
        buys.append({"mint": MINT, "wallet": "w3", "symbol": "ABC"})
        buys.append({"mint": MINT, "wallet": "w3", "symbol": "ABC"})
        clusters = smart_money.find_clusters(buys)
        self.assertEqual(clusters[0]["count"], 3)
        self.assertIn("3", smart_money.format_cluster_alert(
            clusters[0], "en"))

    def test_empty_watchlist_zero_rpc(self):
        class ExplodingClient:
            def wallet_signatures(self, *a, **k):
                raise AssertionError("RPC must not be called")

        watcher = smart_money.SmartMoneyWatcher(
            self.cfg, ExplodingClient(), self.state, watchlist=[])
        self.assertFalse(watcher.active)
        self.assertEqual(watcher.poll_once()["buys"], [])


def gt_payload(rows):
    """rows: [(wallet, kind, volume, price, timestamp)]"""
    return {"data": [{"attributes": {
        "tx_from_address": w, "kind": k, "volume_in_usd": v,
        "price_from_in_usd": p, "block_timestamp": ts,
        "tx_hash": "sig" + str(i)}}
        for i, (w, k, v, p, ts) in enumerate(rows)]}


REPEAT, ONEOFF, DUST, WHALE = "R" * 40, "O" * 40, "D" * 40, "W" * 40


def pool_rows(early_wallet, second_wallet):
    return [
        (DUST, "buy", 5, 0.0005, "2026-12-11T00:00:00Z"),
        (WHALE, "buy", 60000, 0.0006, "2026-12-11T00:01:00Z"),
        (early_wallet, "buy", 500, 0.001, "2026-12-11T00:02:00Z"),
        (second_wallet, "buy", 300, 0.002, "2026-12-11T00:03:00Z"),
        ("E" * 40, "buy", 100, 0.003, "2026-12-11T00:04:00Z"),
        ("F" * 40, "buy", 100, 0.004, "2026-12-11T00:05:00Z"),
        ("G" * 40, "buy", 100, 0.005, "2026-12-11T00:06:00Z"),
        ("H" * 40, "sell", 100, 0.006, "2026-12-11T00:07:00Z"),
    ]


class FakeGT:
    def __init__(self, by_pool):
        self.by_pool = by_pool
        self.calls = []

    def pool_trades(self, pool):
        self.calls.append(pool)
        return self.by_pool[pool]


class TestDiscovery(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.state = default_state()
        self.state["users"]["111"] = {
            "balance_usd": 100.0, "positions": [], "topup": {},
            "trades": [
                {"mint": MINT, "symbol": "ABC", "pnl_usd": 5.0},
                {"mint": MINT2, "symbol": "XYZ", "pnl_usd": 3.0},
                {"mint": "Z" * 40, "symbol": "LOSE", "pnl_usd": -1.0},
            ]}
        self.dex = FakeDexClient(pools={MINT: "POOL_A", MINT2: "POOL_B"})
        self.gt = FakeGT({
            "POOL_A": gt_payload(pool_rows(REPEAT, ONEOFF)),
            "POOL_B": gt_payload(pool_rows(REPEAT, "S" * 40)),
        })

    def discover(self, cfg=None, state=None, gt=None, force=True):
        return smart_money.run_discovery(
            cfg or self.cfg, state or self.state, dex_client=self.dex,
            gt_client=gt or self.gt, now_ms=1_800_000_000_000,
            force=force)

    def test_early_buyers_and_scoring(self):
        summary = self.discover()
        self.assertEqual(summary["pools_checked"], 2)
        pending = {c["address"]: c
                   for c in smart_money.pending_candidates(self.state)}
        self.assertIn(REPEAT, pending)
        self.assertIn(ONEOFF, pending)
        self.assertNotIn(DUST, pending)    # dust filtered
        self.assertNotIn(WHALE, pending)   # whale filtered
        self.assertGreater(pending[REPEAT]["score"],
                           pending[ONEOFF]["score"])
        self.assertEqual(len(pending[REPEAT]["evidence"]), 2)
        # auto_approve_top_n default 0 = manual: nothing approved
        self.assertEqual(summary["auto_approved"], 0)
        self.assertEqual(self.state.get("smart_watchlist") or [], [])

    def test_dedupe_and_rejected_not_resuggested(self):
        self.discover()
        self.discover()  # same evidence again: no duplicates
        repeat = [c for c in self.state["smart_candidates"]
                  if c["address"] == REPEAT]
        self.assertEqual(len(repeat), 1)
        self.assertEqual(len(repeat[0]["evidence"]), 2)
        self.assertTrue(smart_money.reject_candidate(self.state, REPEAT))
        summary = self.discover()
        repeat = [c for c in self.state["smart_candidates"]
                  if c["address"] == REPEAT][0]
        self.assertEqual(repeat["status"], "rejected")
        self.assertNotIn(REPEAT, [c["address"] for c in
                                  smart_money.pending_candidates(
                                      self.state)])
        self.assertEqual(summary["candidates_new"], 0)

    def test_approve_reject_transitions_and_bot_ui(self):
        self.discover()
        text, pending = botmod.smartcandidates_text(
            self.cfg, self.state, ADMIN, lang="fa")
        self.assertIn("کاندیدا", text)
        kb = botmod.smartcandidates_keyboard(pending, "fa")
        callbacks = [b["callback_data"] for row in kb["inline_keyboard"]
                     for b in row]
        self.assertTrue(any(c.startswith("disc_ok:") for c in callbacks))
        for c in callbacks:
            self.assertLessEqual(len(c.encode()), 64)
        ok, _n = smart_money.approve_candidate(self.cfg, self.state, REPEAT)
        self.assertTrue(ok)
        self.assertIn(REPEAT, self.state["smart_watchlist"])
        # non-admin cannot list candidates
        text, pending = botmod.smartcandidates_text(
            self.cfg, self.state, 999, lang="en")
        self.assertIn("admin-only", text)
        self.assertEqual(pending, [])

    def test_auto_approve_top_n(self):
        cfg = copy.deepcopy(self.cfg)
        cfg.setdefault("smart_money", {})["auto_approve_top_n"] = 1
        cfg["smart_money"]["auto_approve_min_score"] = 50
        summary = self.discover(cfg=cfg)
        self.assertEqual(summary["auto_approved"], 1)
        self.assertIn(REPEAT, self.state["smart_watchlist"])

    def test_rate_limit_backoff_and_interval(self):
        class LimitedGT:
            def pool_trades(self, pool):
                raise smart_money.DiscoveryRateLimited("429")

        summary = self.discover(gt=LimitedGT())
        self.assertTrue(any("429" in e for e in summary["errors"]))
        self.assertIn("backoff_until_ms", self.state["smart_discovery"])
        again = self.discover()  # force still respects backoff
        self.assertEqual(again["skipped_reason"], "rate-limit backoff")

    def test_parse_tolerant(self):
        self.assertEqual(smart_money.parse_gt_trades(None), [])
        self.assertEqual(smart_money.parse_gt_trades({"data": "x"}), [])
        rows = smart_money.parse_gt_trades({"trades": [
            {"wallet": WALLET, "type": "buy", "volume_usd": 42}]})
        self.assertEqual(rows[0]["wallet"], WALLET)


class TestAlertEnrichment(unittest.TestCase):
    POS = {"size_usd": 10.0, "entry_price": 0.001,
           "stop_loss_price": 0.00092, "take_profit_price": 0.0015}
    CAND = {"name": "Test", "symbol": "ABC", "price_usd": 0.001,
            "liquidity_usd": 10000, "volume_5m_usd": 2000, "buys_5m": 20,
            "market_cap_usd": 50000, "radar_score": 84,
            "radar_band": "safe"}

    def test_without_enrichment_unchanged(self):
        text = botmod.alert_text(self.POS, dict(self.CAND), "en")
        self.assertNotIn("Links:", text)
        self.assertNotIn("boost", text)

    def test_with_profile_and_boost(self):
        cand = dict(self.CAND, has_profile=True, boosted=True,
                    boost_total=500, icon_url="https://x/icon.png",
                    links=[{"type": "twitter", "url": "https://x.com/a"},
                           {"type": "website", "url": "https://a.io"},
                           {"type": "telegram", "url": "https://t.me/a"},
                           {"type": "extra", "url": "https://e.io"}])
        text = botmod.alert_text(self.POS, cand, "fa")
        self.assertIn("بوست پولی", text)
        self.assertIn("twitter: https://x.com/a", text)
        self.assertNotIn("https://e.io", text)  # max 3 links

    def test_send_alert_photo_fail_soft(self):
        cand = dict(self.CAND, icon_url="https://x/icon.png")
        calls = []

        class FakeTG:
            def send_photo_url(self, chat_id, url, caption):
                calls.append(("photo", url))
                return {"ok": False, "description": "bad photo"}

            def send(self, chat_id, text, reply_markup=None):
                calls.append(("text", text))
                return {"ok": True}

        botmod.send_alert(FakeTG(), 1, self.POS, cand, "en")
        self.assertEqual([c[0] for c in calls], ["photo", "text"])


class TestI18nParity(unittest.TestCase):
    def test_placeholder_parity(self):
        def placeholders(template):
            return {m.split(":")[0].split("!")[0]
                    for m in re.findall(r"\{([^{}]+)\}", template)}

        fa = i18n.TEXT["fa"]
        for lang in ("en", "ru", "zh"):
            self.assertEqual(set(i18n.TEXT[lang]), set(fa), lang)
            for key, template in fa.items():
                self.assertEqual(
                    placeholders(template),
                    placeholders(i18n.TEXT[lang][key]),
                    f"{lang}:{key}")

    def test_reason_labels_new(self):
        self.assertEqual(i18n.reason_label("trailing_stop", "en"),
                         "trailing stop")
        self.assertIn("نگهبان راگ", i18n.reason_label("rug_guard", "fa"))


if __name__ == "__main__":
    unittest.main()
