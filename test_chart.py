"""Memeify chart-page tests — run with: python3 test_chart.py

Covers the /api/chart backend in panel/panel.py with fake upstream
clients (no network, no state writes): OHLCV parsing, the ~30s
GeckoTerminal cache + 429 handling, token meta, radar lookup and the
chart_payload status codes.
"""

import os
import sys
import unittest
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "panel"))

import panel  # noqa: E402

MINT = "CsM7CnSdYpwxZd3AZgd4jz9kUjTtiG7WBfh86s42pump"
POOL = "6Pn2pzYnkNC4d3J4uMbfyYN8KAHDgzZUANeK9ckeBtLJ"


def gt_payload(rows):
    return {"data": {"attributes": {"ohlcv_list": rows}}}


SAMPLE_ROWS = [  # newest first, like GeckoTerminal
    [1797001200, 1.0e-05, 1.2e-05, 9.0e-06, 1.1e-05, 428.5],
    [1797000900, 5.0e-06, 1.2e-05, 4.0e-06, 1.0e-05, 9539.9],
    [1797000600, 3.0e-06, 5.0e-06, 3.2e-06, 5.0e-06, 4082.6],
]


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


class ParseOhlcvTests(unittest.TestCase):
    def test_sorts_oldest_first(self):
        candles = panel.parse_ohlcv(gt_payload(SAMPLE_ROWS))
        self.assertEqual([c["t"] for c in candles],
                         [1797000600, 1797000900, 1797001200])
        self.assertEqual(candles[-1]["c"], 1.1e-05)
        self.assertEqual(candles[0]["v"], 4082.6)

    def test_drops_malformed_and_dedupes(self):
        rows = SAMPLE_ROWS + [
            [1797001200, 2e-05, 2e-05, 2e-05, 2e-05, 1.0],  # dupe ts, wins
            ["bad", 1, 1, 1, 1, 1],
            [1797001500, 1, 1, 1, 0, 1],      # zero close dropped
            [0, 1, 1, 1, 1, 1],               # zero ts dropped
            [1797001800, 1, 1],                # short row dropped
        ]
        candles = panel.parse_ohlcv(gt_payload(rows))
        self.assertEqual(len(candles), 3)
        self.assertEqual(candles[-1]["c"], 2e-05)

    def test_empty_payload(self):
        self.assertEqual(panel.parse_ohlcv(None), [])
        self.assertEqual(panel.parse_ohlcv({}), [])


class FetchCandlesTests(unittest.TestCase):
    def setUp(self):
        panel._chart_cache.clear()

    def test_cache_hit_skips_upstream(self):
        calls = []

        def fake_fetch(url, timeout):
            calls.append(url)
            return gt_payload(SAMPLE_ROWS)

        c1, err1 = panel.fetch_candles(POOL, "5m", fetch_json=fake_fetch,
                                       now=1000.0)
        c2, err2 = panel.fetch_candles(POOL, "5m", fetch_json=fake_fetch,
                                       now=1010.0)  # within 30s TTL
        self.assertIsNone(err1)
        self.assertIsNone(err2)
        self.assertEqual(c1, c2)
        self.assertEqual(len(calls), 1)
        self.assertIn("/ohlcv/minute?aggregate=5", calls[0])

    def test_429_serves_stale_cache(self):
        panel.fetch_candles(POOL, "1h",
                            fetch_json=lambda u, t: gt_payload(SAMPLE_ROWS),
                            now=1000.0)

        def limited(url, timeout):
            raise urllib.error.HTTPError(url, 429, "Too Many", None, None)

        candles, err = panel.fetch_candles(POOL, "1h", fetch_json=limited,
                                           now=2000.0)  # cache expired
        self.assertIsNone(err)
        self.assertEqual(len(candles), 3)

    def test_429_without_cache_is_rate_limited(self):
        def limited(url, timeout):
            raise urllib.error.HTTPError(url, 429, "Too Many", None, None)

        candles, err = panel.fetch_candles(POOL, "1d", fetch_json=limited,
                                           now=1000.0)
        self.assertIsNone(candles)
        self.assertEqual(err, "rate_limited")

    def test_upstream_error(self):
        def boom(url, timeout):
            raise OSError("network down")

        candles, err = panel.fetch_candles(POOL, "15m", fetch_json=boom,
                                           now=1000.0)
        self.assertIsNone(candles)
        self.assertEqual(err, "upstream")


class MetaAndRadarTests(unittest.TestCase):
    def test_chart_meta(self):
        meta = panel.chart_meta(sample_pair(), MINT)
        self.assertEqual(meta["symbol"], "PO")
        self.assertEqual(meta["pool"], POOL)
        self.assertAlmostEqual(meta["price_usd"], 0.00002839)
        self.assertEqual(meta["change_h24"], 42.0)
        self.assertEqual(meta["liquidity_usd"], 9876.0)
        self.assertEqual(meta["buys_h24"], 120)
        self.assertEqual(meta["sells_h24"], 80)

    def test_chart_meta_missing_fields(self):
        meta = panel.chart_meta({}, MINT)
        self.assertEqual(meta["symbol"], "?")
        self.assertIsNone(meta["price_usd"])
        self.assertIsNone(meta["buys_h24"])

    def test_lookup_radar(self):
        state = {
            "recent_scores": [{"mint": MINT, "score": 83}],
            "recent_alerts": [{"mint": MINT, "radar_score": 87}],
        }
        self.assertEqual(panel.lookup_radar(state, MINT), 83)
        state["recent_scores"] = []
        self.assertEqual(panel.lookup_radar(state, MINT), 87)
        self.assertIsNone(panel.lookup_radar(state, "OtherMint"))
        self.assertIsNone(panel.lookup_radar({}, MINT))


class ChartPayloadTests(unittest.TestCase):
    def setUp(self):
        panel._chart_cache.clear()
        self.cfg = {}
        self.state = {"recent_scores": [{"mint": MINT, "score": 83}]}

    def test_invalid_mint_and_tf(self):
        code, payload = panel.chart_payload(self.cfg, self.state, "nope!", "15m")
        self.assertEqual((code, payload["error"]), (400, "invalid_mint"))
        code, payload = panel.chart_payload(self.cfg, self.state, MINT, "3d")
        self.assertEqual((code, payload["error"]), (400, "invalid_tf"))

    def test_no_pair(self):
        code, payload = panel.chart_payload(
            self.cfg, self.state, MINT, "15m", client=FakeClient(pairs=[]))
        self.assertEqual((code, payload["error"]), (404, "no_pair"))

    def test_dexscreener_down(self):
        code, payload = panel.chart_payload(
            self.cfg, self.state, MINT, "15m", client=FakeClient(boom=True))
        self.assertEqual((code, payload["error"]), (502, "upstream"))

    def test_success(self):
        code, payload = panel.chart_payload(
            self.cfg, self.state, MINT, "15m", client=FakeClient(),
            fetch_json=lambda u, t: gt_payload(SAMPLE_ROWS))
        self.assertEqual(code, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["tf"], "15m")
        self.assertEqual(payload["meta"]["symbol"], "PO")
        self.assertEqual(payload["meta"]["radar_score"], 83)
        self.assertEqual(len(payload["candles"]), 3)
        self.assertEqual(payload["candles"][0]["t"], 1797000600)


if __name__ == "__main__":
    unittest.main(verbosity=2)
