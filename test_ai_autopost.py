"""Tests for ai_autopost — formatting/dedupe with a mocked LLM."""
import json
import os
import tempfile
import unittest
from datetime import datetime

import ai_autopost as ap

TICKERS = {
    "BTC": {"price": 47459.0, "change24h_pct": 2.46, "volume_usd": 1e9},
    "ETH": {"price": 1458.0, "change24h_pct": 0.87, "volume_usd": 5e8},
    "SOL": {"price": 57.84, "change24h_pct": 0.47, "volume_usd": 2e8},
    "AVAX": {"price": 5.9, "change24h_pct": 5.64, "volume_usd": 1e8},
}
CLOSES = {s: [100.0 + i * 0.1 for i in range(60)]
          for s in ("BTC", "ETH", "SOL")}


class SnapshotTest(unittest.TestCase):
    def test_majors_snapshot(self):
        snap = ap.majors_snapshot(TICKERS, CLOSES)
        self.assertEqual([c["symbol"] for c in snap["coins"]],
                         ["BTC", "ETH", "SOL"])
        self.assertIn("rsi_1h", snap["coins"][0])
        self.assertEqual(snap["biggest_mover_24h"]["symbol"], "AVAX")
        self.assertEqual(snap["breadth"], {"positive_24h": 4, "tracked": 4})

    def test_meme_snapshot(self):
        snap = ap.meme_snapshot(
            [{"symbol": "CLOUT", "score": 79, "passed": False}],
            [{"symbol": "MM", "radar_score": 90, "liquidity_usd": 12040,
              "market_cap_usd": 39628}],
            {"daily": {"scanned": 103, "passed": 15}})
        self.assertEqual(snap["latest_radar_scores"][0]["symbol"], "CLOUT")
        self.assertEqual(snap["latest_alerts"][0]["radar_score"], 90)
        self.assertEqual(snap["daily"]["scanned"], 103)


class DedupeTest(unittest.TestCase):
    def test_majors_barely_moved(self):
        prev = ap.majors_snapshot(TICKERS, CLOSES)
        same = ap.majors_snapshot(
            {s: dict(t, price=t["price"] * 1.001)
             for s, t in TICKERS.items()}, CLOSES)
        moved = ap.majors_snapshot(
            {s: dict(t, price=t["price"] * 1.02)
             for s, t in TICKERS.items()}, CLOSES)
        self.assertTrue(ap.barely_moved("majors", prev, same))
        self.assertFalse(ap.barely_moved("majors", prev, moved))
        self.assertFalse(ap.barely_moved("majors", None, same))

    def test_meme_barely_moved(self):
        prev = ap.meme_snapshot([{"symbol": "A", "score": 90}], [], {})
        same = ap.meme_snapshot([{"symbol": "A", "score": 92}], [], {})
        diff = ap.meme_snapshot([{"symbol": "B", "score": 90}], [], {})
        self.assertTrue(ap.barely_moved("meme", prev, same))
        self.assertFalse(ap.barely_moved("meme", prev, diff))

    def test_near_daily_slot_tehran(self):
        nine = datetime(2026, 12, 12, 9, 15, tzinfo=ap.TEHRAN).timestamp()
        noon = datetime(2026, 12, 12, 12, 15, tzinfo=ap.TEHRAN).timestamp()
        self.assertTrue(ap.near_daily_slot(nine))
        self.assertFalse(ap.near_daily_slot(noon))


class FormatTest(unittest.TestCase):
    def test_format_post_escapes_and_disclaims(self):
        post = ap.format_post("majors", "BTC <b>up</b> & strong\n—\nBTC up")
        self.assertIn("آپدیت بازار کوین‌های اصلی", post)
        self.assertIn("&lt;b&gt;", post)
        self.assertIn("پول مجازی", post)
        self.assertIn("not a", post)

    def test_prompt_forbids_recommendations(self):
        system, user = ap.build_prompt({"market": "major coins"})
        self.assertIn("No buy/sell recommendation", system)
        self.assertIn("major coins", user)


class RunTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.dir, "data"))
        with open(os.path.join(self.dir, "config.json"), "w") as f:
            json.dump({"mode": "majors"}, f)
        with open(os.path.join(self.dir, "token.txt"), "w") as f:
            f.write("test-token-not-real")

    def _run(self, **kw):
        kw.setdefault("llm", lambda s, u: "فارسی\n—\nEnglish")
        kw.setdefault("snapshot", ap.majors_snapshot(TICKERS, CLOSES))
        kw.setdefault("poster", lambda *a: 42)
        kw.setdefault("now", datetime(2026, 12, 12, 12, 15,
                                      tzinfo=ap.TEHRAN).timestamp())
        return ap.run(self.dir, "@TestChannel", "https://t.me/x",
                      "https://panel.example", **kw)

    def test_posts_and_saves_state_then_dedupes(self):
        status, detail = self._run()
        self.assertEqual(status, "posted")
        self.assertEqual(detail, "https://t.me/TestChannel/42")
        status, _ = self._run()
        self.assertEqual(status, "skipped")
        status, _ = self._run(force=True)
        self.assertEqual(status, "posted")

    def test_skips_near_nine(self):
        status, detail = self._run(
            now=datetime(2026, 12, 12, 9, 15,
                         tzinfo=ap.TEHRAN).timestamp())
        self.assertEqual(status, "skipped")
        self.assertIn("09:00", detail)

    def test_dry_run_does_not_post(self):
        called = []
        status, post = self._run(
            dry_run=True, poster=lambda *a: called.append(a) or 1)
        self.assertEqual(status, "dry-run")
        self.assertIn("English", post)
        self.assertEqual(called, [])


if __name__ == "__main__":
    unittest.main()
