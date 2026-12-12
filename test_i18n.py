"""Tests for Memeify bot i18n (fa/en/ru/zh). Pure/in-memory only."""

import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bot as botmod  # noqa: E402
import i18n  # noqa: E402
import paper as papermod  # noqa: E402
import rug_radar  # noqa: E402
import smart_money  # noqa: E402
from storage import default_state, load_config  # noqa: E402


class TestLanguagePreference(unittest.TestCase):
    def test_detect_prefixes_and_fallback(self):
        self.assertEqual(i18n.detect_language("fa-IR"), "fa")
        self.assertEqual(i18n.detect_language("en-US"), "en")
        self.assertEqual(i18n.detect_language("ru"), "ru")
        self.assertEqual(i18n.detect_language("zh-Hans"), "zh")
        self.assertEqual(i18n.detect_language("de-DE"), "fa")
        self.assertEqual(i18n.detect_language(None), "fa")

    def test_first_contact_persists_and_explicit_choice_wins(self):
        state = default_state()
        self.assertEqual(i18n.get_user_language(state, 123, "ru-RU"), "ru")
        self.assertEqual(state["user_lang"], {"123": "ru"})
        # A later Telegram language code must not override the choice.
        self.assertEqual(i18n.get_user_language(state, 123, "en-US"), "ru")
        self.assertEqual(i18n.set_user_language(state, 123, "zh"), "zh")
        self.assertEqual(i18n.get_user_language(state, 123, "fa"), "zh")

    def test_language_map_does_not_touch_portfolios(self):
        state = default_state()
        state["users"]["123"] = {
            "balance_usd": 118.09,
            "positions": [{"mint": "M", "symbol": "ABC"}],
            "trades": [{"symbol": "ABC", "pnl_usd": 1.0}],
            "topup": {"date": None, "amount_usd": 0.0},
        }
        before = copy.deepcopy(state["users"])
        i18n.get_user_language(state, 123, "en")
        i18n.set_user_language(state, 123, "ru")
        self.assertEqual(state["users"], before)

    def test_all_languages_have_same_keys(self):
        fa_keys = set(i18n.TEXT["fa"])
        for lang in ("en", "ru", "zh"):
            self.assertEqual(set(i18n.TEXT[lang]), fa_keys, lang)


class TestLocalizedBotText(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.pf = {
            "balance_usd": 100.0,
            "positions": [],
            "trades": [{
                "symbol": "ABC", "reason": "take_profit", "pnl_usd": 5.0,
                "pnl_pct": 50.0, "closed_at": "2026-12-11T00:00:00Z",
            }],
            "topup": {"date": None, "amount_usd": 0.0},
        }

    def test_start_keyboard_and_picker(self):
        self.assertIn("Memeify", botmod.start_text("en"))
        self.assertIn("/language", botmod.start_text("zh"))
        kb = botmod.main_keyboard(True, "ru")
        callbacks = [b.get("callback_data") for row in kb["inline_keyboard"]
                     for b in row]
        self.assertIn("language", callbacks)
        self.assertIn("portfolio", callbacks)  # existing callbacks unchanged
        picker = botmod.language_keyboard()
        picker_callbacks = [b["callback_data"]
                            for row in picker["inline_keyboard"] for b in row]
        self.assertEqual(picker_callbacks,
                         ["lang:fa", "lang:en", "lang:ru", "lang:zh",
                          "start_menu"])  # + back row (edit-in-place nav)

    def test_portfolio_trades_manual_filters_watch(self):
        self.assertIn("Paper portfolio",
                      botmod.portfolio_text(self.cfg, self.pf, "en"))
        self.assertIn("take profit", botmod.trades_text(self.pf, lang="en"))
        self.assertIn("止损", botmod.manual_help_text("zh"))
        self.assertIn("Активные фильтры", botmod.filters_text(self.cfg, "ru"))
        cfg = copy.deepcopy(self.cfg)
        cfg["smart_money_watchlist"] = []
        self.assertIn("观察名单为空", botmod.watch_text(cfg, "zh"))

    def test_buy_sell_topup_errors_localized(self):
        state = default_state()
        self.assertIn("mint address", botmod.cmd_buy(
            self.cfg, state, 999, ["/buy"], lang="en"))
        self.assertIn("у вас нет этой монеты", botmod.cmd_sell(
            self.cfg, state, 999, ["/sell", "ABC"], lang="ru").lower())
        self.assertIn("金额必须是数字", botmod.cmd_topup(
            self.cfg, state, 999, ["/topup", "abc"], lang="zh"))

    def test_alert_and_closed_notice_localized(self):
        pos = {"size_usd": 10.0, "entry_price": 0.001,
               "stop_loss_price": 0.00092, "take_profit_price": 0.0015}
        cand = {"name": "Test", "symbol": "ABC", "price_usd": 0.001,
                "liquidity_usd": 10000, "volume_5m_usd": 2000,
                "buys_5m": 20, "market_cap_usd": 50000,
                "radar_score": 84, "radar_band": "safe"}
        self.assertIn("relatively safe", botmod.alert_text(pos, cand, "en"))
        trade = {"symbol": "ABC", "reason": "stop_loss",
                 "pnl_usd": -0.8, "pnl_pct": -8.0}
        self.assertIn("止损", botmod.closed_text(trade, "zh"))

    def test_league_radar_and_smart_alert_localized(self):
        entries = papermod.League(self.cfg).leaderboard(default_state())
        self.assertIn("Paper-trading league",
                      papermod.format_leaderboard(entries, "en"))
        result = rug_radar.score_token(None, None)
        result.update({"name": "Test", "symbol": "ABC"})
        self.assertIn("Оценка безопасности", rug_radar.format_score(result, "ru"))
        buy = {"kind": "new", "wallet": "123456789", "name": "Test",
               "symbol": "ABC", "amount": 1000, "price_usd": 0.001,
               "liquidity_usd": 10000, "radar_score": 84,
               "radar_band": "safe", "radar_emoji": "🟢",
               "radar_reasons": []}
        self.assertIn("聪明钱提醒", smart_money.format_buy_alert(buy, "zh"))


if __name__ == "__main__":
    unittest.main()
