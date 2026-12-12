"""Tests for copytrade.py + risk.py — pure logic, no network.

Run: python3 test_copytrade_risk.py
"""

import time
import unittest

import copytrade
import risk

NOW = 1_800_000_000.0  # fixed epoch (2027-01-15) for determinism
MINT = "So11111111111111111111111111111111111111112"


def cluster(count=3, score=85, price=0.001, mint=MINT):
    """A find_clusters()-shaped signal with enriched buys."""
    wallets = [f"Wallet{i}" + "x" * 36 for i in range(count)]
    return {
        "mint": mint, "symbol": "TEST", "name": "Test Coin",
        "wallets": wallets, "count": count,
        "buys": [{"mint": mint, "wallet": w, "kind": "new",
                  "symbol": "TEST", "name": "Test Coin",
                  "price_usd": price, "radar_score": score}
                 for w in wallets],
    }


def state_with_user(uid="111", cash=110.0, positions=None, **copy_kw):
    state = {"users": {uid: {"balance_usd": cash,
                             "positions": positions or [], "trades": []}}}
    if copy_kw:
        _s, err = copytrade.update_settings(state, uid, **copy_kw)
        assert err is None, err
    return state


class RiskDefaultsTest(unittest.TestCase):
    def test_defaults_off(self):
        s = risk.default_settings()
        self.assertFalse(s["enabled"])
        self.assertFalse(s["apply_to_manual"])
        self.assertEqual(s["base_usd"], 10.0)
        self.assertEqual(s["max_pct_equity"], 5.0)
        self.assertEqual(s["max_total_exposure_pct"], 25.0)

    def test_disabled_sizes_zero(self):
        usd, reason = risk.size_position(1000, 0, 95, risk.default_settings())
        self.assertEqual(usd, 0.0)
        self.assertEqual(reason, "risk_disabled")

    def test_peek_does_not_register(self):
        state = {}
        self.assertFalse(risk.peek_settings(state, "9")["enabled"])
        self.assertNotIn("risk", state)

    def test_update_validation(self):
        state = {}
        _s, err = risk.update_settings(state, "9", base_usd=-5)
        self.assertEqual(err, "out_of_range:base_usd")
        _s, err = risk.update_settings(state, "9", nope=1)
        self.assertEqual(err, "unknown_setting:nope")
        s, err = risk.update_settings(state, "9", enabled=True, base_usd=20)
        self.assertIsNone(err)
        self.assertTrue(s["enabled"])
        self.assertEqual(state["risk"]["9"]["base_usd"], 20.0)


