"""Mode-aware chart/token page tests (Coinify majors vs Memeify memes).

Backend: majors meta carries real Binance 24h stats + icon, no radar.
Frontend (static checks): Coin Chart wording/tab/stats for MAJOR:*,
meme wording kept, radar section hidden for majors, header icon.
No network: majors fetchers are monkeypatched.
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "panel"))

import panel  # noqa: E402

TICK = {"price": 47455.3, "change24h_pct": 1.9, "volume_usd": 2.5e10,
        "high24h": 48298.7, "low24h": 46100.0}
CANDLES = [{"t": 1797001200, "o": 1.0, "h": 2.0, "l": 0.5, "c": 1.5,
            "v": 10.0}]


class MajorsMetaTests(unittest.TestCase):
    def setUp(self):
        self._tick = panel.majors.fetch_tickers
        self._cand = panel.majors.fetch_candles
        panel.majors.fetch_tickers = lambda fetch=None: {"BTC": dict(TICK)}
        panel.majors.fetch_candles = lambda sym, tf="15m", **kw: list(CANDLES)

    def tearDown(self):
        panel.majors.fetch_tickers = self._tick
        panel.majors.fetch_candles = self._cand

    def test_chart_payload_major_stats(self):
        code, payload = panel.chart_payload({}, {}, "MAJOR:BTC", "15m")
        self.assertEqual(code, 200)
        m = payload["meta"]
        self.assertTrue(m["is_major"])
        self.assertEqual(m["chain"], "majors")
        self.assertEqual(m["change_h24"], 1.9)
        self.assertEqual(m["volume_h24_usd"], 2.5e10)
        self.assertEqual(m["high_h24"], 48298.7)
        self.assertEqual(m["low_h24"], 46100.0)
        self.assertEqual(m["icon_url"], "/static/coins/btc.png")
        self.assertIsNone(m["radar_score"])
        for absent in ("liquidity_usd", "buys_h24", "sells_h24",
                       "market_cap_usd"):
            self.assertNotIn(absent, m)

    def test_token_payload_major_no_radar(self):
        code, payload = panel.token_payload({}, {}, "MAJOR:BTC")
        self.assertEqual(code, 200)
        self.assertIsNone(payload["radar"])
        self.assertEqual(payload["meta"]["symbol"], "BTC")
        self.assertEqual(payload["meta"]["volume_h24_usd"], 2.5e10)
        self.assertFalse(payload["authenticated"])
        self.assertIsNone(payload["my_trades"])

    def test_fetch_tickers_high_low(self):
        import majors
        majors._cache.clear()
        rows = [{"symbol": "BTCUSDT", "lastPrice": "100",
                 "priceChangePercent": "2.5", "quoteVolume": "12345",
                 "highPrice": "110", "lowPrice": "90"}]
        out = self._tick(fetch=lambda url: rows)
        self.assertEqual(out["BTC"]["high24h"], 110.0)
        self.assertEqual(out["BTC"]["low24h"], 90.0)
        majors._cache.clear()


class FrontendModeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = open(os.path.join(ROOT, "panel", "static",
                                   "chart.js")).read()
        cls.chart_html = open(os.path.join(ROOT, "panel",
                                           "chart.html")).read()
        cls.dash = open(os.path.join(ROOT, "panel", "static",
                                     "dashboard.js")).read()

    def test_coin_wording_four_langs(self):
        for needle in ('"Coin Chart"', '"📈 Coins"', "نمودار کوین‌ها",
                       "График монет", "币种图表", "page_sub_coin",
                       "tab_coins", "title_coin"):
            self.assertIn(needle, self.js)
        # meme wording kept
        self.assertIn('"Meme Chart"', self.js)
        self.assertIn('"📈 Memes"', self.js)

    def test_major_stats_rows_no_question_marks(self):
        self.assertIn('t("change24")', self.js)
        self.assertIn('t("volume24")', self.js)
        self.assertIn('t("high24")', self.js)
        self.assertIn('t("low24")', self.js)
        # radar/liquidity rows only in the meme branch
        major_block = self.js.split("if (major) {", 1)[1].split(
            "} else {", 1)[0]
        self.assertNotIn("radar", major_block)
        self.assertNotIn("liquidity", major_block)
        self.assertNotIn("buys_sells", major_block)
        self.assertNotIn("unknown()", major_block)

    def test_header_icon_and_radar_hidden(self):
        self.assertIn('id="tok-icon"', self.chart_html)
        self.assertIn('radarSection.style.display = isMajor()', self.js)
        self.assertIn('"/static/coins/" + String(m.symbol).toLowerCase()',
                      self.js)

    def test_dashboard_brand_coin(self):
        self.assertIn("brand_coin", self.dash)
        self.assertIn("tagline_coin", self.dash)


if __name__ == "__main__":
    unittest.main()


class ManualCapTests(unittest.TestCase):
    def test_cap_by_mode(self):
        import paper
        self.assertEqual(paper.manual_max_usd({"mode": "majors"}), 10000.0)
        self.assertEqual(paper.manual_max_usd({}), 1000.0)
        self.assertEqual(paper.manual_max_usd(
            {"mode": "majors", "paper": {"manual_max_usd": 500}}), 500.0)

    def test_majors_full_balance_buy(self):
        import paper
        cfg = {"mode": "majors", "paper": {}}
        pf = {"balance_usd": 10000.0, "positions": [], "trades": []}
        quote = {"mint": "MAJOR:BTC", "symbol": "BTC", "name": "Bitcoin",
                 "price_usd": 50000.0, "chain": "majors"}
        pos, err = paper.manual_buy(cfg, pf, quote, 10000)
        self.assertIsNone(err)
        self.assertEqual(pos["size_usd"], 10000.0)
        pf2 = {"balance_usd": 20000.0, "positions": [], "trades": []}
        pos, err = paper.manual_buy(cfg, pf2, quote, 10001)
        self.assertIsNone(pos)
        self.assertIn("$10,000", err)

    def test_meme_cap_unchanged(self):
        import paper
        pf = {"balance_usd": 5000.0, "positions": [], "trades": []}
        quote = {"mint": "CsM7CnSdYpwxZd3AZgd4jz9kUjTtiG7WBfh86s42pump",
                 "symbol": "PO", "name": "PO", "price_usd": 0.001}
        pos, err = paper.manual_buy({"paper": {}}, pf, quote, 1001)
        self.assertIsNone(pos)
        self.assertIn("$1,000", err)

    def test_limit_order_majors_cap_and_mint(self):
        import orders
        cfg = {"mode": "majors", "paper": {}}
        pf = {"balance_usd": 10000.0, "positions": [], "trades": []}
        order, err = orders.add_limit_order(
            cfg, pf, "MAJOR:BTC", "BTC", "buy", 10000, 40000)
        self.assertIsNone(err)
        self.assertEqual(order["usd"], 10000.0)
        order, err = orders.add_limit_order(
            cfg, pf, "MAJOR:ETH", "ETH", "buy", 10001, 3000)
        self.assertIsNone(order)
        self.assertIn("$10,000", err)

    def test_majors_max_open_default(self):
        import paper
        eng = paper.PaperEngine({"mode": "majors", "paper": {}},
                                {"balance_usd": 0, "positions": []})
        self.assertEqual(eng.max_open, 5)
        eng = paper.PaperEngine({"paper": {}},
                                {"balance_usd": 0, "positions": []})
        self.assertEqual(eng.max_open, 3)
