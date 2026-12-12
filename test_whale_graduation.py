"""Memeify whale + graduation alert tests — python3 test_whale_graduation.py

Mocked fetch functions only; NO network. Pure in-memory state dicts;
nothing here touches data/state.json. All money is virtual.
"""

import os
import sys
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import graduation
import whale_alerts
from smart_money import DiscoveryRateLimited

MINT_A = "HV26ekt6XSrRbz7D1uExmNV21qhCRRRbN8JJ6SkPpump"
MINT_B = "3mMr65oMH7rX3JC5igKtbfEcsV3W4J86ejB9FStLpump"
POOL_A = "PoolAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
POOL_B = "PoolBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB"
ADMIN = "0"
NOW = 1_800_000_000_000  # fixed epoch ms


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).isoformat()


def cfg(**whale_over):
    whale = {"enabled": True, "default_threshold_usd": 5000.0,
             "cooldown_minutes": 10, "max_alerts_per_hour": 6,
             "poll_seconds": 60, "cache_ttl_seconds": 30,
             "max_pools_per_run": 10, "max_trade_age_minutes": 30}
    whale.update(whale_over)
    return {"admin_user_id": ADMIN, "whale": whale,
            "graduation": {"enabled": True, "poll_seconds": 120,
                           "max_mints_per_run": 60,
                           "min_liquidity_usd": 1000.0}}


def pair(mint=MINT_A, pool=POOL_A, dex="pumpswap", liquidity=50000.0,
         price="0.001", symbol="AAA"):
    return {"chainId": "solana", "dexId": dex, "pairAddress": pool,
            "baseToken": {"address": mint, "symbol": symbol,
                          "name": "Test " + symbol},
            "priceUsd": price, "liquidity": {"usd": liquidity},
            "marketCap": 123456.0,
            "url": f"https://dexscreener.com/solana/{pool}"}


def gt_trade(tx, volume, kind="buy", wallet="WhaleWallet1111111111111111111111111111",
             price="0.001", at_ms=None):
    """One raw GeckoTerminal trade item (shape parse_gt_trades reads)."""
    return {"attributes": {
        "tx_from_address": wallet, "kind": kind,
        "volume_in_usd": str(volume), "price_from_in_usd": price,
        "block_timestamp": iso(at_ms if at_ms is not None else NOW - 60_000),
        "tx_hash": tx}}


def gt_payload(*trades):
    return {"data": list(trades)}


def state_with_position(uid="111", mint=MINT_A, symbol="AAA"):
    return {"users": {uid: {"balance_usd": 110.0, "trades": [],
                            "positions": [{"mint": mint,
                                           "symbol": symbol}]}},
            "mint_watchlist": [], "recent_alerts": []}


class WhaleBase(unittest.TestCase):
    def setUp(self):
        whale_alerts.clear_cache()
        self.pair_calls = []
        self.trade_calls = []

    def fetch_pairs(self, pairs):
        def fetch(mints):
            self.pair_calls.append(list(mints))
            return [p for p in pairs
                    if p["baseToken"]["address"] in mints]
        return fetch

    def fetch_trades(self, by_pool):
        def fetch(pool):
            self.trade_calls.append(pool)
            return by_pool.get(pool, gt_payload())
        return fetch

    def run_whale(self, state, pairs, by_pool, config=None, now=NOW,
                  force=True):
        return whale_alerts.check_whale_alerts(
            config or cfg(), state,
            fetch_trades=self.fetch_trades(by_pool),
            fetch_pairs=self.fetch_pairs(pairs),
            now_ms=now, force=force)