class RiskSizingTest(unittest.TestCase):
    def setUp(self):
        self.s = risk.default_settings()
        self.s["enabled"] = True
        # big equity so the % caps do not bind unless a test wants them
        self.equity = 100_000.0

    def test_tiers(self):
        self.assertEqual(risk.size_position(self.equity, 0, 95, self.s)[0], 15.0)
        self.assertEqual(risk.size_position(self.equity, 0, 90, self.s)[0], 15.0)
        self.assertEqual(risk.size_position(self.equity, 0, 85, self.s)[0], 10.0)
        self.assertEqual(risk.size_position(self.equity, 0, 80, self.s)[0], 10.0)
        self.assertEqual(risk.size_position(self.equity, 0, 75, self.s)[0], 5.0)
        self.assertEqual(risk.size_position(self.equity, 0, 70, self.s)[0], 5.0)

    def test_below_70_skips_by_default(self):
        usd, reason = risk.size_position(self.equity, 0, 69, self.s)
        self.assertEqual((usd, reason), (0.0, "score_below_floor"))

    def test_lowered_floor_allows_half_tier(self):
        self.s["radar_floor"] = 60
        self.assertEqual(risk.size_position(self.equity, 0, 65, self.s)[0], 5.0)
        self.assertEqual(risk.size_position(self.equity, 0, 59, self.s)[0], 0.0)

    def test_unknown_score_skips(self):
        self.assertEqual(risk.size_position(self.equity, 0, None, self.s)[0], 0.0)

    def test_per_trade_equity_cap(self):
        # 5% of $110 = $5.50, even at the 1.5x tier ($15 wanted)
        usd, reason = risk.size_position(110, 0, 95, self.s)
        self.assertEqual(usd, 5.5)
        self.assertIn("capped_by_equity_pct", reason)

    def test_total_exposure_cap(self):
        # 25% of $1000 = $250 room; $245 already open -> $5 left
        usd, reason = risk.size_position(1000, 245, 85, self.s)
        self.assertEqual(usd, 5.0)
        self.assertIn("capped_by_total_exposure", reason)

    def test_exposure_cap_reached(self):
        usd, reason = risk.size_position(1000, 250, 85, self.s)
        self.assertEqual((usd, reason), (0.0, "exposure_cap_reached"))

    def test_no_equity_and_below_minimum(self):
        self.assertEqual(risk.size_position(0, 0, 95, self.s)[1], "no_equity")
        # 5% of $10 = $0.50 < $1 minimum -> skip, not dust
        self.assertEqual(risk.size_position(10, 0, 95, self.s),
                         (0.0, "below_minimum"))

    def test_apply_to_manual_gate(self):
        self.assertFalse(risk.should_apply_to_manual(self.s))
        self.s["apply_to_manual"] = True
        self.assertTrue(risk.should_apply_to_manual(self.s))
        self.s["enabled"] = False
        self.assertFalse(risk.should_apply_to_manual(self.s))

    def test_portfolio_math(self):
        pf = {"balance_usd": 90.0, "positions": [
            {"mint": "A", "size_usd": 10.0, "amount": 100.0},
            {"mint": "B", "size_usd": 10.0, "amount": 5.0}]}
        self.assertEqual(risk.open_exposure_usd(pf), 20.0)
        # A marked at $0.20 -> $20; B unpriced -> cost $10; cash $90
        self.assertEqual(risk.portfolio_equity(pf, {"A": 0.2}), 120.0)
        self.assertEqual(risk.portfolio_equity(pf), 110.0)


class CopyDefaultsTest(unittest.TestCase):
    def test_defaults_off(self):
        s = copytrade.default_settings()
        self.assertFalse(s["enabled"])
        self.assertEqual(s["max_usd_per_copy"], 10.0)
        self.assertEqual(s["max_open_copies"], 3)
        self.assertEqual(s["daily_loss_cap_usd"], 30.0)
        self.assertEqual(s["radar_floor"], 75.0)
        self.assertEqual(s["min_wallets"], 3)

    def test_no_users_no_orders(self):
        self.assertEqual(copytrade.evaluate_signal({}, cluster(), now=NOW), [])

    def test_disabled_user_no_order(self):
        state = state_with_user()  # never opted in
        copytrade.get_settings(state, "111")  # registered but disabled
        self.assertEqual(copytrade.evaluate_signal(state, cluster(), now=NOW), [])

    def test_update_validation(self):
        state = {}
        _s, err = copytrade.update_settings(state, "1", max_open_copies=0)
        self.assertEqual(err, "out_of_range:max_open_copies")
        _s, err = copytrade.update_settings(state, "1", bogus=True)
        self.assertEqual(err, "unknown_setting:bogus")


