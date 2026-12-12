"""Coin logo icons: bundled files + panel wiring (no emoji dots)."""
import os
import unittest

import majors

ROOT = os.path.dirname(os.path.abspath(__file__))
COINS = os.path.join(ROOT, "panel", "static", "coins")


class TestCoinIcons(unittest.TestCase):
    def test_every_major_has_bundled_png(self):
        for sym in majors.SYMBOLS:
            path = os.path.join(COINS, sym.lower() + ".png")
            self.assertTrue(os.path.isfile(path), sym)
            with open(path, "rb") as f:
                self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n", sym)
            self.assertGreater(os.path.getsize(path), 500, sym)

    def test_generic_placeholder_exists(self):
        path = os.path.join(COINS, "generic.png")
        self.assertTrue(os.path.isfile(path))

    def test_dashboard_uses_real_icons_not_dots(self):
        js = open(os.path.join(ROOT, "panel", "static",
                               "dashboard.js")).read()
        self.assertIn("/static/coins/", js)
        self.assertIn("MAJOR:", js)
        self.assertNotIn("🟢", js)
        self.assertNotIn("🔴", js)

    def test_chart_picker_and_token_icon(self):
        js = open(os.path.join(ROOT, "panel", "static",
                               "chart.js")).read()
        self.assertIn("/static/coins/generic.png", js)
        self.assertIn("MAJOR:", js)

    def test_panel_serves_coin_icons(self):
        src = open(os.path.join(ROOT, "panel", "panel.py")).read()
        self.assertIn("/static/coins/", src)
        self.assertIn("image/png", src)


if __name__ == "__main__":
    unittest.main()
