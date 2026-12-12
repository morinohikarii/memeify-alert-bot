"""Channel panel buttons must deep-link into the bot mini-app."""
import unittest

import ai_autopost
import signal_channel


class DeepLinkTests(unittest.TestCase):
    def test_deep_link_per_bot(self):
        for user in ("ExampleBot", "ExampleMemeBot",
                     "ExampleTradeBot"):
            self.assertEqual(
                signal_channel.miniapp_deep_link(f"https://t.me/{user}"),
                f"https://t.me/{user}?startapp=panel")

    def test_deep_link_rejects_bad(self):
        self.assertIsNone(signal_channel.miniapp_deep_link(None))
        self.assertIsNone(signal_channel.miniapp_deep_link("t.me/nope"))

    def test_autopost_panel_button_is_deep_link(self):
        captured = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return b'{"ok": true, "result": {"message_id": 7}}'

        import json as _json
        orig = ai_autopost.urllib.request.urlopen

        def fake(req, timeout=0):
            captured["payload"] = _json.loads(req.data.decode())
            return Resp()

        # post_to_channel uses json.load on the response object
        import io
        ai_autopost.urllib.request.urlopen = (
            lambda req, timeout=0: (captured.__setitem__(
                "payload", _json.loads(req.data.decode())),
                io.BytesIO(b'{"ok":true,"result":{"message_id":7}}'))[1])
        try:
            mid = ai_autopost.post_to_channel(
                "tok", "@ExampleChannel", "hi",
                "https://t.me/ExampleBot",
                "https://example.com/app")
        finally:
            ai_autopost.urllib.request.urlopen = orig
        self.assertEqual(mid, 7)
        rows = captured["payload"]["reply_markup"]["inline_keyboard"]
        self.assertEqual(rows[0][0]["url"],
                         "https://t.me/ExampleBot")
        self.assertEqual(rows[1][0]["url"],
                         "https://t.me/ExampleBot?startapp=panel")


if __name__ == "__main__":
    unittest.main()


class SnapshotFallbackTests(unittest.TestCase):
    def test_fresh_token_snapshot_analysis(self):
        import indicators
        r = indicators.analyze_snapshot("FRESH", {
            "price_usd": 0.001, "change_h1": 20, "change_h24": -60,
            "liquidity_usd": 3000, "radar_score": 40})
        self.assertTrue(r["ok"] and r["limited"])
        text = indicators.format_analysis(r, "fa")
        self.assertIn("داده‌ی کندلی محدود است", text)
        self.assertNotIn("کافی برای تحلیل نیست", text)

    def test_ai_payload_fallback(self):
        import bot_signals
        meta = {"price_usd": 0.002, "change_h1": 10,
                "liquidity_usd": 9000, "radar_score": 85}
        orig = bot_signals.meta_for
        bot_signals.meta_for = lambda cfg, state, mint: meta
        try:
            png, text = bot_signals.analysis_payload(
                {}, {}, "MintFresh111", "fa",
                candle_fn=lambda cfg, mint, tf: [])
        finally:
            bot_signals.meta_for = orig
        self.assertIn("محدود است", text)
        self.assertTrue(png and png.startswith(b"\x89PNG"))
