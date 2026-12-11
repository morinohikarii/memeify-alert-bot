"""Memeify panel-feature tests — run with: python3 test_panel_features.py

Covers the token page backend + limit orders / price alerts / position
rules endpoints in panel/panel.py with fakes (no network, and state is
only ever an in-memory dict — data/state.json is never touched: the
payload functions mutate the dict they are handed and never save).
"""

import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "panel"))

import panel  # noqa: E402

MINT = "CsM7CnSdYpwxZd3AZgd4jz9kUjTtiG7WBfh86s42pump"
POOL = "6Pn2pzYnkNC4d3J4uMbfyYN8KAHDgzZUANeK9ckeBtLJ"
UID = 424242


def sample_pair():
    return {
        "chainId": "solana", "dexId": "pumpfun", "pairAddress": POOL,
        "baseToken": {"address": MINT, "name": "PO", "symbol": "PO"},
        "priceUsd": "0.00002839",
        "priceChange": {"m5": 1.5, "h1": -2.0, "h6": 10.0, "h24": 42.0},
        "volume": {"h24": 12345.0},
        "liquidity": {"usd": 9876.0},
        "marketCap": 28390.0, "fdv": 28390.0,
        "txns": {"h24": {"buys": 120, "sells": 80}},
        "url": "https://dexscreener.com/solana/" + POOL,
    }


class FakeClient:
    def __init__(self, pairs=None, boom=False):
        self.pairs = pairs if pairs is not None else [sample_pair()]
        self.boom = boom

    def token_pairs(self, mint):
        if self.boom:
            raise RuntimeError("dexscreener down")
        return self.pairs


def make_state():
    pf = {
        "balance_usd": 90.0,
        "positions": [{
            "mint": MINT, "name": "PO", "symbol": "PO",
            "entry_price": 0.00002, "size_usd": 10.0,
            "amount": 500000.0, "opened_at_ms": 1,
            "sl_pct": -8.0, "tp_pct": 50.0, "trailing_pct": None,
        }],
        "trades": [
            {"mint": MINT, "symbol": "PO", "pnl_usd": 1.0,
             "closed_at": "2026-12-11T00:00:00Z"},
            {"mint": "OtherMint1111111111111111111111111111111",
             "symbol": "X", "pnl_usd": -1.0,
             "closed_at": "2026-12-11T01:00:00Z"},
        ],
        "limit_orders": [{"id": 7, "mint": MINT, "symbol": "PO",
                          "side": "buy", "usd": 10.0,
                          "trigger_price": 0.00001, "status": "open"}],
        "price_alerts": [{"id": 3, "mint": MINT, "symbol": "PO",
                          "target_price": 0.00005, "direction": "above"}],
        "settings": {"rug_auto_exit": True, "daily_report": False},
    }
    return {
        "users": {str(UID): pf},
        "recent_scores": [{"mint": MINT, "symbol": "PO", "score": 83,
                           "components": [{"name": "liquidity", "max": 10,
                                           "points": 7}]}],
        "recent_alerts": [],
    }


CFG = {"paper": {"starting_balance_usd": 110.0}}


