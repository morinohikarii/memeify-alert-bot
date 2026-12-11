"""Memeify orders tests — run with: python3 test_orders.py

Per-position SL/TP/trailing rules, limit orders, price alerts and
the rug guard. Pure in-memory state dicts; nothing here touches
data/state.json. All money is virtual.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import orders
import paper as papermod

MINT_A = "HV26ekt6XSrRbz7D1uExmNV21qhCRRRbN8JJ6SkPpump"
MINT_B = "3mMr65oMH7rX3JC5igKtbfEcsV3W4J86ejB9FStLpump"


def cfg():
    return {
        "paper": {"starting_balance_usd": 110.0, "trade_size_usd": 10.0,
                  "max_open_positions": 3, "stop_loss_pct": -8.0,
                  "take_profit_pct": 50.0, "max_hold_minutes": 60},
        "limit_orders": {"ttl_hours": 24, "max_open": 10},
        "price_alerts": {"max": 20},
        "rug_guard": {"enabled": True, "drop_pct": 50, "floor_usd": 1000,
                      "cooldown_minutes": 30},
    }


def pf(balance=110.0):
    return {"balance_usd": balance, "positions": [], "trades": []}


def quote(mint=MINT_A, price=1.0, symbol="AAA", liquidity=10000.0):
    return {"mint": mint, "price_usd": price, "name": "Test", "symbol": symbol,
            "url": None, "liquidity_usd": liquidity}


def buy(p, price=1.0, usd=10.0, **rules):
    pos, err = papermod.manual_buy(cfg(), p, quote(price=price), usd, **rules)
    assert err is None, err
    return pos


def state_with(p, uid="111"):
    return {"users": {uid: p}}


class TestPositionRules(unittest.TestCase):
    def test_defaults_from_config(self):
        p = pf()
        pos = buy(p)
        self.assertEqual(pos["sl_pct"], -8.0)
        self.assertEqual(pos["tp_pct"], 50.0)
        self.assertIsNone(pos["trailing_pct"])
        self.assertEqual(pos["peak_price"], 1.0)
        self.assertEqual(pos["entry_liquidity_usd"], 10000.0)
        self.assertIsNone(pos["last_rug_alert_ms"])

    def test_custom_tp_closes_early_custom_sl_holds(self):
        p = pf()
        buy(p, sl_pct=-20.0, tp_pct=10.0)
        engine = papermod.PaperEngine(cfg(), p)
        self.assertEqual(engine.update_positions({MINT_A: 0.90}), [])  # -10% > custom SL
        closed = engine.update_positions({MINT_A: 1.10})  # +10% = custom TP
        self.assertEqual([t["reason"] for t in closed], ["take_profit"])
        self.assertEqual(closed[0]["sl_pct"], -20.0)
        self.assertEqual(closed[0]["tp_pct"], 10.0)

    def test_custom_sl_closes_before_default(self):
        p = pf()
        buy(p, sl_pct=-5.0)
        closed = papermod.PaperEngine(cfg(), p).update_positions({MINT_A: 0.94})
        self.assertEqual([t["reason"] for t in closed], ["stop_loss"])

    def test_trailing_ratchet(self):
        p = pf()
        pos = buy(p, sl_pct=-90.0, tp_pct=1000.0, trailing_pct=10.0)
        engine = papermod.PaperEngine(cfg(), p)
        self.assertEqual(engine.update_positions({MINT_A: 1.5}), [])
        self.assertEqual(pos["peak_price"], 1.5)
        self.assertEqual(engine.update_positions({MINT_A: 1.40}), [])  # above 1.35
        self.assertEqual(engine.update_positions({MINT_A: 1.6}), [])   # peak ratchets
        self.assertEqual(pos["peak_price"], 1.6)
        self.assertEqual(engine.update_positions({MINT_A: 1.45}), [])  # above 1.44
        closed = engine.update_positions({MINT_A: 1.43})               # below 1.44
        self.assertEqual([t["reason"] for t in closed], ["trailing_stop"])

    def test_set_position_rules_and_validation(self):
        p = pf()
        pos = buy(p)
        out, err = papermod.set_position_rules(
            cfg(), p, MINT_A, sl_pct=-15.0, trailing_pct=5.0)
        self.assertIsNone(err)
        self.assertIs(out, pos)
        self.assertAlmostEqual(pos["stop_loss_price"], 0.85)
        self.assertAlmostEqual(pos["take_profit_price"], 1.5)  # unchanged TP
        self.assertEqual(pos["peak_price"], 1.0)
        out, err = papermod.set_position_rules(cfg(), p, MINT_A, trailing_pct=0)
        self.assertIsNone(err)
        self.assertIsNone(pos["trailing_pct"])
        for kwargs in ({"sl_pct": 5.0}, {"sl_pct": -95.0}, {"tp_pct": 0.0},
                       {"tp_pct": 2000.0}, {"trailing_pct": 60.0},
                       {"trailing_pct": -1.0}, {"sl_pct": "x"}):
            out, err = papermod.set_position_rules(cfg(), p, MINT_A, **kwargs)
            self.assertIsNone(out, kwargs)
            self.assertTrue(err, kwargs)
        out, err = papermod.set_position_rules(cfg(), p, MINT_B, sl_pct=-5.0)
        self.assertIsNone(out)
        self.assertTrue(err)
        # manual_buy rejects bad rules too
        pos2, err = papermod.manual_buy(cfg(), pf(), quote(), 10.0, sl_pct=3.0)
        self.assertIsNone(pos2)
        self.assertTrue(err)

    def test_old_position_without_new_fields_uses_defaults(self):
        p = pf()
        p["positions"].append({
            "mint": MINT_A, "name": "Old", "symbol": "AAA", "entry_price": 1.0,
            "size_usd": 10.0, "amount": 10.0,
            "opened_at_ms": papermod.now_ms(), "opened_at": papermod.iso_now(),
            "radar_score": None, "stop_loss_price": 0.92,
            "take_profit_price": 1.5,
            "max_hold_until_ms": papermod.now_ms() + 3600_000,
        })
        engine = papermod.PaperEngine(cfg(), p)
        self.assertEqual(engine.update_positions({MINT_A: 0.95}), [])
        closed = engine.update_positions({MINT_A: 0.91})  # past default -8%
        self.assertEqual([t["reason"] for t in closed], ["stop_loss"])

    def test_auto_open_position_fields_and_quote_liquidity(self):
        p = pf()
        pos, err = papermod.PaperEngine(cfg(), p).open_position(
            {"mint": MINT_A, "price_usd": 2.0, "symbol": "AAA",
             "liquidity_usd": 7777.0})
        self.assertIsNone(err)
        self.assertEqual((pos["sl_pct"], pos["tp_pct"], pos["trailing_pct"]),
                         (-8.0, 50.0, None))
        self.assertEqual(pos["peak_price"], 2.0)
        self.assertEqual(pos["entry_liquidity_usd"], 7777.0)

        class FakeClient:
            def token_pairs_multi(self, mints):
                return [{"chainId": "solana", "liquidity": {"usd": 4242},
                         "baseToken": {"address": mints[0], "name": "T",
                                       "symbol": "AAA"},
                         "priceUsd": "0.5", "url": "https://example.invalid"}]

        q, err = papermod.fetch_live_quote(cfg(), MINT_A, client=FakeClient())
        self.assertIsNone(err)
        self.assertEqual(q["liquidity_usd"], 4242.0)


class TestLimitOrders(unittest.TestCase):
    def test_limit_buy_fills_at_or_below_not_above(self):
        p = pf()
        order, err = orders.add_limit_order(cfg(), p, MINT_A, "AAA", "buy", 10.0, 0.90)
        self.assertIsNone(err)
        self.assertEqual(len(order["id"]), 8)
        st = state_with(p)
        events = orders.check_orders_and_alerts(cfg(), st, {MINT_A: 0.95},
                                                {MINT_A: 9000.0})
        self.assertEqual(events, [])
        self.assertEqual(len(orders.list_limit_orders(p)), 1)
        events = orders.check_orders_and_alerts(cfg(), st, {MINT_A: 0.90},
                                                {MINT_A: 9000.0})
        self.assertEqual([e["kind"] for e in events], ["limit_filled"])
        self.assertEqual(events[0]["user_id"], "111")
        self.assertEqual(events[0]["position"]["entry_price"], 0.90)
        self.assertEqual(events[0]["position"]["entry_liquidity_usd"], 9000.0)
        self.assertEqual(orders.list_limit_orders(p), [])
        self.assertAlmostEqual(p["balance_usd"], 100.0)

    def test_limit_expiry(self):
        p = pf()
        order, err = orders.add_limit_order(cfg(), p, MINT_A, "AAA", "buy", 10.0, 0.90)
        self.assertIsNone(err)
        events = orders.check_orders_and_alerts(
            cfg(), state_with(p), {MINT_A: 0.50}, now_ms=order["expires_at_ms"] + 1)
        self.assertEqual([e["kind"] for e in events], ["limit_expired"])
        self.assertEqual(orders.list_limit_orders(p), [])
        self.assertEqual(p["positions"], [])

    def test_limit_sell_fills(self):
        p = pf()
        buy(p, price=1.0)
        order, err = orders.add_limit_order(cfg(), p, MINT_A, "AAA", "sell", "all", 1.20)
        self.assertIsNone(err)
        st = state_with(p)
        self.assertEqual(orders.check_orders_and_alerts(cfg(), st, {MINT_A: 1.10}), [])
        events = orders.check_orders_and_alerts(cfg(), st, {MINT_A: 1.25})
        self.assertEqual([e["kind"] for e in events], ["limit_filled"])
        self.assertEqual(events[0]["trade"]["reason"], "manual")
        self.assertEqual(p["positions"], [])
        self.assertAlmostEqual(p["balance_usd"], 112.5)

    def test_limit_failed_and_validation_and_cancel(self):
        p = pf(balance=5.0)  # no reservation: checked at fill
        order, err = orders.add_limit_order(cfg(), p, MINT_A, "AAA", "buy", 10.0, 0.90)
        self.assertIsNone(err)
        events = orders.check_orders_and_alerts(cfg(), state_with(p), {MINT_A: 0.80})
        self.assertEqual([e["kind"] for e in events], ["limit_failed"])
        self.assertTrue(events[0]["error"])
        self.assertEqual(orders.list_limit_orders(p), [])
        for args in [("bad", "AAA", "buy", 10.0, 1.0),
                     (MINT_A, "AAA", "hold", 10.0, 1.0),
                     (MINT_A, "AAA", "buy", 0.5, 1.0),
                     (MINT_A, "AAA", "buy", 2000.0, 1.0),
                     (MINT_A, "AAA", "buy", 10.0, 0.0),
                     (MINT_A, "AAA", "sell", "lots", 1.0)]:
            out, err = orders.add_limit_order(cfg(), p, *args)
            self.assertIsNone(out, args)
            self.assertTrue(err, args)
        order, _ = orders.add_limit_order(cfg(), p, MINT_A, "AAA", "buy", 5.0, 0.9)
        self.assertTrue(orders.cancel_limit_order(p, order["id"]))
        self.assertFalse(orders.cancel_limit_order(p, order["id"]))


class TestAlertsSettingsRug(unittest.TestCase):
    def test_price_alerts_one_shot_both_directions(self):
        p = pf()
        a1, err = orders.add_price_alert(cfg(), p, MINT_A, "AAA", 1.20, "above")
        self.assertIsNone(err)
        a2, err = orders.add_price_alert(cfg(), p, MINT_B, "BBB", 0.80, "below")
        self.assertIsNone(err)
        st = state_with(p)
        self.assertEqual(orders.check_orders_and_alerts(
            cfg(), st, {MINT_A: 1.10, MINT_B: 0.90}), [])
        events = orders.check_orders_and_alerts(
            cfg(), st, {MINT_A: 1.20, MINT_B: 0.80})
        self.assertEqual([e["kind"] for e in events],
                         ["price_alert", "price_alert"])
        self.assertEqual(orders.list_price_alerts(p), [])
        self.assertEqual(orders.check_orders_and_alerts(
            cfg(), st, {MINT_A: 1.30, MINT_B: 0.70}), [])  # one-shot
        out, err = orders.add_price_alert(cfg(), p, MINT_A, "AAA", 1.0, "sideways")
        self.assertIsNone(out)
        self.assertTrue(err)
        a3, _ = orders.add_price_alert(cfg(), p, MINT_A, "AAA", 2.0, "above")
        self.assertTrue(orders.delete_price_alert(p, a3["id"]))
        self.assertFalse(orders.delete_price_alert(p, a3["id"]))

    def test_settings(self):
        p = pf()
        self.assertEqual(orders.get_settings(p),
                         {"rug_auto_exit": False, "daily_report": False})
        settings, err = orders.set_setting(p, "daily_report", True)
        self.assertIsNone(err)
        self.assertTrue(settings["daily_report"])
        for key, value in [("nope", True), ("daily_report", "yes")]:
            out, err = orders.set_setting(p, key, value)
            self.assertIsNone(out)
            self.assertTrue(err)

    def test_rug_alert_cooldown_and_auto_exit(self):
        p = pf()
        pos = buy(p)  # entry liquidity 10000
        st = state_with(p)
        now = papermod.now_ms()
        # liquidity 4000 = -60% drop (> 50%): alert, position stays
        events = orders.check_orders_and_alerts(
            cfg(), st, {MINT_A: 1.0}, {MINT_A: 4000.0}, now_ms=now)
        self.assertEqual([e["kind"] for e in events], ["rug_alert"])
        self.assertEqual(events[0]["entry_liquidity_usd"], 10000.0)
        self.assertEqual(events[0]["liquidity_usd"], 4000.0)
        self.assertEqual(len(p["positions"]), 1)
        # cooldown: no repeat within 30 minutes
        events = orders.check_orders_and_alerts(
            cfg(), st, {MINT_A: 1.0}, {MINT_A: 4000.0}, now_ms=now + 10 * 60_000)
        self.assertEqual(events, [])
        events = orders.check_orders_and_alerts(
            cfg(), st, {MINT_A: 1.0}, {MINT_A: 4000.0}, now_ms=now + 31 * 60_000)
        self.assertEqual([e["kind"] for e in events], ["rug_alert"])
        # healthy liquidity: silent
        events = orders.check_orders_and_alerts(
            cfg(), st, {MINT_A: 1.0}, {MINT_A: 9000.0}, now_ms=now + 62 * 60_000)
        self.assertEqual(events, [])
        # auto-exit on: closes with rug_guard
        orders.set_setting(p, "rug_auto_exit", True)
        events = orders.check_orders_and_alerts(
            cfg(), st, {MINT_A: 0.95}, {MINT_A: 900.0}, now_ms=now + 63 * 60_000)
        self.assertEqual([e["kind"] for e in events], ["rug_exit"])
        self.assertEqual(events[0]["trade"]["reason"], "rug_guard")
        self.assertEqual(p["positions"], [])
        self.assertIs(pos, events[0]["position"])

    def test_relevant_mints_and_bad_data(self):
        p = pf()
        buy(p)
        orders.add_limit_order(cfg(), p, MINT_B, "BBB", "buy", 5.0, 0.5)
        orders.add_price_alert(cfg(), p, MINT_B, "BBB", 2.0, "above")
        self.assertEqual(sorted(orders.relevant_mints(state_with(p))),
                         sorted([MINT_A, MINT_B]))
        # never raises on garbage
        self.assertEqual(orders.check_orders_and_alerts(cfg(), None, None), [])
        self.assertEqual(orders.check_orders_and_alerts(
            cfg(), {"users": {"1": "junk", "2": {"limit_orders": [42],
                                                 "positions": [None]}}},
            {MINT_A: "x"}), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
