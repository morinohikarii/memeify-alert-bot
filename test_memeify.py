"""Memeify tests — run with: python3 test_memeify.py

Uses the real API responses saved in fixtures/ (captured live on
2026-12-10) plus a fake HTTP client, so no network is needed.
"""

import copy
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bot as botmod
import paper as papermod
import scanner
import storage

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def load_fixture(name):
    with open(os.path.join(FIX, name), "r", encoding="utf-8") as f:
        return json.load(f)


def fresh_config():
    cfg = storage.load_config()
    cfg["filters"]["min_smart_wallets"] = 0  # smart-money off in tests
    return cfg


def fresh_state():
    return {"seen_mints": {}, "positions": [], "trades": [],
            "balance_usd": 110.0, "alerts_on": True, "total_alerts": 0}


class FakeClient:
    """Stand-in for scanner.LiveClient; returns canned data, no network."""

    def __init__(self, profiles, pairs_by_mint, rug_by_mint, txs=None):
        self.profiles = profiles
        self.pairs_by_mint = pairs_by_mint
        self.rug_by_mint = rug_by_mint
        self.txs = txs or {}

    def latest_profiles(self):
        return self.profiles

    def token_pairs(self, mint):
        return self.pairs_by_mint.get(mint, [])

    def token_pairs_multi(self, mints):
        out = []
        for m in mints:
            out.extend(self.pairs_by_mint.get(m, []))
        return out

    def rugcheck(self, mint):
        return self.rug_by_mint[mint]

    def wallet_signatures(self, wallet, limit=10):
        return [{"signature": s} for s in self.txs.get(wallet, [])]

    def transaction(self, signature):
        return self.txs.get(signature)


class TestFilters(unittest.TestCase):
    def setUp(self):
        self.cfg = fresh_config()
        self.pair = load_fixture("dexscreener_token.json")["pairs"][0]
        self.rug = load_fixture("rugcheck_pump_token.json")

    def test_real_pump_token_passes_all_filters(self):
        passed, verdicts = scanner.run_filters(self.cfg, self.pair, self.rug)
        self.assertTrue(passed, [v for v in verdicts if not v["passed"]])
        names = {v["name"] for v in verdicts if v["passed"] and v["enabled"]}
        for expected in ("mint_revoked", "freeze_revoked", "lp_safe",
                         "concentration", "volume_5m", "size_guard"):
            self.assertIn(expected, names)

    def test_live_mint_authority_fails(self):
        rug = copy.deepcopy(self.rug)
        rug["mintAuthority"] = "SomeLiveAuthority1111111111111111111111111"
        passed, verdicts = scanner.run_filters(self.cfg, self.pair, rug)
        self.assertFalse(passed)
        v = next(x for x in verdicts if x["name"] == "mint_revoked")
        self.assertFalse(v["passed"])

    def test_top_holder_over_limit_fails(self):
        rug = copy.deepcopy(self.rug)
        rug["topHolders"][0]["pct"] = 45.0
        passed, verdicts = scanner.run_filters(self.cfg, self.pair, rug)
        self.assertFalse(passed)
        v = next(x for x in verdicts if x["name"] == "concentration")
        self.assertFalse(v["passed"])

    def test_low_5m_volume_fails(self):
        pair = copy.deepcopy(self.pair)
        pair["volume"]["m5"] = 10.0
        pair["txns"]["m5"]["buys"] = 1
        passed, verdicts = scanner.run_filters(self.cfg, pair, self.rug)
        self.assertFalse(passed)
        v = next(x for x in verdicts if x["name"] == "volume_5m")
        self.assertFalse(v["passed"])

    def test_missing_data_fails_closed(self):
        passed, verdicts = scanner.run_filters(self.cfg, None, None)
        self.assertFalse(passed)
        self.assertTrue(all(not v["passed"] for v in verdicts if v["enabled"]))

    def test_smart_money_disabled_by_default(self):
        _, verdicts = scanner.run_filters(self.cfg, self.pair, self.rug)
        v = next(x for x in verdicts if x["name"] == "smart_money")
        self.assertFalse(v["enabled"])
        self.assertTrue(v["passed"])  # disabled filters never block

    def test_smart_money_filter_counts_buys(self):
        cfg = fresh_config()
        cfg["filters"]["min_smart_wallets"] = 3
        passed, verdicts = scanner.run_filters(cfg, self.pair, self.rug, smart_buys=2)
        self.assertFalse(passed)
        passed2, _ = scanner.run_filters(cfg, self.pair, self.rug, smart_buys=3)
        self.assertTrue(passed2)