class TokenPayloadTests(unittest.TestCase):
    def test_without_auth_public_only(self):
        code, payload = panel.token_payload(
            CFG, make_state(), MINT, uid=None, client=FakeClient())
        self.assertEqual(code, 200)
        self.assertTrue(payload["ok"])
        self.assertFalse(payload["authenticated"])
        self.assertEqual(payload["meta"]["symbol"], "PO")
        self.assertEqual(payload["meta"]["radar_score"], 83)
        self.assertEqual(payload["radar"]["score"], 83)
        self.assertEqual(payload["radar"]["components"][0]["name"],
                         "liquidity")
        for key in ("my_position", "my_trades", "my_limit_orders",
                    "my_price_alerts"):
            self.assertIsNone(payload[key], key)

    def test_with_auth_includes_personal(self):
        code, payload = panel.token_payload(
            CFG, make_state(), MINT, uid=UID, client=FakeClient())
        self.assertEqual(code, 200)
        self.assertTrue(payload["authenticated"])
        self.assertEqual(payload["my_position"]["mint"], MINT)
        self.assertEqual(payload["my_position"]["sl_pct"], -8.0)
        self.assertIn("pnl_usd", payload["my_position"])
        self.assertEqual(len(payload["my_trades"]), 1)  # other mint out
        self.assertEqual([o["id"] for o in payload["my_limit_orders"]], [7])
        self.assertEqual([a["id"] for a in payload["my_price_alerts"]], [3])

    def test_fresh_radar_wins_and_error_falls_back(self):
        fresh = {"score": 91, "max_score": 100, "components": []}
        _c, payload = panel.token_payload(
            CFG, make_state(), MINT, client=FakeClient(), radar=fresh)
        self.assertEqual(payload["radar"]["score"], 91)
        _c, payload = panel.token_payload(
            CFG, make_state(), MINT, client=FakeClient(),
            radar={"error": "boom"})
        self.assertEqual(payload["radar"]["score"], 83)  # stored fallback

    def test_invalid_mint_no_pair_upstream(self):
        code, payload = panel.token_payload(CFG, {}, "nope!", client=FakeClient())
        self.assertEqual((code, payload["error"]), (400, "invalid_mint"))
        code, payload = panel.token_payload(
            CFG, {}, MINT, client=FakeClient(pairs=[]))
        self.assertEqual((code, payload["error"]), (404, "no_pair"))
        code, payload = panel.token_payload(
            CFG, {}, MINT, client=FakeClient(boom=True))
        self.assertEqual((code, payload["error"]), (502, "upstream"))


class PositionRulesTests(unittest.TestCase):
    def test_pass_through_only_provided_kwargs(self):
        calls = []

        def fake_set(cfg, pf, mint, **kwargs):
            calls.append((mint, kwargs))
            return {"mint": mint, **kwargs}, None

        code, payload = panel.position_rules_payload(
            CFG, make_state(), UID,
            {"mint": MINT, "trailing_pct": 0, "sl_pct": "-12"},
            set_rules_fn=fake_set)
        self.assertEqual(code, 200)
        # tp_pct omitted -> not forwarded; trailing 0 forwarded (disable)
        self.assertEqual(calls, [(MINT, {"sl_pct": -12.0,
                                         "trailing_pct": 0.0})])
        self.assertEqual(payload["position"]["sl_pct"], -12.0)

    def test_validation(self):
        for body in ({"mint": "bad!", "sl_pct": -5},
                     {"mint": MINT},                       # nothing to set
                     {"mint": MINT, "sl_pct": "abc"},      # non-numeric
                     {"mint": MINT, "tp_pct": True}):      # bool rejected
            code, payload = panel.position_rules_payload(
                CFG, make_state(), UID, body,
                set_rules_fn=lambda *a, **k: ({}, None))
            self.assertEqual(code, 400, body)
            self.assertFalse(payload["ok"])

    def test_engine_error_and_real_engine(self):
        code, _p = panel.position_rules_payload(
            CFG, make_state(), UID, {"mint": MINT, "sl_pct": -5},
            set_rules_fn=lambda *a, **k: (None, "engine says no"))
        self.assertEqual(code, 400)
        # real paper.set_position_rules on the in-memory portfolio
        state = make_state()
        code, payload = panel.position_rules_payload(
            CFG, state, UID, {"mint": MINT, "sl_pct": -12, "tp_pct": 80,
                              "trailing_pct": 5})
        self.assertEqual(code, 200)
        self.assertEqual(payload["position"]["sl_pct"], -12.0)
        self.assertEqual(payload["position"]["trailing_pct"], 5.0)
        code, payload = panel.position_rules_payload(
            CFG, state, UID, {"mint": MINT, "sl_pct": 5})  # wrong sign
        self.assertEqual(code, 400)


