"""Memeify v2 invention tests — run with: python3 test_inventions.py

Covers smart-money alerts, rug radar, and the paper-trading league.
Uses the real API responses saved in fixtures/ (captured live on
2026-12-10) plus fake clients, so no network is needed.

One fixture is labelled MUTATED: a real RugCheck report whose
mint/freeze authorities were flipped to "live" to build a genuine
danger case (no live rugged token was at hand when capturing).
"""

import copy
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import paper as papermod
import rug_radar
import smart_money
import storage

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")

WALLET = "H76G3mA14Emb4EcgNzgXkmCBQEQmYTMSWsgRjRz3zbq"  # test wallet only
BUY_SIG = "2J1uNTtDBQa8xYMzf4bjkA27PUm7vSdH4QbNfFKKamsRmT1Bf6tzSANy5E1xGoRCcKKv9FAGMmwdZ3EbU5BC2ja9"
BUY_MINT = "GAjsyekYVjqxoShZqn7DL2XrXhZP2uLH3au3Geufpump"


def load_fixture(name):
    with open(os.path.join(FIX, name), "r", encoding="utf-8") as f:
        return json.load(f)


def fresh_config():
    cfg = storage.load_config()
    cfg["filters"]["min_smart_wallets"] = 0
    cfg["pump_listener"]["enabled"] = False  # keep scan tests offline
    return cfg


def fresh_state():
    state = storage.default_state()
    state["balance_usd"] = 110.0
    return state


class FakeSmClient:
    """Fake LiveClient for smart-money / radar tests (no network)."""

    def __init__(self, sigs_by_wallet=None, tx_by_sig=None,
                 pairs_by_mint=None, rug_by_mint=None, fail_sigs=False):
        self.sigs_by_wallet = sigs_by_wallet or {}
        self.tx_by_sig = tx_by_sig or {}
        self.pairs_by_mint = pairs_by_mint or {}
        self.rug_by_mint = rug_by_mint or {}
        self.fail_sigs = fail_sigs
        self.calls = []

    def wallet_signatures(self, wallet, limit=10):
        self.calls.append(("wallet_signatures", wallet))
        if self.fail_sigs:
            raise RuntimeError("boom")
        return [{"signature": s} for s in self.sigs_by_wallet.get(wallet, [])][:limit]

    def transaction_meta(self, signature):
        self.calls.append(("transaction_meta", signature))
        return self.tx_by_sig.get(signature)

    def token_pairs(self, mint):
        return self.pairs_by_mint.get(mint, [])

    def rugcheck(self, mint):
        return self.rug_by_mint[mint]


# ------------------------------------------------------------------ radar ----