class TestPaperEngine(unittest.TestCase):
    def setUp(self):
        self.cfg = fresh_config()
        self.state = fresh_state()
        self.eng = papermod.PaperEngine(self.cfg, self.state)

    def _cand(self, price=0.001, mint="MintA", symbol="AAA"):
        return {"mint": mint, "name": "Test", "symbol": symbol, "price_usd": price}

    def test_open_and_take_profit(self):
        pos, err = self.eng.open_position(self._cand(price=0.001))
        self.assertIsNone(err)
        self.assertEqual(self.state["balance_usd"], 100.0)  # 110 - 10
        self.assertAlmostEqual(pos["amount"], 10000.0)
        closed = self.eng.update_positions({"MintA": 0.0016})  # +60%
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["reason"], "take_profit")
        self.assertAlmostEqual(closed[0]["pnl_usd"], 6.0)
        self.assertAlmostEqual(self.state["balance_usd"], 116.0)

    def test_stop_loss(self):
        self.eng.open_position(self._cand(price=0.001))
        closed = self.eng.update_positions({"MintA": 0.0009})  # -10%
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["reason"], "stop_loss")
        self.assertAlmostEqual(closed[0]["pnl_usd"], -1.0)

    def test_max_hold(self):
        pos, _ = self.eng.open_position(self._cand(price=0.001))
        pos["max_hold_until_ms"] = papermod.now_ms() - 1
        closed = self.eng.update_positions({"MintA": 0.001})  # flat
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["reason"], "max_hold")

    def test_no_price_means_no_sale(self):
        self.eng.open_position(self._cand(price=0.001))
        closed = self.eng.update_positions({})
        self.assertEqual(closed, [])
        self.assertEqual(len(self.state["positions"]), 1)

    def test_max_positions_and_balance(self):
        for i in range(3):
            pos, err = self.eng.open_position(self._cand(mint=f"M{i}", symbol=f"S{i}"))
            self.assertIsNone(err, err)
        pos, err = self.eng.open_position(self._cand(mint="M3", symbol="S3"))
        self.assertIsNone(pos)
        self.assertIn("max open", err)
        # duplicate mint rejected
        pos, err = self.eng.open_position(self._cand(mint="M0", symbol="S0"))
        self.assertIsNone(pos)

    def test_stats(self):
        self.eng.open_position(self._cand(price=0.001, mint="M1"))
        self.eng.update_positions({"M1": 0.0016})  # +$6 win
        self.eng.open_position(self._cand(price=0.001, mint="M2"))
        self.eng.update_positions({"M2": 0.0009})  # -$1 loss
        s = self.eng.stats()
        self.assertEqual(s["trades"], 2)
        self.assertEqual(s["wins"], 1)
        self.assertEqual(s["losses"], 1)
        self.assertEqual(s["win_rate_pct"], 50.0)
        self.assertAlmostEqual(s["total_pnl_usd"], 5.0)
        self.assertAlmostEqual(s["equity_usd"], 115.0)
        self.assertAlmostEqual(s["total_return_pct"], 4.55, places=1)

    def test_radar_score_carried_to_trade(self):
        # Itachi-style panel shows the entry radar score per closed trade.
        cand = self._cand(price=0.001, mint="M9")
        cand["radar_score"] = 87
        pos, err = self.eng.open_position(cand)
        self.assertIsNone(err)
        self.assertEqual(pos["radar_score"], 87)
        closed = self.eng.update_positions({"M9": 0.0016})  # take profit
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["radar_score"], 87)