class LimitOrderTests(unittest.TestCase):
    def test_create_with_fake_engine_resolves_symbol_from_state(self):
        calls = []

        def fake_add(cfg, pf, mint, symbol, side, usd, trigger, **kw):
            calls.append((mint, symbol, side, usd, trigger, kw))
            return {"id": 9, "mint": mint, "symbol": symbol, "side": side,
                    "usd": usd, "trigger_price": trigger,
                    "status": "open"}, None

        code, payload = panel.limit_order_create_payload(
            CFG, make_state(), UID,
            {"mint": MINT, "side": "buy", "usd": 10,
             "trigger_price": 0.00001, "ttl_hours": 24},
            add_fn=fake_add,
            quote_fn=lambda c, m: self.fail("quote must not be fetched"))
        self.assertEqual(code, 200)
        self.assertEqual(calls[0][1], "PO")  # symbol from state, no quote
        self.assertEqual(calls[0][5], {"ttl_hours": 24.0})
        self.assertEqual(payload["order"]["id"], 9)

    def test_create_validation(self):
        base = {"mint": MINT, "side": "buy", "usd": 10,
                "trigger_price": 0.001}
        for patch in ({"side": "hold"}, {"usd": 0}, {"usd": "x"},
                      {"trigger_price": -1}, {"mint": "bad!"},
                      {"ttl_hours": 0}):
            code, _p = panel.limit_order_create_payload(
                CFG, make_state(), UID, {**base, **patch},
                add_fn=lambda *a, **k: ({}, None))
            self.assertEqual(code, 400, patch)

    def test_cancel_fake_and_missing(self):
        state = make_state()
        code, payload = panel.limit_order_cancel_payload(
            CFG, state, UID, {"id": 7},
            cancel_fn=lambda pf, oid: oid == 7)
        self.assertEqual(code, 200)
        code, _p = panel.limit_order_cancel_payload(
            CFG, state, UID, {"id": 999},
            cancel_fn=lambda pf, oid: False)
        self.assertEqual(code, 404)
        code, _p = panel.limit_order_cancel_payload(
            CFG, state, UID, {}, cancel_fn=lambda pf, oid: True)
        self.assertEqual(code, 400)

    def test_real_orders_engine_roundtrip(self):
        if panel.orders_mod is None:
            self.skipTest("orders.py not present")
        state = make_state()
        code, payload = panel.limit_order_create_payload(
            CFG, state, UID,
            {"mint": MINT, "side": "sell", "usd": 5,
             "trigger_price": 0.001})
        self.assertEqual(code, 200, payload)
        oid = payload["order"]["id"]
        code, payload = panel.limit_order_cancel_payload(
            CFG, state, UID, {"id": oid})
        self.assertEqual(code, 200, payload)
        self.assertNotIn(oid, [o["id"] for o in payload["orders"]])


class PriceAlertTests(unittest.TestCase):
    def _fake_add(self, calls):
        def fake_add(cfg, pf, mint, symbol, target, direction):
            calls.append((mint, symbol, target, direction))
            return {"id": 5, "mint": mint, "symbol": symbol,
                    "target_price": target, "direction": direction}, None
        return fake_add

    def test_auto_direction_above_and_below(self):
        quote = lambda c, m: ({"mint": m, "price_usd": 0.001,
                               "symbol": "PO"}, None)
        calls = []
        code, payload = panel.price_alert_create_payload(
            CFG, make_state(), UID,
            {"mint": MINT, "target_price": 0.002},
            add_fn=self._fake_add(calls), quote_fn=quote)
        self.assertEqual(code, 200)
        self.assertEqual(payload["alert"]["direction"], "above")
        code, payload = panel.price_alert_create_payload(
            CFG, make_state(), UID,
            {"mint": MINT, "target_price": 0.0005},
            add_fn=self._fake_add(calls), quote_fn=quote)
        self.assertEqual(payload["alert"]["direction"], "below")

    def test_explicit_direction_skips_quote_and_aliases(self):
        calls = []
        code, payload = panel.price_alert_create_payload(
            CFG, make_state(), UID,
            {"mint": MINT, "target_price": 0.002, "direction": "up"},
            add_fn=self._fake_add(calls),
            quote_fn=lambda c, m: self.fail("quote must not be fetched"))
        self.assertEqual(code, 200)
        self.assertEqual(payload["alert"]["direction"], "above")

    def test_auto_direction_needs_live_price(self):
        code, _p = panel.price_alert_create_payload(
            CFG, make_state(), UID, {"mint": MINT, "target_price": 0.002},
            add_fn=self._fake_add([]),
            quote_fn=lambda c, m: (None, "no live price"))
        self.assertEqual(code, 502)

    def test_validation_and_delete(self):
        for body in ({"mint": "bad!", "target_price": 1},
                     {"mint": MINT, "target_price": 0},
                     {"mint": MINT, "target_price": 1,
                      "direction": "sideways"}):
            code, _p = panel.price_alert_create_payload(
                CFG, make_state(), UID, body, add_fn=self._fake_add([]))
            self.assertEqual(code, 400, body)
        code, _p = panel.price_alert_delete_payload(
            CFG, make_state(), UID, {"id": 3},
            delete_fn=lambda pf, aid: aid == 3)
        self.assertEqual(code, 200)
        code, _p = panel.price_alert_delete_payload(
            CFG, make_state(), UID, {"id": 99},
            delete_fn=lambda pf, aid: False)
        self.assertEqual(code, 404)