class TestRugRadar(unittest.TestCase):
    def setUp(self):
        self.pair = load_fixture("dexscreener_token.json")["pairs"][0]
        self.rug = load_fixture("rugcheck_pump_token.json")
        self.risky_pair = load_fixture("dexscreener_risky_token.json")
        self.risky_rug = load_fixture("rugcheck_risky_token.json")

    def test_real_freemap_scores_safe(self):
        r = rug_radar.score_token(self.pair, self.rug)
        self.assertEqual(r["score"], 87)
        self.assertEqual(r["band"], "safe")
        self.assertEqual(r["band_fa"], "نسبتاً امن")
        self.assertEqual(r["reasons"], [])

    def test_real_mdaq_scores_safe_with_pool_excluded(self):
        # Live MDAQ: raw top holder is 83.9% — the bonding curve.
        # After excluding the pool account the largest person holds 8.4%.
        r = rug_radar.score_token(self.risky_pair, self.risky_rug)
        self.assertEqual(r["score"], 84)
        self.assertEqual(r["band"], "safe")
        conc = next(c for c in r["components"] if c["name"] == "concentration")
        self.assertEqual(conc["points"], 12)
        self.assertIn("8.40%", conc["detail"])
        self.assertIn("excluded 1 pool account", conc["detail"])

    def test_mutated_live_authorities_score_danger(self):
        # MUTATED fixture: real FREEMAP report, authorities flipped live.
        rug = copy.deepcopy(self.rug)
        rug["mintAuthority"] = "LiveMintAuthority111111111111111111111111"
        rug["freezeAuthority"] = "LiveFreezeAuthority11111111111111111111"
        rug["topHolders"][1]["pct"] = 45.0  # largest non-pool holder
        r = rug_radar.score_token(self.pair, rug)
        self.assertLess(r["score"], 50)
        self.assertEqual(r["band"], "danger")
        self.assertTrue(any("mint authority" in x for x in r["reasons"]))
        self.assertTrue(any("freeze authority" in x for x in r["reasons"]))

    def test_missing_data_scores_zero_danger(self):
        r = rug_radar.score_token(None, None)
        self.assertEqual(r["score"], 0)
        self.assertEqual(r["band"], "danger")
        self.assertTrue(r["reasons"])

    def test_band_boundaries(self):
        self.assertEqual(rug_radar.band_for(100)[0], "safe")
        self.assertEqual(rug_radar.band_for(80)[0], "safe")
        self.assertEqual(rug_radar.band_for(79)[0], "caution")
        self.assertEqual(rug_radar.band_for(50)[0], "caution")
        self.assertEqual(rug_radar.band_for(49)[0], "danger")
        self.assertEqual(rug_radar.band_for(0)[0], "danger")

    def test_score_mint_with_fake_client(self):
        client = FakeSmClient(
            pairs_by_mint={BUY_MINT: [self.risky_pair]},
            rug_by_mint={BUY_MINT: self.risky_rug})
        result = rug_radar.score_mint(client, BUY_MINT)
        self.assertEqual(result["score"], 84)
        self.assertEqual(result["symbol"], "MDAQ")
        self.assertIn("dexscreener.com", result["dexscreener_url"])

    def test_score_mint_no_pair_is_error(self):
        client = FakeSmClient(pairs_by_mint={}, rug_by_mint={})
        result = rug_radar.score_mint(client, BUY_MINT)
        self.assertIn("error", result)

    def test_format_score_contains_reasons(self):
        rug = copy.deepcopy(self.rug)
        rug["mintAuthority"] = "LiveMintAuthority111111111111111111111111"
        r = rug_radar.score_token(self.pair, rug)
        text = rug_radar.format_score(r)
        self.assertIn(str(r["score"]), text)
        self.assertIn("mint authority", text)


# ------------------------------------------------------------- smart money ----

class TestSmartMoneyDetect(unittest.TestCase):
    def test_real_buy_tx_detected(self):
        tx = load_fixture("smart_money_tx_buy.json")
        buys = smart_money.detect_buys_in_tx(tx, WALLET)
        self.assertEqual(len(buys), 1)
        self.assertEqual(buys[0]["mint"], BUY_MINT)
        self.assertEqual(buys[0]["kind"], "new")
        self.assertAlmostEqual(buys[0]["amount"], 97545454.545454)

    def test_empty_tx_detects_nothing(self):
        tx = load_fixture("smart_money_tx_empty.json")
        self.assertEqual(smart_money.detect_buys_in_tx(tx, WALLET), [])

    def test_tiny_topup_is_noise(self):
        # Live noise case 2026-12-10: USDC 0.126326 -> 0.126426 (+0.08%).
        tx = {"meta": {
            "preTokenBalances": [{"mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
                                  "owner": WALLET,
                                  "uiTokenAmount": {"uiAmount": 0.126326}}],
            "postTokenBalances": [{"mint": "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
                                   "owner": WALLET,
                                   "uiTokenAmount": {"uiAmount": 0.126426}}]}}
        self.assertEqual(smart_money.detect_buys_in_tx(tx, WALLET), [])

    def test_big_topup_detected(self):
        tx = {"meta": {
            "preTokenBalances": [{"mint": "MintX", "owner": WALLET,
                                  "uiTokenAmount": {"uiAmount": 100.0}}],
            "postTokenBalances": [{"mint": "MintX", "owner": WALLET,
                                   "uiTokenAmount": {"uiAmount": 250.0}}]}}
        buys = smart_money.detect_buys_in_tx(tx, WALLET)
        self.assertEqual(len(buys), 1)
        self.assertEqual(buys[0]["kind"], "topup")
        self.assertEqual(buys[0]["prev_amount"], 100.0)

    def test_other_wallets_balances_ignored(self):
        tx = {"meta": {
            "preTokenBalances": [],
            "postTokenBalances": [{"mint": "MintY", "owner": "SomebodyElse",
                                   "uiTokenAmount": {"uiAmount": 999.0}}]}}
        self.assertEqual(smart_money.detect_buys_in_tx(tx, WALLET), [])

    def test_malformed_tx_returns_empty(self):
        self.assertEqual(smart_money.detect_buys_in_tx(None, WALLET), [])
        self.assertEqual(smart_money.detect_buys_in_tx({}, WALLET), [])
        self.assertEqual(smart_money.detect_buys_in_tx({"meta": None}, WALLET), [])