class TestScannerCycle(unittest.TestCase):
    def test_scan_once_with_fake_client(self):
        cfg = fresh_config()
        state = fresh_state()
        mint = "HV26ekt6XSrRbz7D1uExmNV21qhCRRRbN8JJ6SkPpump"
        pair = copy.deepcopy(load_fixture("dexscreener_token.json")["pairs"][0])
        pair["pairCreatedAt"] = int(time.time() * 1000) - 60_000  # 1 min ago
        rug = load_fixture("rugcheck_pump_token.json")
        profiles = [
            {"chainId": "solana", "tokenAddress": mint},
            {"chainId": "base", "tokenAddress": "0xBASE"},
            {"chainId": "solana", "tokenAddress": "AlreadySeenMint"},
        ]
        state["seen_mints"]["AlreadySeenMint"] = "2026-12-10T00:00:00Z"
        client = FakeClient(profiles, {mint: [pair]}, {mint: rug})
        cands = scanner.scan_once(cfg, state, client)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["mint"], mint)
        self.assertTrue(cands[0]["passed"])
        self.assertIn(mint, state["seen_mints"])

    def test_candidate_carries_radar_components(self):
        # The panel's scorings section renders the radar sub-scores.
        cfg = fresh_config()
        state = fresh_state()
        mint = "HV26ekt6XSrRbz7D1uExmNV21qhCRRRbN8JJ6SkPpump"
        pair = copy.deepcopy(load_fixture("dexscreener_token.json")["pairs"][0])
        pair["pairCreatedAt"] = int(time.time() * 1000) - 60_000
        rug = load_fixture("rugcheck_pump_token.json")
        client = FakeClient([{"chainId": "solana", "tokenAddress": mint}],
                            {mint: [pair]}, {mint: rug})
        cands = scanner.scan_once(cfg, state, client)
        self.assertEqual(len(cands), 1)
        comps = cands[0].get("radar_components")
        self.assertIsNotNone(comps)
        self.assertEqual(len(comps), 7)
        self.assertEqual(sum(c["points"] for c in comps), cands[0]["radar_score"])
        self.assertEqual([c["name"] for c in comps],
                         ["mint_revoked", "freeze_revoked", "lp_safe", "concentration",
                          "insiders", "liquidity", "activity"])

    def test_old_pair_skipped(self):
        cfg = fresh_config()
        state = fresh_state()
        mint = "OldMint1111111111111111111111111111111111"
        pair = copy.deepcopy(load_fixture("dexscreener_token.json")["pairs"][0])
        pair["pairCreatedAt"] = int(time.time() * 1000) - 10 * 3600 * 1000  # 10h ago
        rug = load_fixture("rugcheck_pump_token.json")
        client = FakeClient([{"chainId": "solana", "tokenAddress": mint}],
                            {mint: [pair]}, {mint: rug})
        cands = scanner.scan_once(cfg, state, client)
        self.assertEqual(len(cands), 1)
        self.assertIn("too old", cands[0]["error"])


class TestSmartMoney(unittest.TestCase):
    def test_wallet_bought_token_detected(self):
        mint = "MintXYZ"
        client = FakeClient([], {}, {}, txs={
            "WalletA": ["sig1"],
            "sig1": {"transaction": {"message": {"accountKeys": [{"pubkey": mint}]}}},
        })
        self.assertTrue(scanner.wallet_bought_token(client, "WalletA", mint))

    def test_wallet_bought_token_rpc_error_is_unknown(self):
        class BrokenClient:
            def wallet_signatures(self, wallet, limit=10):
                raise RuntimeError("boom")
        self.assertIsNone(scanner.wallet_bought_token(BrokenClient(), "W", "MintXYZ"))


