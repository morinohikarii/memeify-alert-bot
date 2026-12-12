"""AI analysis tests — mocked LLM, no network, no real key."""

import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ai_analysis
import bot_signals
import indicators

NOW = 1797000000  # fixed epoch for rate-limit/cache tests


def candles(closes):
    return [{"t": 1700000000 + i * 900, "o": c, "h": c * 1.01,
             "l": c * 0.99, "c": c, "v": 100.0}
            for i, c in enumerate(closes)]


UP = candles([100 + i * 0.8 + math.sin(i / 3) * 2 for i in range(120)])


def snapshot(symbol="BTC", coin="MAJOR:BTC", mode="majors"):
    result = indicators.analyze(UP, symbol)
    return ai_analysis.build_snapshot(
        symbol, coin, mode, result, UP, change24h_pct=3.5,
        volume_usd=1234567, radar_score=72 if mode != "majors" else None,
        liquidity_usd=50000 if mode != "majors" else None)


class KeyDir(unittest.TestCase):
    def setUp(self):
        ai_analysis.clear_cache()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = self.tmp.name

    def write_key(self, name="ai_key.txt", value="test-key-not-real"):
        path = os.path.join(self.dir, name)
        with open(path, "w") as f:
            f.write(value + "\n")
        os.chmod(path, 0o600)
        return path


class TestSnapshotPrompt(KeyDir):
    def test_snapshot_fields(self):
        snap = snapshot()
        for field in ("price_usd", "change_24h_pct", "rsi_14",
                      "macd_direction", "trend_ema",
                      "bollinger_position_0_lower_1_upper",
                      "support_levels", "resistance_levels",
                      "volume_24h_usd"):
            self.assertIn(field, snap)
        self.assertNotIn("rug_radar_score_0_100", snap)
        meme = snapshot("DOG", "Mint111", mode="meme")
        self.assertEqual(meme["rug_radar_score_0_100"], 72)
        self.assertEqual(meme["liquidity_usd"], 50000)

    def test_prompt_language_and_guardrails(self):
        for lang, name in (("fa", "Persian"), ("en", "English"),
                           ("ru", "Russian"), ("zh", "Chinese")):
            system, user = ai_analysis.build_prompt(snapshot(), lang)
            self.assertIn(name, user)
            self.assertIn("never give financial advice", system)
            self.assertIn('"symbol": "BTC"', user)
        _s, user = ai_analysis.build_prompt(
            snapshot("DOG", "Mint111", mode="meme"), "en")
        self.assertIn("rug", user)


class TestMissingKey(KeyDir):
    def test_no_key_coming_soon_all_langs_no_quota(self):
        for lang in ("fa", "en", "ru", "zh"):
            state = {}
            status, text = ai_analysis.analyze_with_ai(
                {}, state, 42, snapshot(), lang, base_dir=self.dir,
                now=NOW)
            self.assertEqual(status, "missing_key")
            self.assertTrue(text)
            self.assertEqual(ai_analysis.usage_count(state, 42, NOW), 0)
        self.assertIn("به‌زودی", ai_analysis.at("fa", "ai_coming_soon"))

    def test_placeholder_key_counts_as_missing(self):
        self.write_key(value="PASTE_YOUR_GEMINI_API_KEY_HERE")
        self.assertFalse(ai_analysis.has_key({}, self.dir))

    def test_picker_and_payload_without_key(self):
        cfg = {"mode": "majors"}
        text, markup = bot_signals.ai_picker(cfg, {}, 42, "fa",
                                             base_dir=self.dir)
        self.assertIn("به‌زودی", text)
        self.assertTrue(markup["inline_keyboard"])
        text = bot_signals.ai_payload(cfg, {}, 42, "BTC", "en",
                                      base_dir=self.dir)
        self.assertIn("coming soon", text)