class TestSmartMoneyWatcher(unittest.TestCase):
    def _client(self, **kw):
        return FakeSmClient(
            sigs_by_wallet={WALLET: [BUY_SIG]},
            tx_by_sig={BUY_SIG: load_fixture("smart_money_tx_buy.json")},
            **kw)

    def test_empty_watchlist_makes_no_calls(self):
        cfg = fresh_config()
        cfg["smart_money_watchlist"] = []
        client = self._client()
        watcher = smart_money.SmartMoneyWatcher(cfg, client, fresh_state())
        self.assertFalse(watcher.active)
        result = watcher.poll_once()
        self.assertFalse(result["enabled"])
        self.assertEqual(result["buys"], [])
        self.assertEqual(client.calls, [])  # zero RPC calls

    def test_detects_buy_then_remembers(self):
        cfg = fresh_config()
        cfg["smart_money_watchlist"] = [WALLET]
        state = fresh_state()
        watcher = smart_money.SmartMoneyWatcher(cfg, self._client(), state)
        self.assertTrue(watcher.active)
        first = watcher.poll_once()
        self.assertEqual(len(first["buys"]), 1)
        self.assertEqual(first["buys"][0]["mint"], BUY_MINT)
        self.assertEqual(first["buys"][0]["wallet"], WALLET)
        second = watcher.poll_once()
        self.assertEqual(second["buys"], [])  # remembered, no re-alert

    def test_rpc_error_fails_soft(self):
        cfg = fresh_config()
        cfg["smart_money_watchlist"] = [WALLET]
        watcher = smart_money.SmartMoneyWatcher(cfg, self._client(fail_sigs=True), fresh_state())
        result = watcher.poll_once()
        self.assertEqual(result["buys"], [])
        self.assertEqual(len(result["errors"]), 1)

    def test_enrich_buy_adds_radar(self):
        client = FakeSmClient(
            pairs_by_mint={BUY_MINT: [load_fixture("dexscreener_risky_token.json")]},
            rug_by_mint={BUY_MINT: load_fixture("rugcheck_risky_token.json")})
        buy = {"mint": BUY_MINT, "kind": "new", "amount": 97545454.5,
               "wallet": WALLET, "signature": BUY_SIG}
        enriched = smart_money.enrich_buy(client, buy)
        self.assertEqual(enriched["symbol"], "MDAQ")
        self.assertEqual(enriched["radar_score"], 84)
        text = smart_money.format_buy_alert(enriched)
        self.assertIn("MDAQ", text)
        self.assertIn("84/100", text)


# ----------------------------------------------------------------- league ----