class TestStorage(unittest.TestCase):
    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "state.json")
            state = fresh_state()
            state["trades"].append({"mint": "X", "pnl_usd": 1.5})
            storage.save_state(state, path)
            loaded = storage.load_state(path)
            self.assertEqual(loaded["trades"][0]["pnl_usd"], 1.5)
            self.assertEqual(loaded["balance_usd"], 110.0)

    def test_corrupt_state_returns_defaults(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "state.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("{not json")
            loaded = storage.load_state(path)
            self.assertEqual(loaded["positions"], [])


class TestPanelPersistence(unittest.TestCase):
    """Itachi-style panel: scoring persistence + panel helpers."""

    def _cand(self, mint, symbol, score, passed, comps=None):
        return {"mint": mint, "name": symbol, "symbol": symbol,
                "radar_score": score, "passed": passed,
                "radar_components": comps or [
                    {"name": "mint_revoked", "max": 20, "points": 20, "detail": "x"}]}

    def test_hook_records_scores_and_activity(self):
        state = fresh_state()
        state["recent_scores"] = []
        state["recent_activity"] = []
        report = {
            "candidates": [
                self._cand("M1", "AAA", 90, True),
                self._cand("M2", "BBB", 30, False),
                {"mint": "M3", "error": "no pair"},
            ],
            "opened": [], "closed": [],
        }
        botmod._record_cycle_hook(state, report)
        self.assertEqual(len(state["recent_scores"]), 2)  # error candidate skipped
        self.assertEqual(state["recent_scores"][0]["symbol"], "AAA")
        self.assertTrue(state["recent_scores"][0]["passed"])
        self.assertFalse(state["recent_scores"][1]["passed"])
        self.assertEqual(state["recent_scores"][0]["components"][0]["name"], "mint_revoked")
        self.assertEqual(len(state["recent_activity"]), 1)
        self.assertIn("3 new candidate(s), 1 passed", state["recent_activity"][0]["text"])
        self.assertEqual(state["recent_activity"][0]["tag"], "اسکن")

    def test_hook_caps_recent_scores_at_8(self):
        state = fresh_state()
        state["recent_scores"] = []
        state["recent_activity"] = []
        cands = [self._cand(f"M{i}", f"S{i}", 50 + i, i % 2 == 0) for i in range(10)]
        botmod._record_cycle_hook(state, {"candidates": cands, "opened": [], "closed": []})
        self.assertEqual(len(state["recent_scores"]), 8)
        self.assertEqual(state["recent_scores"][0]["symbol"], "S2")  # newest last, oldest dropped
        self.assertEqual(state["recent_scores"][-1]["symbol"], "S9")

    def test_equity_points(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel"))
        import panel as panelmod
        cfg = fresh_config()
        state = fresh_state()
        state["trades"] = [
            {"pnl_usd": 6.0, "opened_at": "2026-12-11T03:00:00Z", "closed_at": "2026-12-11T03:05:00Z"},
            {"pnl_usd": -1.0, "opened_at": "2026-12-11T03:06:00Z", "closed_at": "2026-12-11T03:10:00Z"},
        ]
        state["balance_usd"] = 115.0
        pts = panelmod.equity_points(cfg, state, {})
        self.assertEqual(pts[0]["equity"], 110.0)
        self.assertEqual(pts[0]["t"], "2026-12-11T03:00:00Z")
        self.assertEqual(pts[1]["equity"], 116.0)
        self.assertEqual(pts[2]["equity"], 115.0)
        self.assertEqual(pts[-1]["equity"], 115.0)  # current equity
        # no trades: single current point
        state2 = fresh_state()
        pts2 = panelmod.equity_points(cfg, state2, {})
        self.assertEqual(len(pts2), 1)
        self.assertEqual(pts2[0]["equity"], 110.0)

    def test_rules_list_uses_real_config(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel"))
        import panel as panelmod
        rules = panelmod.rules_list(fresh_config())
        by_label = {r["label"]: r["value"] for r in rules}
        self.assertEqual(len(rules), 7)
        self.assertEqual(by_label["شرط خرید"], "گذشتن از همه‌ی فیلترها")
        self.assertEqual(by_label["حد ضرر"], "-8٪")
        self.assertEqual(by_label["حد سود"], "+50٪")
        self.assertEqual(by_label["حجم هر معامله"], "$10.00")
        self.assertEqual(by_label["حداکثر زمان نگهداری"], "60 دقیقه")
        self.assertEqual(by_label["حداقل نقدینگی توکن"], "$5,000")
        self.assertEqual(by_label["فاصله اسکن بازار"], "60 ثانیه")

    def test_activity_events_merge_and_sort(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel"))
        import panel as panelmod
        state = fresh_state()
        state["recent_activity"] = [{"time": "2026-12-11T03:00:00Z", "tag": "اسکن",
                                     "text": "SCAN found 2 new candidate(s), 0 passed"}]
        state["recent_scores"] = [{"symbol": "AAA", "score": 30, "passed": False,
                                   "time": "2026-12-11T03:01:00Z"}]
        state["recent_alerts"] = [{"symbol": "BBB", "radar_score": 90, "price_usd": 0.001,
                                   "time": "2026-12-11T03:02:00Z"}]
        state["trades"] = [{"symbol": "CCC", "pnl_usd": -1.5, "pnl_pct": -15.0,
                            "reason": "stop_loss", "closed_at": "2026-12-11T03:03:00Z"}]
        events = panelmod.activity_events(state, ["bot started", "getUpdates failed: boom"])
        self.assertEqual(len(events), 6)
        self.assertEqual(events[0]["tag"], "فروش")  # newest first
        self.assertEqual(events[1]["tag"], "خرید")
        self.assertEqual(events[2]["tag"], "امتیاز")
        self.assertIn("SCORE AAA total 30", events[2]["text"])
        self.assertEqual(events[3]["tag"], "اسکن")
        self.assertEqual(events[-1]["tag"], "لاگ")  # undated lines last
        self.assertIsNone(events[-1]["time"])


class TestBotToken(unittest.TestCase):
    def test_missing_token_file_is_none(self):
        with tempfile.TemporaryDirectory() as d:
            old = botmod.TOKEN_PATH
            try:
                botmod.TOKEN_PATH = os.path.join(d, "token.txt")
                self.assertIsNone(botmod.load_token())
            finally:
                botmod.TOKEN_PATH = old

    def test_token_file_reads_first_line(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "token.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("123456:ABC-DEF\n")
            old = botmod.TOKEN_PATH
            try:
                botmod.TOKEN_PATH = path
                self.assertEqual(botmod.load_token(), "123456:ABC-DEF")
            finally:
                botmod.TOKEN_PATH = old


if __name__ == "__main__":
    unittest.main(verbosity=2)
