"""Indicator pack + signal builder + analysis + card tests."""

import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import analysis_card
import bot_signals
import indicators
import signal_rules


def candles(closes, vol=100.0):
    return [{"t": 1700000000 + i * 900, "o": c, "h": c * 1.01,
             "l": c * 0.99, "c": c, "v": vol}
            for i, c in enumerate(closes)]


UP = [100 + i * 0.8 + math.sin(i / 3) * 2 for i in range(120)]
DOWN = [200 - i * 0.8 + math.sin(i / 3) * 2 for i in range(120)]


class TestIndicatorMath(unittest.TestCase):
    def test_sma_ema_known(self):
        self.assertEqual(indicators.sma_series([1, 2, 3, 4], 2),
                         [None, 1.5, 2.5, 3.5])
        ema = indicators.ema_series([10.0] * 30, 9)
        self.assertAlmostEqual(ema[-1], 10.0)
        rising = indicators.ema_series([float(i) for i in range(50)], 9)
        self.assertLess(rising[-1], 49)
        self.assertGreater(rising[-1], rising[-10])

    def test_rsi_extremes(self):
        up = indicators.rsi_series(candles([100 + i for i in range(40)]))
        self.assertEqual(up[-1], 100.0)
        down = indicators.rsi_series(candles([200 - i for i in range(40)]))
        self.assertLess(down[-1], 5)

    def test_macd_histogram_sign(self):
        m = indicators.macd_series(candles(UP))
        self.assertIsNotNone(m["hist"][-1])
        flat = indicators.macd_series(candles([100.0] * 60))
        self.assertAlmostEqual(flat["macd"][-1], 0.0, places=6)

    def test_bollinger_bands_order(self):
        bb = indicators.bollinger_series(candles(UP))
        self.assertLess(bb["lower"][-1], bb["mid"][-1])
        self.assertLess(bb["mid"][-1], bb["upper"][-1])
        flat = indicators.bollinger_series(candles([50.0] * 30))
        self.assertAlmostEqual(flat["upper"][-1], 50.0)

    def test_stochastic_range(self):
        st = indicators.stochastic_series(candles(UP))
        self.assertTrue(0 <= st["k"][-1] <= 100)
        self.assertTrue(0 <= st["d"][-1] <= 100)

    def test_vwap_flat(self):
        v = indicators.vwap_series(candles([100.0] * 10))
        self.assertAlmostEqual(v[-1], 100.0, places=4)

    def test_support_resistance(self):
        closes = [100 + 10 * math.sin(i / 5) for i in range(120)]
        sr = indicators.support_resistance(candles(closes))
        price = closes[-1]
        self.assertTrue(all(p < price for p in sr["support"]))
        self.assertTrue(all(p > price for p in sr["resistance"]))

    def test_patterns(self):
        cs = candles([100.0] * 40)
        cs.append({"t": 1, "o": 100, "h": 100.6, "l": 90, "c": 100.5,
                   "v": 100})  # hammer: long lower wick
        kinds = [p["kind"] for p in indicators.detect_patterns(cs)]
        self.assertIn("hammer", kinds)
        cs2 = candles([100.0] * 40)
        cs2.append({"t": 1, "o": 105, "h": 106, "l": 99, "c": 100,
                    "v": 100})
        cs2.append({"t": 2, "o": 99, "h": 107, "l": 98, "c": 106,
                    "v": 100})  # bullish engulfing
        kinds2 = [p["kind"] for p in indicators.detect_patterns(cs2)]
        self.assertIn("bullish_engulfing", kinds2)

    def test_divergence_none_on_flat(self):
        self.assertIsNone(indicators.rsi_divergence(candles([100.0] * 60)))


class TestAnalysis(unittest.TestCase):
    def test_uptrend_bias_and_text_all_langs(self):
        a = indicators.analyze(candles(UP), "BTC")
        self.assertTrue(a["ok"])
        self.assertIn(a["trend"], ("up", "up_strong"))
        self.assertIn(a["bias"], ("bullish", "neutral"))
        for lang in indicators.LANGS:
            text = indicators.format_analysis(a, lang, "15m")
            self.assertIn("BTC", text)
            self.assertTrue(len(text) > 80)

    def test_downtrend(self):
        a = indicators.analyze(candles(DOWN), "ETH")
        self.assertIn(a["trend"], ("down", "down_strong"))

    def test_not_enough_data(self):
        a = indicators.analyze(candles([1, 2, 3]), "X")
        self.assertFalse(a["ok"])
        self.assertIn("کافی", indicators.format_analysis(a, "fa"))

    def test_combo_confidence_bounds(self):
        combo = indicators.combo_signal(candles(UP))
        self.assertTrue(0 <= combo["confidence"] <= 95)

    def test_card_png(self):
        cs = candles(UP)
        a = indicators.analyze(cs, "BTC")
        png = analysis_card.render_analysis_card(a, cs, "15m")
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertGreater(len(png), 3000)

    def test_text_parity(self):
        keys = set(indicators.TEXT["fa"])
        for lang in indicators.LANGS:
            self.assertEqual(set(indicators.TEXT[lang]), keys, lang)