class TestWhaleThreshold(WhaleBase):
    def test_big_buy_alerts_with_payload(self):
        state = state_with_position()
        result = self.run_whale(
            state, [pair()],
            {POOL_A: gt_payload(gt_trade("tx1", 8000))})
        self.assertEqual(len(result["alerts"]), 1)
        alert = result["alerts"][0]
        self.assertEqual(alert["kind"], "whale_buy")
        self.assertEqual(alert["user_id"], "111")
        self.assertEqual(alert["mint"], MINT_A)
        self.assertEqual(alert["symbol"], "AAA")
        self.assertEqual(alert["amount_usd"], 8000.0)
        self.assertEqual(alert["price_usd"], 0.001)
        self.assertEqual(alert["liquidity_usd"], 50000.0)
        self.assertEqual(alert["tx_hash"], "tx1")
        self.assertEqual(alert["sources"], ["position"])
        self.assertEqual(alert["threshold_usd"], 5000.0)

    def test_below_threshold_and_sells_ignored(self):
        state = state_with_position()
        result = self.run_whale(
            state, [pair()],
            {POOL_A: gt_payload(gt_trade("tx1", 4999.99),
                                gt_trade("tx2", 90000, kind="sell"))})
        self.assertEqual(result["alerts"], [])

    def test_exactly_at_threshold_alerts(self):
        state = state_with_position()
        result = self.run_whale(
            state, [pair()], {POOL_A: gt_payload(gt_trade("tx1", 5000))})
        self.assertEqual(len(result["alerts"]), 1)

    def test_per_user_threshold(self):
        state = state_with_position("111")
        state["users"]["222"] = {"balance_usd": 110.0, "trades": [],
                                 "positions": [{"mint": MINT_A,
                                                "symbol": "AAA"}]}
        whale_alerts.set_whale_settings(state, "222",
                                        threshold_usd=20000)
        result = self.run_whale(
            state, [pair()], {POOL_A: gt_payload(gt_trade("tx1", 8000))})
        self.assertEqual([a["user_id"] for a in result["alerts"]], ["111"])

    def test_global_watchlist_goes_to_admin(self):
        state = {"users": {}, "mint_watchlist": [MINT_A],
                 "recent_alerts": []}
        result = self.run_whale(
            state, [pair()], {POOL_A: gt_payload(gt_trade("tx1", 8000))})
        self.assertEqual(len(result["alerts"]), 1)
        self.assertEqual(result["alerts"][0]["user_id"], ADMIN)
        self.assertEqual(result["alerts"][0]["sources"], ["watchlist"])

    def test_stale_trade_ignored(self):
        state = state_with_position()
        old = gt_trade("tx-old", 8000, at_ms=NOW - 31 * 60_000)
        result = self.run_whale(state, [pair()],
                                {POOL_A: gt_payload(old)})
        self.assertEqual(result["alerts"], [])