class TestMockedLlm(KeyDir):
    def gemini_post(self, calls):
        def post(url, headers, payload, timeout):
            calls.append((url, headers, payload, timeout))
            return {"candidates": [{"content": {"parts": [
                {"text": "Bias: cautiously bullish. "},
                {"text": "Watch support."}]}}]}
        return post

    def test_gemini_success(self):
        self.write_key()
        calls, state = [], {}
        status, text = ai_analysis.analyze_with_ai(
            {}, state, 42, snapshot(), "en", base_dir=self.dir,
            http_post=self.gemini_post(calls), now=NOW)
        self.assertEqual(status, "ok")
        self.assertIn("cautiously bullish", text)
        self.assertIn("virtual money", text)  # disclaimer appended
        self.assertIn("4 of 5", text)
        self.assertEqual(ai_analysis.usage_count(state, 42, NOW), 1)
        url, headers, payload, timeout = calls[0]
        self.assertIn("gemini-2.0-flash:generateContent", url)
        self.assertEqual(headers["x-goog-api-key"], "test-key-not-real")
        self.assertEqual(timeout, 30)
        self.assertNotIn("test-key-not-real", str(payload))

    def test_openai_compatible_provider(self):
        self.write_key("oai_key.txt")
        cfg = {"ai": {"provider": "openai",
                      "base_url": "https://example.invalid/v1",
                      "model": "some-model", "key_file": "oai_key.txt"}}
        calls = []

        def post(url, headers, payload, timeout):
            calls.append((url, headers, payload))
            return {"choices": [{"message": {"content": "Neutral."}}]}

        status, text = ai_analysis.analyze_with_ai(
            cfg, {}, 42, snapshot(), "en", base_dir=self.dir,
            http_post=post, now=NOW)
        self.assertEqual(status, "ok")
        self.assertIn("Neutral.", text)
        url, headers, payload = calls[0]
        self.assertEqual(url, "https://example.invalid/v1/chat/completions")
        self.assertEqual(headers["Authorization"], "Bearer test-key-not-real")
        self.assertEqual(payload["model"], "some-model")

    def test_fallback_used_on_primary_error(self):
        self.write_key()
        self.write_key("fallback_key.txt", "fallback-key")
        cfg = {"ai": {"fallback": {
            "provider": "openai", "base_url": "https://fb.invalid/v1",
            "model": "fb-model", "key_file": "fallback_key.txt"}}}
        seen = []

        def post(url, headers, payload, timeout):
            seen.append(url)
            if "generativelanguage" in url:
                raise ai_analysis.AiError("api", "http 500")
            return {"choices": [{"message": {"content": "Fallback ok."}}]}

        status, text = ai_analysis.analyze_with_ai(
            cfg, {}, 42, snapshot(), "en", base_dir=self.dir,
            http_post=post, now=NOW)
        self.assertEqual(status, "ok")
        self.assertIn("Fallback ok.", text)
        self.assertEqual(len(seen), 2)

    def test_api_error_localized_and_quota_refunded(self):
        self.write_key()

        def post(url, headers, payload, timeout):
            raise ai_analysis.AiError("api", "http 429")

        for lang in ("fa", "en", "ru", "zh"):
            state = {}
            status, text = ai_analysis.analyze_with_ai(
                {}, state, 42, snapshot(), lang, base_dir=self.dir,
                http_post=post, now=NOW)
            self.assertEqual(status, "error")
            self.assertEqual(text, ai_analysis.at(lang, "ai_error"))
            self.assertEqual(ai_analysis.usage_count(state, 42, NOW), 0)

    def test_rate_limit_five_per_day(self):
        self.write_key()
        calls, state = [], {}
        for i in range(5):
            status, _text = ai_analysis.analyze_with_ai(
                {}, state, 42, snapshot(f"C{i}", f"MAJOR:C{i}"), "en",
                base_dir=self.dir, http_post=self.gemini_post(calls),
                now=NOW)
            self.assertEqual(status, "ok")
        status, text = ai_analysis.analyze_with_ai(
            {}, state, 42, snapshot("C9", "MAJOR:C9"), "en",
            base_dir=self.dir, http_post=self.gemini_post(calls), now=NOW)
        self.assertEqual(status, "rate_limit")
        self.assertIn("5", text)
        self.assertEqual(len(calls), 5)  # 6th never reached the API
        # another user and the next day are unaffected
        status, _ = ai_analysis.analyze_with_ai(
            {}, state, 43, snapshot("C9", "MAJOR:C9"), "en",
            base_dir=self.dir, http_post=self.gemini_post(calls), now=NOW)
        self.assertEqual(status, "ok")

    def test_cache_15min_free_and_per_language(self):
        self.write_key()
        calls, state = [], {}
        post = self.gemini_post(calls)
        status, _ = ai_analysis.analyze_with_ai(
            {}, state, 42, snapshot(), "en", base_dir=self.dir,
            http_post=post, now=NOW)
        self.assertEqual(status, "ok")
        status, text = ai_analysis.analyze_with_ai(
            {}, state, 42, snapshot(), "en", base_dir=self.dir,
            http_post=post, now=NOW + 14 * 60)
        self.assertEqual(status, "cached")
        self.assertIn("cache", text)
        self.assertEqual(len(calls), 1)
        self.assertEqual(ai_analysis.usage_count(state, 42, NOW), 1)
        # different language = different cache entry, real call
        status, _ = ai_analysis.analyze_with_ai(
            {}, state, 42, snapshot(), "fa", base_dir=self.dir,
            http_post=post, now=NOW + 60)
        self.assertEqual(status, "ok")
        self.assertEqual(len(calls), 2)
        # after 15 minutes the English entry expires
        status, _ = ai_analysis.analyze_with_ai(
            {}, state, 42, snapshot(), "en", base_dir=self.dir,
            http_post=post, now=NOW + 16 * 60)
        self.assertEqual(status, "ok")
        self.assertEqual(len(calls), 3)