class TestLeague(unittest.TestCase):
    def _cand(self, price=0.001, mint="MintA", symbol="AAA"):
        return {"mint": mint, "name": "Test", "symbol": symbol, "price_usd": price}

    def test_strategies_trade_same_signals_differently(self):
        cfg = fresh_config()
        state = fresh_state()
        league = papermod.League(cfg)
        cands = [self._cand(price=0.001, mint="M1", symbol="S1")]
        stats = league.run_cycle(state, cands, {})
        # conservative buys $5, balanced $10, aggressive $20 — same coin
        subs = state["league"]["portfolios"]
        self.assertAlmostEqual(subs["conservative"]["positions"][0]["size_usd"], 5.0)
        self.assertAlmostEqual(subs["balanced"]["positions"][0]["size_usd"], 10.0)
        self.assertAlmostEqual(subs["aggressive"]["positions"][0]["size_usd"], 20.0)
        self.assertEqual(stats["balanced"]["open_positions"], 1)

    def test_leaderboard_orders_by_return_and_includes_admin(self):
        cfg = fresh_config()
        state = fresh_state()
        league = papermod.League(cfg)
        # Admin + strategies all buy M1 at $0.001, then price doubles.
        main = papermod.PaperEngine(cfg, state)
        main.open_position(self._cand(price=0.001, mint="M1", symbol="S1"))
        league.open_all(state, [self._cand(price=0.001, mint="M1", symbol="S1")])
        # force different exits: aggressive TP is +100% so it holds;
        # balanced TP +50% sells; conservative TP +25% sells earlier.
        prices = {"M1": 0.002}  # +100%
        main.update_positions(prices)
        league.update_all(state, prices)
        board = league.leaderboard(state, prices)
        self.assertEqual(len(board), 4)
        self.assertEqual(board[0]["key"], "aggressive")  # +$20 on $110
        self.assertEqual(board[0]["rank"], 1)
        keys = [e["key"] for e in board]
        self.assertIn("admin", keys)
        # all entries carry the stats fields the formatter needs
        for e in board:
            self.assertIn("equity_usd", e)
            self.assertIn("total_return_pct", e)

    def test_league_reset_keeps_admin(self):
        cfg = fresh_config()
        state = fresh_state()
        main = papermod.PaperEngine(cfg, state)
        main.open_position(self._cand(price=0.001, mint="M1", symbol="S1"))
        league = papermod.League(cfg)
        league.run_cycle(state, [self._cand(price=0.001, mint="M2", symbol="S2")], {})
        league.reset(state)
        # Admin untouched, strategies wiped back to starting balance
        self.assertEqual(len(state["positions"]), 1)
        self.assertAlmostEqual(state["balance_usd"], 100.0)
        for sub in state["league"]["portfolios"].values():
            self.assertEqual(sub["positions"], [])
            self.assertEqual(sub["trades"], [])
            self.assertAlmostEqual(sub["balance_usd"], 110.0)

    def test_league_disabled(self):
        cfg = fresh_config()
        cfg["league"]["enabled"] = False
        state = fresh_state()
        league = papermod.League(cfg)
        self.assertEqual(league.run_cycle(state, [self._cand()], {}), {})
        board = league.leaderboard(state)
        self.assertEqual(len(board), 1)
        self.assertEqual(board[0]["key"], "admin")

    def test_deterministic(self):
        def run_once():
            cfg = fresh_config()
            state = fresh_state()
            league = papermod.League(cfg)
            cands = [self._cand(price=0.001, mint="M1", symbol="S1"),
                     self._cand(price=0.002, mint="M2", symbol="S2")]
            league.run_cycle(state, cands, {"M1": 0.0015, "M2": 0.0018})
            return league.leaderboard(state, {"M1": 0.0015, "M2": 0.0018})
        a, b = run_once(), run_once()
        self.assertEqual(a, b)

    def test_format_leaderboard(self):
        cfg = fresh_config()
        state = fresh_state()
        entries = papermod.League(cfg).leaderboard(state)
        text = papermod.format_leaderboard(entries)
        self.assertIn("لیگ پیپرتریدینگ", text)
        self.assertIn("ادمین", text)
        self.assertIn("محافظه‌کار", text)

    def test_run_cycle_includes_league(self):
        # End-to-end: paper.run_cycle with a fake scan client.
        import scanner

        class ScanClient(FakeSmClient):
            def __init__(self):
                super().__init__(
                    pairs_by_mint={BUY_MINT: [load_fixture("dexscreener_risky_token.json")]},
                    rug_by_mint={BUY_MINT: load_fixture("rugcheck_risky_token.json")})
                self.profiles = [{"chainId": "solana", "tokenAddress": BUY_MINT}]

            def latest_profiles(self):
                return self.profiles

            def token_pairs_multi(self, mints):
                out = []
                for m in mints:
                    out.extend(self.pairs_by_mint.get(m, []))
                return out

        cfg = fresh_config()
        # The MDAQ fixture pair was captured live on 10 Dec 2026, so it
        # ages past the 120-minute max_age gate within hours; this test
        # is about radar + filter behaviour, not the age gate, so disable
        # the age gate here (age gating is covered by its own tests).
        cfg["scanner"]["max_age_minutes"] = 10 ** 9
        state = fresh_state()
        report = papermod.run_cycle(cfg, state, ScanClient(), save=False)
        self.assertIn("leaderboard", report)
        self.assertEqual(len(report["leaderboard"]), 4)
        # Honest live finding: the MDAQ candidate carries radar 84 but
        # does NOT pass the v1 filters — RugCheck reports its market as
        # "pump_fun" (not "pump_fun_amm"), the bonding curve holds
        # 83.94% (v1 has no pool exclusion), and its USD liquidity is
        # None. The radar handles all three; v1 filters do not. The
        # league therefore holds nothing yet — same as the admin's portfolio.
        cand = next(c for c in report["candidates"] if c.get("mint") == BUY_MINT)
        self.assertEqual(cand["radar_score"], 84)
        self.assertFalse(cand["passed"])
        self.assertEqual(report["leaderboard"][0]["trades"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