class TestConditionsAndBacktest(unittest.TestCase):
    def test_rsi_condition(self):
        cs = candles([200 - i for i in range(60)])
        self.assertTrue(indicators.condition_at(
            cs, {"type": "rsi_below", "value": 30}))
        self.assertFalse(indicators.condition_at(
            cs, {"type": "rsi_above", "value": 70}))

    def test_cross_and_volume(self):
        cs = candles(UP)
        cs[-1] = dict(cs[-1], v=1000.0)
        self.assertTrue(indicators.condition_at(
            cs, {"type": "volume_spike", "value": 2.0}))
        self.assertTrue(indicators.condition_at(
            cs, {"type": "price_above_ema", "value": 21}))

    def test_backtest_runs_and_bounds(self):
        # oscillating series so RSI oversold entries actually occur
        closes = [100 + 15 * math.sin(i / 6) for i in range(300)]
        result = indicators.backtest(
            candles(closes),
            [{"type": "rsi_below", "value": 35}], "and",
            sl_pct=-8, tp_pct=20)
        self.assertGreaterEqual(result["trades"], 1)
        self.assertTrue(0 <= result["win_rate_pct"] <= 100)
        self.assertGreaterEqual(result["max_drawdown_pct"], 0)
        self.assertTrue(result["equity"])
        text = indicators.format_backtest(result, "BTC",
                                          "rsi_oversold_buy", "fa")
        self.assertIn("بک‌تست", text)


class TestSignalRules(unittest.TestCase):
    def test_crud_and_cap(self):
        pf = {}
        rule, err = signal_rules.add_rule(pf, {
            "mint": "MAJOR:BTC", "symbol": "BTC", "tf": "15m",
            "conditions": [{"type": "rsi_below", "value": 30}],
            "action": "buy", "usd": 50, "preset": "rsi_oversold_buy"})
        self.assertIsNone(err)
        self.assertEqual(len(signal_rules.list_rules(pf)), 1)
        self.assertFalse(signal_rules.toggle_rule(pf, rule["id"]))
        self.assertTrue(signal_rules.toggle_rule(pf, rule["id"]))
        self.assertTrue(signal_rules.delete_rule(pf, rule["id"]))
        bad, err = signal_rules.add_rule(pf, {
            "mint": "MAJOR:BTC",
            "conditions": [{"type": "nope"}], "action": "alert"})
        self.assertIsNone(bad)
        self.assertEqual(err, "invalid_condition")
        for _ in range(signal_rules.MAX_RULES):
            signal_rules.add_rule(pf, {
                "mint": "MAJOR:ETH",
                "conditions": [{"type": "macd_cross_up"}],
                "action": "alert"})
        _r, err = signal_rules.add_rule(pf, {
            "mint": "MAJOR:ETH",
            "conditions": [{"type": "macd_cross_up"}], "action": "alert"})
        self.assertEqual(err, "max_rules")

    def test_engine_edge_and_cooldown(self):
        pf = {}
        signal_rules.add_rule(pf, {
            "mint": "MAJOR:BTC", "symbol": "BTC",
            "conditions": [{"type": "rsi_below", "value": 30}],
            "action": "alert"})
        state = {"users": {"42": pf}}
        down = candles([200 - i for i in range(60)])
        events = signal_rules.check_rules(
            state, lambda m, tf: down, now=100000)
        self.assertEqual(len(events), 1)
        # still true -> no repeat (edge + cooldown)
        events2 = signal_rules.check_rules(
            state, lambda m, tf: down, now=100100)
        self.assertEqual(len(events2), 0)


class TestBotSignalsUI(unittest.TestCase):
    CFG = {"mode": "majors"}

    def test_picker_and_screens(self):
        state = {"users": {}}
        text, markup = bot_signals.analysis_picker(
            self.CFG, state, 42, "fa")
        flat = [b for row in markup["inline_keyboard"] for b in row]
        self.assertTrue(any(b["callback_data"] == "ana:MAJOR:BTC"
                            for b in flat))
        text, markup = bot_signals.signals_screen(
            self.CFG, state, 42, "fa")
        self.assertIn("سیگنال‌ساز", text)

    def test_preset_flow_creates_rule(self):
        state = {"users": {}}
        bot_signals.handle_callback(
            self.CFG, state, 42, "sig:coin:MAJOR:BTC", "fa")
        bot_signals.handle_callback(
            self.CFG, state, 42, "sig:preset:rsi_oversold_buy", "fa")
        res = bot_signals.handle_callback(
            self.CFG, state, 42, "sig:action:alert", "fa")
        self.assertIn("قانون ساخته شد", res[0])
        pf = state["users"]["42"]
        self.assertEqual(len(signal_rules.list_rules(pf)), 1)

    def test_analysis_payload_photo(self):
        state = {"users": {}}
        png, text = bot_signals.analysis_payload(
            self.CFG, state, "MAJOR:BTC", "fa",
            candle_fn=lambda cfg, mint, tf: candles(UP))
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertIn("تحلیل", text)


if __name__ == "__main__":
    unittest.main()