class TestBotFlow(KeyDir):
    def test_picker_with_key_and_payload_mocked(self):
        self.write_key()
        cfg = {"mode": "majors"}
        text, markup = bot_signals.ai_picker(cfg, {}, 42, "fa",
                                             base_dir=self.dir)
        cbs = [b.get("callback_data") for row in markup["inline_keyboard"]
               for b in row]
        self.assertIn("aiana:MAJOR:BTC", cbs)
        calls = []

        def post(url, headers, payload, timeout):
            calls.append(url)
            return {"candidates": [{"content": {"parts": [
                {"text": "تحلیل نمونه"}]}}]}

        state = {}
        text = bot_signals.ai_payload(
            cfg, state, 42, "BTC", "fa",
            candle_fn=lambda c, m, tf: UP,
            extras_fn=lambda c, s, m: (2.0, 999, None, None),
            llm_post=post, base_dir=self.dir, now=NOW)
        self.assertIn("تحلیل نمونه", text)
        self.assertIn("مجازی", text)
        self.assertEqual(ai_analysis.usage_count(state, 42, NOW), 1)

    def test_resolve_coin_arg(self):
        self.assertEqual(
            bot_signals.resolve_coin_arg({"mode": "majors"}, {}, "btc"),
            "MAJOR:BTC")
        state = {"recent_alerts": [{"mint": "MintABC", "symbol": "DOG"}]}
        self.assertEqual(
            bot_signals.resolve_coin_arg({"mode": "meme"}, state, "dog"),
            "MintABC")
        self.assertEqual(
            bot_signals.resolve_coin_arg({"mode": "meme"}, state, "MintXYZ"),
            "MintXYZ")

    def test_main_keyboard_has_ai_button_both_modes(self):
        import bot as botmod
        for mode in ("meme", "majors"):
            kb = botmod.main_keyboard(True, "fa", mode=mode)
            buttons = [b for row in kb["inline_keyboard"] for b in row]
            ai = [b for b in buttons
                  if b.get("callback_data") == "aianalysis"]
            self.assertEqual(len(ai), 1, mode)
            self.assertIn("تحلیل هوش مصنوعی", ai[0]["text"])
            self.assertEqual(ai[0].get("style"), "primary")


if __name__ == "__main__":
    unittest.main()
