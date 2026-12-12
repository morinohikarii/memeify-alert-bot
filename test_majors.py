import unittest
import majors
from paper import chain_of_address, fetch_live_quote, manual_buy, run_cycle

TICK = {"BTC": {"price": 50000.0, "change24h_pct": 6.0, "volume_usd": 1},
        "ETH": {"price": 2000.0, "change24h_pct": -1.0, "volume_usd": 1}}

class MajorsTest(unittest.TestCase):
    def test_mode(self):
        self.assertEqual(majors.mode_of({}), "meme")
        self.assertEqual(majors.mode_of({"mode": "majors"}), "majors")
    def test_rsi_extremes(self):
        self.assertEqual(majors.rsi(list(range(1, 40))), 100.0)
        self.assertLess(majors.rsi(list(range(40, 1, -1))), 5)
    def test_signals(self):
        closes = {"BTC": [100 + i for i in range(40)],
                  "ETH": [100.0] * 40}
        kinds = {(e["symbol"], e["kind"])
                 for e in majors.detect_signals(TICK, closes, {})}
        self.assertIn(("BTC", "big_move"), kinds)
        self.assertIn(("BTC", "rsi_overbought"), kinds)
    def test_dedupe(self):
        state = {}
        ev = [{"symbol": "BTC", "kind": "big_move"}]
        self.assertEqual(len(majors.dedupe_signals(state, ev, now=1000)), 1)
        self.assertEqual(len(majors.dedupe_signals(state, ev, now=2000)), 0)
    def test_quote_and_buy(self):
        q, err = majors.quote_for_symbol("btc", TICK)
        self.assertIsNone(err)
        self.assertEqual(q["mint"], "MAJOR:BTC")
        self.assertEqual(chain_of_address("MAJOR:BTC"), "majors")
        pf = {"balance_usd": 1000.0, "positions": [], "trades": []}
        cfg = {"mode": "majors", "paper": {"stop_loss_pct": -15,
               "take_profit_pct": 30, "max_hold_minutes": 10080,
               "max_open_positions": 5, "starting_balance_usd": 1000}}
        pos, err = manual_buy(cfg, pf, q, 50)
        self.assertIsNone(err, err)
        self.assertEqual(pos["symbol"], "BTC")
    def test_quote_blocked_in_meme_mode(self):
        _q, err = fetch_live_quote({"mode": "meme"}, "BTC")
        self.assertIsNotNone(err)
    def test_run_cycle_majors_no_scan(self):
        state = {"users": {}, "balance_usd": 1000.0, "positions": [],
                 "trades": []}
        rep = run_cycle({"mode": "majors", "paper": {}}, state, save=False)
        self.assertEqual(rep["candidates"], [])
        self.assertEqual(rep["opened"], [])
    def test_texts_all_langs(self):
        for lang in ("fa", "en", "ru", "zh"):
            self.assertTrue(majors.mt(lang, "start"))
            self.assertIn("BTC", majors.market_text(TICK, lang))

if __name__ == "__main__":
    unittest.main()