class CopyEvaluateTest(unittest.TestCase):
    def test_happy_path_flat_size(self):
        state = state_with_user(enabled=True)
        orders = copytrade.evaluate_signal(state, cluster(), now=NOW)
        self.assertEqual(len(orders), 1)
        order = orders[0]
        self.assertEqual(order["user_id"], "111")
        self.assertEqual(order["mint"], MINT)
        self.assertEqual(order["usd"], 10.0)
        self.assertEqual(order["source"], "copy")
        self.assertEqual(order["wallet_count"], 3)
        self.assertIn("cluster_3_wallets", order["reason"])

    def test_min_wallets_gate(self):
        state = state_with_user(enabled=True)  # min_wallets default 3
        self.assertEqual(
            copytrade.evaluate_signal(state, cluster(count=2), now=NOW), [])
        copytrade.update_settings(state, "111", min_wallets=2)
        self.assertEqual(len(copytrade.evaluate_signal(
            state, cluster(count=2), now=NOW)), 1)

    def test_radar_floor_gate(self):
        state = state_with_user(enabled=True)  # floor default 75
        self.assertEqual(copytrade.evaluate_signal(
            state, cluster(score=74), now=NOW), [])
        self.assertEqual(len(copytrade.evaluate_signal(
            state, cluster(score=75), now=NOW)), 1)

    def test_missing_price_or_score_no_order(self):
        state = state_with_user(enabled=True)
        sig = cluster()
        for buy in sig["buys"]:
            buy["price_usd"] = None
        self.assertEqual(copytrade.evaluate_signal(state, sig, now=NOW), [])
        sig = cluster()
        for buy in sig["buys"]:
            buy["radar_score"] = None
        self.assertEqual(copytrade.evaluate_signal(state, sig, now=NOW), [])
        # explicit args rescue an unenriched signal
        self.assertEqual(len(copytrade.evaluate_signal(
            state, sig, radar_score=90, price=0.5, now=NOW)), 1)

    def test_single_buy_signal_shape(self):
        state = state_with_user(enabled=True, min_wallets=1)
        buy = {"mint": MINT, "wallet": "W1", "kind": "new",
               "symbol": "TEST", "price_usd": 0.001, "radar_score": 80}
        orders = copytrade.evaluate_signal(state, buy, now=NOW)
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]["wallet_count"], 1)

    def test_cash_caps_size(self):
        state = state_with_user(cash=4.0, enabled=True)
        orders = copytrade.evaluate_signal(state, cluster(), now=NOW)
        self.assertEqual(orders[0]["usd"], 4.0)
        state = state_with_user(cash=0.5, enabled=True)
        self.assertEqual(copytrade.evaluate_signal(state, cluster(), now=NOW), [])

    def test_already_holding_skips(self):
        pos = {"mint": MINT, "size_usd": 10.0, "source": "manual"}
        state = state_with_user(positions=[pos], enabled=True)
        self.assertEqual(copytrade.evaluate_signal(state, cluster(), now=NOW), [])

    def test_max_open_copies_cap(self):
        state = state_with_user(enabled=True, max_open_copies=2)
        copytrade.record_copy_open(state, "111", "MintA", 10, now=NOW)
        copytrade.record_copy_open(state, "111", "MintB", 10, now=NOW)
        self.assertEqual(copytrade.evaluate_signal(state, cluster(), now=NOW), [])
        copytrade.record_copy_close(state, "111", "MintA", 1.0, now=NOW)
        self.assertEqual(len(copytrade.evaluate_signal(
            state, cluster(), now=NOW)), 1)

    def test_tagged_positions_count_toward_cap(self):
        positions = [{"mint": f"Mint{i}", "size_usd": 10.0, "source": "copy"}
                     for i in range(3)]
        state = state_with_user(positions=positions, enabled=True)
        self.assertEqual(copytrade.evaluate_signal(state, cluster(), now=NOW), [])

    def test_only_opted_in_users_get_orders(self):
        state = state_with_user(enabled=True)
        state["users"]["222"] = {"balance_usd": 110.0, "positions": [],
                                 "trades": []}
        copytrade.update_settings(state, "222", enabled=True,
                                  max_usd_per_copy=25)
        state["users"]["333"] = {"balance_usd": 110.0, "positions": [],
                                 "trades": []}
        copytrade.get_settings(state, "333")  # disabled
        orders = copytrade.evaluate_signal(state, cluster(), now=NOW)
        self.assertEqual([o["user_id"] for o in orders], ["111", "222"])
        self.assertEqual(orders[1]["usd"], 25.0)