class BuyWithRulesTests(unittest.TestCase):
    def test_rule_kwargs_parsing(self):
        kwargs, err = panel._rule_kwargs(
            {"sl_pct": -10, "tp_pct": "80", "trailing_pct": "",
             "usd": 10})
        self.assertIsNone(err)
        self.assertEqual(kwargs, {"sl_pct": -10.0, "tp_pct": 80.0})
        kwargs, err = panel._rule_kwargs({})
        self.assertEqual((kwargs, err), ({}, None))
        _k, err = panel._rule_kwargs({"sl_pct": "soon"})
        self.assertIsNotNone(err)

    def test_manual_buy_stores_rules(self):
        state = make_state()
        pf = panel.get_user_portfolio(state, 777, CFG)
        pf["balance_usd"] = 110.0
        pf["positions"] = []
        quote = {"mint": MINT, "price_usd": 0.001, "name": "PO",
                 "symbol": "PO"}
        kwargs, err = panel._rule_kwargs(
            {"sl_pct": -12, "tp_pct": 80, "trailing_pct": 5})
        self.assertIsNone(err)
        pos, err = panel.manual_buy(CFG, pf, quote, 10, **kwargs)
        self.assertIsNone(err)
        self.assertEqual(pos["sl_pct"], -12.0)
        self.assertEqual(pos["tp_pct"], 80.0)
        self.assertEqual(pos["trailing_pct"], 5.0)


class MePayloadTests(unittest.TestCase):
    def test_me_payload_additive_fields(self):
        handler = panel.Handler.__new__(panel.Handler)
        orig = panel.live_prices
        panel.live_prices = lambda cfg, mints: {MINT: 0.00003}
        try:
            state = make_state()
            pf = panel.get_user_portfolio(state, UID, CFG)
            payload = handler._me_payload(CFG, pf)
        finally:
            panel.live_prices = orig
        self.assertEqual(payload["positions"][0]["sl_pct"], -8.0)
        self.assertEqual(payload["positions"][0]["tp_pct"], 50.0)
        self.assertIsNone(payload["positions"][0]["trailing_pct"])
        self.assertEqual([o["id"] for o in payload["limit_orders"]], [7])
        self.assertEqual([a["id"] for a in payload["price_alerts"]], [3])
        self.assertIn("rug_auto_exit", payload["settings"])


class StaticAssetTests(unittest.TestCase):
    def test_pages_and_js_syntax(self):
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "panel")
        with open(os.path.join(base, "token.html"),
                  encoding="utf-8") as f:
            token_html = f.read()
        self.assertIn("MEMEIFY_TOKEN_PAGE", token_html)
        self.assertIn('id="radar-box"', token_html)
        with open(os.path.join(base, "chart.html"), encoding="utf-8") as f:
            chart_html = f.read()
        self.assertIn('id="ind-row"', chart_html)
        self.assertIn('id="mode-limit"', chart_html)
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")
        for name in ("chart.js", "dashboard.js"):
            proc = subprocess.run(
                [node, "--check", os.path.join(base, "static", name)],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