class TestWhaleRateLimits(WhaleBase):
    def test_dedupe_by_tx_hash(self):
        state = state_with_position()
        by_pool = {POOL_A: gt_payload(gt_trade("tx1", 8000))}
        first = self.run_whale(state, [pair()], by_pool)
        whale_alerts.clear_cache()
        second = self.run_whale(state, [pair()], by_pool,
                                now=NOW + 11 * 60_000)
        self.assertEqual(len(first["alerts"]), 1)
        self.assertEqual(second["alerts"], [])  # same tx, past cooldown

    def test_cooldown_suppresses_and_does_not_replay(self):
        state = state_with_position()
        first = self.run_whale(
            state, [pair()], {POOL_A: gt_payload(gt_trade("tx1", 8000))})
        whale_alerts.clear_cache()
        # New whale 5 min later: inside the 10-min per-token cooldown.
        second = self.run_whale(
            state, [pair()], {POOL_A: gt_payload(gt_trade("tx2", 9000))},
            now=NOW + 5 * 60_000)
        whale_alerts.clear_cache()
        # After cooldown the suppressed tx2 must NOT replay stale;
        # a genuinely new tx3 alerts.
        third = self.run_whale(
            state, [pair()],
            {POOL_A: gt_payload(gt_trade("tx2", 9000),
                                gt_trade("tx3", 7000))},
            now=NOW + 11 * 60_000)
        self.assertEqual(len(first["alerts"]), 1)
        self.assertEqual(second["alerts"], [])
        self.assertEqual([a["tx_hash"] for a in third["alerts"]], ["tx3"])

    def test_biggest_buy_wins_cooldown_slot(self):
        state = state_with_position()
        result = self.run_whale(
            state, [pair()],
            {POOL_A: gt_payload(gt_trade("tx-small", 6000),
                                gt_trade("tx-big", 50000))})
        self.assertEqual([a["tx_hash"] for a in result["alerts"]],
                         ["tx-big"])

    def test_hourly_cap(self):
        state = state_with_position()
        config = cfg(cooldown_minutes=0, max_alerts_per_hour=2)
        result = self.run_whale(
            state, [pair()],
            {POOL_A: gt_payload(gt_trade("tx1", 6000),
                                gt_trade("tx2", 7000),
                                gt_trade("tx3", 8000))},
            config=config)
        self.assertEqual(len(result["alerts"]), 2)

    def test_toggle_off_no_alert_no_fetch(self):
        state = state_with_position()
        whale_alerts.set_whale_settings(state, "111", enabled=False)
        result = self.run_whale(
            state, [pair()], {POOL_A: gt_payload(gt_trade("tx1", 8000))})
        self.assertEqual(result["alerts"], [])
        self.assertEqual(result["skipped_reason"], "no watched tokens")
        self.assertEqual(self.pair_calls, [])
        self.assertEqual(self.trade_calls, [])

    def test_interval_guard_and_cache(self):
        state = state_with_position()
        by_pool = {POOL_A: gt_payload(gt_trade("tx1", 8000))}
        self.run_whale(state, [pair()], by_pool, force=False)
        # 30s later: interval guard (60s) skips without any fetch.
        skipped = self.run_whale(state, [pair()], by_pool,
                                 now=NOW + 30_000, force=False)
        self.assertEqual(skipped["skipped_reason"], "interval")
        # Forced run inside cache TTL: pairs refetched, trades cached.
        self.run_whale(state, [pair()], by_pool, now=NOW + 20_000)
        self.assertEqual(self.trade_calls, [POOL_A])

    def test_429_backoff(self):
        state = state_with_position()

        def limited(pool):
            raise DiscoveryRateLimited("GeckoTerminal 429")

        result = whale_alerts.check_whale_alerts(
            cfg(), state, fetch_trades=limited,
            fetch_pairs=self.fetch_pairs([pair()]),
            now_ms=NOW, force=True)
        self.assertEqual(result["alerts"], [])
        self.assertTrue(any("429" in e for e in result["errors"]))
        again = self.run_whale(
            state, [pair()], {POOL_A: gt_payload(gt_trade("tx1", 8000))},
            now=NOW + 60_000)
        self.assertEqual(again["skipped_reason"], "rate-limit backoff")

    def test_settings_validation(self):
        state = {}
        settings, err = whale_alerts.set_whale_settings(
            state, "111", threshold_usd=50)
        self.assertIsNone(settings)
        self.assertIn("between", err)
        settings, err = whale_alerts.set_whale_settings(
            state, "111", enabled="yes")
        self.assertIsNone(settings)
        settings, err = whale_alerts.set_whale_settings(
            state, "111", enabled=True, threshold_usd=2500)
        self.assertIsNone(err)
        self.assertEqual(settings["threshold_usd"], 2500.0)
        # Defaults: ON + $5,000 for a brand-new user.
        fresh = whale_alerts.get_whale_settings({}, "999", cfg())
        self.assertTrue(fresh["enabled"])
        self.assertEqual(fresh["threshold_usd"], 5000.0)


class GraduationBase(unittest.TestCase):
    def run_grad(self, state, pairs, config=None, now=NOW, force=True):
        def fetch(mints):
            return [p for p in pairs
                    if p["baseToken"]["address"] in mints]
        return graduation.check_graduations(
            config or cfg(), state, fetch_pairs=fetch,
            now_ms=now, force=force)