class CopyDedupeAndLossCapTest(unittest.TestCase):
    def test_dedupe_within_cooldown(self):
        state = state_with_user(enabled=True)  # cooldown 24h
        copytrade.record_copy_open(state, "111", MINT, 10, now=NOW)
        copytrade.record_copy_close(state, "111", MINT, 2.0, now=NOW + 60)
        # closed already, but same token inside cooldown -> no re-copy
        self.assertEqual(copytrade.evaluate_signal(
            state, cluster(), now=NOW + 3600), [])
        # after the cooldown it may copy again
        self.assertEqual(len(copytrade.evaluate_signal(
            state, cluster(), now=NOW + 25 * 3600)), 1)

    def test_open_copy_blocks_same_mint(self):
        state = state_with_user(enabled=True, cooldown_hours=0)
        copytrade.record_copy_open(state, "111", MINT, 10, now=NOW)
        self.assertEqual(copytrade.evaluate_signal(
            state, cluster(), now=NOW + 10), [])

    def test_daily_loss_cap(self):
        state = state_with_user(enabled=True)  # cap $30
        copytrade.record_copy_open(state, "111", "MintA", 10, now=NOW)
        copytrade.record_copy_close(state, "111", "MintA", -20.0, now=NOW)
        self.assertEqual(copytrade.daily_loss_usd(state, "111", NOW), 20.0)
        self.assertEqual(len(copytrade.evaluate_signal(
            state, cluster(), now=NOW)), 1)  # still under cap
        copytrade.record_copy_close(state, "111", "MintB", -10.0, now=NOW)
        self.assertEqual(copytrade.daily_loss_usd(state, "111", NOW), 30.0)
        self.assertEqual(copytrade.evaluate_signal(
            state, cluster(), now=NOW), [])  # cap reached: no new copies
        # next UTC day the cap resets
        self.assertEqual(len(copytrade.evaluate_signal(
            state, cluster(), now=NOW + 86400)), 1)

    def test_wins_do_not_offset_loss_cap(self):
        state = state_with_user(enabled=True, daily_loss_cap_usd=15)
        copytrade.record_copy_close(state, "111", "MintA", -20.0, now=NOW)
        copytrade.record_copy_close(state, "111", "MintB", 50.0, now=NOW)
        self.assertEqual(copytrade.daily_loss_usd(state, "111", NOW), 20.0)
        self.assertEqual(copytrade.evaluate_signal(
            state, cluster(), now=NOW), [])

    def test_close_trade_helper_only_for_copy(self):
        state = state_with_user(enabled=True)
        self.assertIsNone(copytrade.record_copy_close_trade(
            state, "111", {"mint": MINT, "pnl_usd": -5, "source": "manual"},
            now=NOW))
        daily = copytrade.record_copy_close_trade(
            state, "111", {"mint": MINT, "pnl_usd": -5, "source": "copy"},
            now=NOW)
        self.assertEqual(daily["loss_usd"], 5.0)

    def test_apply_copy_tag(self):
        pos = {"mint": MINT, "source": "manual", "manual": True}
        copytrade.apply_copy_tag(pos, {"wallets": ["W1"], "wallet_count": 3,
                                       "radar_score": 85})
        self.assertEqual(pos["source"], "copy")
        self.assertFalse(pos["manual"])
        self.assertEqual(pos["copy_wallet_count"], 3)


class CopyRiskIntegrationTest(unittest.TestCase):
    def test_risk_sizing_caps_copy(self):
        # equity $110 -> 5% per-trade cap = $5.50 despite copy max $10
        state = state_with_user(enabled=True)
        risk.update_settings(state, "111", enabled=True)
        orders = copytrade.evaluate_signal(state, cluster(score=95), now=NOW)
        self.assertEqual(orders[0]["usd"], 5.5)
        self.assertIn("risk", orders[0]["reason"])

    def test_risk_tier_scales_below_copy_max(self):
        state = state_with_user(cash=10000.0, enabled=True,
                                max_usd_per_copy=50)
        risk.update_settings(state, "111", enabled=True, base_usd=10)
        orders = copytrade.evaluate_signal(state, cluster(score=75), now=NOW)
        self.assertEqual(orders[0]["usd"], 5.0)  # 0.5x tier

    def test_risk_skip_blocks_copy(self):
        # copy floor 75 passes at 76, but risk floor raised to 80 -> skip
        state = state_with_user(enabled=True)
        risk.update_settings(state, "111", enabled=True, radar_floor=80)
        self.assertEqual(copytrade.evaluate_signal(
            state, cluster(score=76), now=NOW), [])

    def test_risk_disabled_uses_flat_copy_size(self):
        state = state_with_user(enabled=True, max_usd_per_copy=12)
        orders = copytrade.evaluate_signal(state, cluster(score=95), now=NOW)
        self.assertEqual(orders[0]["usd"], 12.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
