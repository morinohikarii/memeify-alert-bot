"""Integration tests for the 8 features wired into bot/panel/paper."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bot
import bot_features
import copytrade
import journal
import leaderboard as lb
import paper
import risk

CFG = {"paper": {"starting_balance_usd": 110.0, "trade_size_usd": 10.0,
                 "max_open_positions": 3, "stop_loss_pct": -8.0,
                 "take_profit_pct": 50.0, "max_hold_minutes": 60},
       "admin_user_id": 0}
BSC = "0x" + "ab" * 20
SOL = "So11111111111111111111111111111111111111112"


def fresh_state():
    return {"users": {"42": {"balance_usd": 1000.0, "positions": [],
                             "trades": []}},
            "chats": [42], "user_lang": {"42": "fa"}}


class TestScreens(unittest.TestCase):
    def test_copytrade_screen_and_toggles(self):
        state = fresh_state()
        text, kb = bot_features.copytrade_screen(CFG, state, 42, "fa")
        self.assertIn("کپی‌ترید", text)
        self.assertFalse(copytrade.peek_settings(state, 42)["enabled"])
        self.assertTrue(bot_features.handle_copytrade_callback(
            CFG, state, 42, "copy:toggle"))
        self.assertTrue(copytrade.peek_settings(state, 42)["enabled"])
        bot_features.handle_copytrade_callback(CFG, state, 42,
                                               "copy:max_usd")
        self.assertEqual(
            copytrade.peek_settings(state, 42)["max_usd_per_copy"], 20)
        bot_features.handle_copytrade_callback(CFG, state, 42,
                                               "risk:toggle")
        self.assertTrue(risk.peek_settings(state, 42)["enabled"])
        bot_features.handle_copytrade_callback(CFG, state, 42,
                                               "whale:toggle")
        text, kb = bot_features.copytrade_screen(CFG, state, 42, "en")
        self.assertIn("Copy-trading", text)

    def test_main_keyboard_has_new_buttons(self):
        kb = bot.main_keyboard(True, "fa")
        datas = [b.get("callback_data") for row in kb["inline_keyboard"]
                 for b in row]
        for expected in ("leaderboard", "copytrade", "journal"):
            self.assertIn(expected, datas)

    def test_leaderboard_screen_optin(self):
        state = fresh_state()
        lb.set_opt_in(state, 42, opt_in=True, display_name="Mori")
        text, kb = bot_features.leaderboard_screen(CFG, state, 42, "fa")
        self.assertIn("Mori", text)
        self.assertNotIn('"42"', text)

    def test_journal_prompt_and_screen(self):
        state = fresh_state()
        text, kb = bot_features.journal_prompt("ABC", SOL, "fa")
        datas = [b["callback_data"] for row in kb["inline_keyboard"]
                 for b in row]
        self.assertIn(f"jr:fomo:{SOL}", datas)
        journal.add_entry(state, 42, SOL, "ABC", "buy", reason="fomo")
        journal.attach_close_pnl(state, 42, SOL, -12.0)
        text, _kb = bot_features.journal_screen(state, 42, "fa")
        self.assertIn("ABC", text)


class TestBscPaper(unittest.TestCase):
    def test_chain_detection(self):
        self.assertEqual(paper.chain_of_address(BSC), "bsc")
        self.assertEqual(paper.chain_of_address(SOL), "solana")
        self.assertIsNone(paper.chain_of_address("nope"))

    def test_bsc_manual_buy_sell_tags(self):
        pf = {"balance_usd": 1000.0, "positions": [], "trades": []}
        quote = {"mint": BSC, "price_usd": 0.5, "name": "B", "symbol": "B",
                 "chain": "bsc", "liquidity_usd": 9000}
        pos, err = paper.manual_buy(CFG, pf, quote, 10)
        self.assertIsNone(err)
        self.assertEqual(pos["chain"], "bsc")
        trade, err = paper.manual_sell(CFG, pf, BSC, "all", 0.6)
        self.assertIsNone(err)
        self.assertEqual(trade["chain"], "bsc")
        self.assertEqual(trade["source"], "manual")
        self.assertAlmostEqual(trade["pnl_pct"], 20.0)

    def test_copy_source_propagates_to_trade(self):
        pf = {"balance_usd": 1000.0, "positions": [], "trades": []}
        quote = {"mint": SOL, "price_usd": 1.0, "name": "S",
                 "symbol": "S", "chain": "solana"}
        pos, _ = paper.manual_buy(CFG, pf, quote, 10)
        copytrade.apply_copy_tag(pos, {"wallets": ["w1", "w2"],
                                       "wallet_count": 2})
        trade, _ = paper.manual_sell(CFG, pf, SOL, 5, 0.9)
        self.assertEqual(trade["source"], "copy")
        self.assertEqual(trade["copy_wallet_count"], 2)

    def test_topup_cumulative_and_leaderboard_fairness(self):
        pf = {"balance_usd": 110.0, "positions": [], "trades": []}
        credited, err, _info = paper.topup_portfolio(pf, 100)
        self.assertEqual(credited, 100)
        self.assertEqual(pf["total_topup_usd"], 100)
        self.assertAlmostEqual(lb.portfolio_equity(pf), 110.0)


class TestPanelPayloads(unittest.TestCase):
    def test_chart_token_chain_validation(self):
        sys.path.insert(0, os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "panel"))
        import panel as panel_mod
        code, payload = panel_mod.chart_payload(CFG, {}, BSC, "15m",
                                                chain="solana")
        self.assertEqual(code, 400)
        code, payload = panel_mod.token_payload(CFG, {}, "bad")
        self.assertEqual(code, 400)


if __name__ == "__main__":
    unittest.main()