class TestGraduation(GraduationBase):
    def test_pumpfun_to_raydium_alerts_once(self):
        state = {"users": {}, "mint_watchlist": [MINT_A],
                 "recent_alerts": []}
        curve = pair(dex="pumpfun", liquidity=None)
        curve["liquidity"] = {}
        first = self.run_grad(state, [curve])
        self.assertEqual(first["alerts"], [])
        migrated = pair(dex="raydium", liquidity=42000.0)
        second = self.run_grad(state, [curve, migrated],
                               now=NOW + 120_000)
        self.assertEqual(len(second["alerts"]), 1)
        alert = second["alerts"][0]
        self.assertEqual(alert["kind"], "graduation")
        self.assertEqual(alert["dex_id"], "raydium")
        self.assertEqual(alert["prev_dex_ids"], ["pumpfun"])
        self.assertEqual(alert["liquidity_usd"], 42000.0)
        self.assertEqual(alert["price_usd"], 0.001)
        self.assertEqual(alert["user_ids"], [ADMIN])
        self.assertFalse(alert["broadcast"])
        # No repeat alerts on later polls.
        third = self.run_grad(state, [migrated], now=NOW + 240_000)
        self.assertEqual(third["alerts"], [])
        self.assertIn(MINT_A, state["graduation"]["alerted"])

    def test_pumpfun_to_pumpswap_alerts(self):
        state = state_with_position()
        self.run_grad(state, [pair(dex="pumpfun")])
        result = self.run_grad(state, [pair(dex="pumpswap")],
                               now=NOW + 120_000)
        self.assertEqual(len(result["alerts"]), 1)
        self.assertEqual(result["alerts"][0]["dex_id"], "pumpswap")
        self.assertEqual(result["alerts"][0]["user_ids"], ["111"])

    def test_first_sighting_already_graduated_no_alert(self):
        # Old coin added to the watchlist long after migration.
        state = {"users": {}, "mint_watchlist": [MINT_A],
                 "recent_alerts": []}
        first = self.run_grad(state, [pair(dex="raydium")])
        second = self.run_grad(state, [pair(dex="raydium")],
                               now=NOW + 120_000)
        self.assertEqual(first["alerts"], [])
        self.assertEqual(second["alerts"], [])

    def test_recent_alert_origin_alerts_on_first_sighting(self):
        # Alerted as a fresh curve coin; migrated while bot was down.
        state = {"users": {}, "mint_watchlist": [],
                 "recent_alerts": [{"mint": MINT_A, "symbol": "AAA"}]}
        result = self.run_grad(state, [pair(dex="pumpswap")])
        self.assertEqual(len(result["alerts"]), 1)
        self.assertTrue(result["alerts"][0]["broadcast"])
        again = self.run_grad(state, [pair(dex="pumpswap")],
                              now=NOW + 120_000)
        self.assertEqual(again["alerts"], [])

    def test_dust_liquidity_pool_does_not_count(self):
        state = {"users": {}, "mint_watchlist": [MINT_A],
                 "recent_alerts": []}
        self.run_grad(state, [pair(dex="pumpfun")])
        dust = self.run_grad(
            state, [pair(dex="raydium", liquidity=50.0)],
            now=NOW + 120_000)
        self.assertEqual(dust["alerts"], [])
        # The real migration pool later still alerts.
        real = self.run_grad(
            state, [pair(dex="raydium", liquidity=30000.0)],
            now=NOW + 240_000)
        self.assertEqual(len(real["alerts"]), 1)

    def test_toggle_off_excludes_user(self):
        state = state_with_position()
        graduation.set_graduation_enabled(state, "111", False)
        self.assertFalse(graduation.graduation_enabled(state, "111"))
        self.assertTrue(graduation.graduation_enabled(state, "222"))
        self.run_grad(state, [pair(dex="pumpfun")])
        result = self.run_grad(state, [pair(dex="raydium")],
                               now=NOW + 120_000)
        self.assertEqual(len(result["alerts"]), 1)
        self.assertEqual(result["alerts"][0]["user_ids"], [])

    def test_no_pair_yet_then_graduation(self):
        state = {"users": {}, "mint_watchlist": [MINT_B],
                 "recent_alerts": []}
        first = self.run_grad(state, [])
        self.assertEqual(first["alerts"], [])
        self.assertEqual(first["mints_checked"], 1)
        result = self.run_grad(
            state, [pair(mint=MINT_B, pool=POOL_B, dex="raydium",
                         symbol="BBB")],
            now=NOW + 120_000)
        self.assertEqual(len(result["alerts"]), 1)
        self.assertEqual(result["alerts"][0]["symbol"], "BBB")

    def test_interval_guard_and_disabled(self):
        state = {"users": {}, "mint_watchlist": [MINT_A],
                 "recent_alerts": []}
        self.run_grad(state, [pair(dex="pumpfun")], force=False)
        skipped = self.run_grad(state, [pair(dex="raydium")],
                                now=NOW + 60_000, force=False)
        self.assertEqual(skipped["skipped_reason"], "interval")
        config = cfg()
        config["graduation"]["enabled"] = False
        disabled = self.run_grad(state, [pair(dex="raydium")],
                                 config=config, now=NOW + 999_000)
        self.assertEqual(disabled["skipped_reason"], "disabled")

    def test_fetch_error_is_soft(self):
        state = {"users": {}, "mint_watchlist": [MINT_A],
                 "recent_alerts": []}

        def boom(mints):
            raise RuntimeError("dexscreener down")

        result = graduation.check_graduations(
            cfg(), state, fetch_pairs=boom, now_ms=NOW, force=True)
        self.assertEqual(result["alerts"], [])
        self.assertTrue(result["errors"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
