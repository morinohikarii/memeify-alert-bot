"""Memeify manual trading tests — run with: python3 test_manual.py

Per-user paper portfolios, manual buy/sell, virtual top-ups, rate
limiting, Telegram initData validation, and the bot's /buy /sell
/topup commands. No network: a fake DexScreener client + a fake
initData builder (same HMAC scheme as Telegram) are used.
All money is virtual; tests use synthetic states only (save=False
discipline — nothing here touches the live data/state.json).
"""

import copy
import hashlib
import hmac
import json
import os
import sys
import unittest
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel"))

import bot as botmod
import panel as panelmod
import paper as papermod
import storage

ADMIN = storage.ADMIN_USER_ID 
USER2 = "123456789"
MINT_A = "HV26ekt6XSrRbz7D1uExmNV21qhCRRRbN8JJ6SkPpump"
MINT_B = "3mMr65oMH7rX3JC5igKtbfEcsV3W4J86ejB9FStLpump"


def fresh_config():
    cfg = storage.load_config()
    cfg["filters"]["min_smart_wallets"] = 0
    return cfg


def fresh_state():
    """Pre-migration global state (like the live one before this change)."""
    return {"seen_mints": {}, "positions": [], "trades": [],
            "balance_usd": 110.0, "alerts_on": True, "total_alerts": 0,
            "users": {}, "league": {"portfolios": {}}}


def quote(mint=MINT_A, price=0.001, symbol="AAA"):
    return {"mint": mint, "price_usd": price, "name": "Test", "symbol": symbol,
            "url": "https://dexscreener.com/solana/" + mint}


class FakeClient:
    """Stand-in for scanner.LiveClient; canned pairs, no network."""

    def __init__(self, price_by_mint):
        self.price_by_mint = price_by_mint

    def token_pairs_multi(self, mints):
        out = []
        for m in mints:
            if m in self.price_by_mint:
                out.append({
                    "chainId": "solana", "dexId": "pumpswap",
                    "liquidity": {"usd": 50000},
                    "baseToken": {"address": m, "name": "Test",
                                  "symbol": "T" + m[:3].upper()},
                    "priceUsd": str(self.price_by_mint[m]),
                    "url": "https://dexscreener.com/solana/" + m,
                })
        return out

    def token_pairs(self, mint):
        return self.token_pairs_multi([mint])


def make_init_data(token, user_id, tamper=False):
    """Build a Telegram-style initData string (same HMAC scheme)."""
    user = json.dumps({"id": user_id, "first_name": "Test"},
                      separators=(",", ":"))
    data = {"auth_date": "1796960000", "query_id": "testq", "user": user}
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode("utf-8"), hashlib.sha256).digest()
    digest = hmac.new(secret, check.encode("utf-8"), hashlib.sha256).hexdigest()
    if tamper:
        digest = "0" * 64
    data["hash"] = digest
    return urllib.parse.urlencode(data)


class TestUserPortfolios(unittest.TestCase):
    def test_mori_is_the_global_portfolio_before_migration(self):
        state = fresh_state()
        state["trades"] = [{"symbol": "X", "pnl_usd": 5.0}]
        state["balance_usd"] = 118.09
        pf = storage.get_user_portfolio(state, ADMIN, fresh_config())
        self.assertIs(pf, state)  # same dict: history preserved, no copy
        self.assertEqual(pf["balance_usd"], 118.09)
        self.assertEqual(len(pf["trades"]), 1)

    def test_migration_moves_mori_and_is_idempotent(self):
        state = fresh_state()
        state["balance_usd"] = 118.09
        state["positions"] = [{"mint": MINT_A, "symbol": "AAA"}]
        state["trades"] = [{"symbol": "X", "pnl_usd": 5.0}]
        self.assertTrue(storage.migrate_main_to_users(state))
        self.assertEqual(state["users"][ADMIN]["balance_usd"], 118.09)
        self.assertEqual(len(state["users"][ADMIN]["positions"]), 1)
        self.assertEqual(len(state["users"][ADMIN]["trades"]), 1)
        self.assertIsNone(state["balance_usd"])
        self.assertEqual(state["positions"], [])
        self.assertEqual(state["trades"], [])
        # second run: no-op
        self.assertFalse(storage.migrate_main_to_users(state))
        # the admin's portfolio is now the moved dict
        pf = storage.get_user_portfolio(state, ADMIN, fresh_config())
        self.assertEqual(pf["balance_usd"], 118.09)

    def test_migration_skips_empty_state(self):
        state = fresh_state()
        state["balance_usd"] = None
        self.assertFalse(storage.migrate_main_to_users(state))
        self.assertNotIn(ADMIN, state["users"])

    def test_new_user_starts_at_110_and_is_isolated(self):
        cfg = fresh_config()
        state = fresh_state()
        pf1 = storage.get_user_portfolio(state, USER2, cfg)
        pf2 = storage.get_user_portfolio(state, "999", cfg)
        self.assertEqual(pf1["balance_usd"], 110.0)
        self.assertEqual(pf2["balance_usd"], 110.0)
        self.assertIsNot(pf1, pf2)
        pf1["balance_usd"] = 50.0
        pf1["positions"].append({"mint": MINT_A})
        self.assertEqual(pf2["balance_usd"], 110.0)
        self.assertEqual(pf2["positions"], [])
        # admin untouched by other users
        self.assertEqual(storage.get_user_portfolio(state, ADMIN, cfg)["balance_usd"], 110.0)


class TestManualBuySell(unittest.TestCase):
    def setUp(self):
        self.cfg = fresh_config()
        self.state = fresh_state()
        self.pf = storage.get_user_portfolio(self.state, USER2, self.cfg)

    def test_buy_math(self):
        pos, err = papermod.manual_buy(self.cfg, self.pf, quote(price=0.001), 10.0)
        self.assertIsNone(err)
        self.assertAlmostEqual(pos["amount"], 10000.0)
        self.assertEqual(pos["size_usd"], 10.0)
        self.assertTrue(pos["manual"])
        self.assertEqual(self.pf["balance_usd"], 100.0)
        self.assertAlmostEqual(pos["stop_loss_price"], 0.00092)
        self.assertAlmostEqual(pos["take_profit_price"], 0.0015)

    def test_buy_custom_amount_and_min_max(self):
        pos, err = papermod.manual_buy(self.cfg, self.pf, quote(price=0.01), 25.0)
        self.assertIsNone(err)
        self.assertEqual(self.pf["balance_usd"], 85.0)
        _, err = papermod.manual_buy(self.cfg, self.pf, quote(mint=MINT_B, price=0.01), 0.5)
        self.assertIn("حداقل", err)
        _, err = papermod.manual_buy(self.cfg, self.pf, quote(mint=MINT_B, price=0.01), 1001)
        self.assertIn("حداکثر", err)

    def test_buy_insufficient_funds_and_duplicate_and_max_open(self):
        self.pf["balance_usd"] = 5.0
        _, err = papermod.manual_buy(self.cfg, self.pf, quote(price=0.001), 10.0)
        self.assertIn("موجودی", err)
        self.pf["balance_usd"] = 110.0
        pos, err = papermod.manual_buy(self.cfg, self.pf, quote(price=0.001), 10.0)
        self.assertIsNone(err)
        _, err = papermod.manual_buy(self.cfg, self.pf, quote(price=0.002), 10.0)
        self.assertIn("همین الان داری", err)
        # fill up to max open (3)
        for mint in ("A" * 44, "B" * 44):
            q = quote(mint=mint, price=0.001, symbol=mint[:2])
            pos, err = papermod.manual_buy(self.cfg, self.pf, q, 10.0)
            self.assertIsNone(err, err)
        _, err = papermod.manual_buy(self.cfg, self.pf, quote(mint=MINT_B, price=0.001), 10.0)
        self.assertIn("حداکثر 3", err)

    def test_buy_invalid_mint_and_no_price(self):
        _, err = papermod.manual_buy(self.cfg, self.pf, quote(mint="bad!", price=0.001), 10.0)
        self.assertIsNotNone(err)
        _, err = papermod.manual_buy(self.cfg, self.pf, quote(price=0), 10.0)
        self.assertIsNotNone(err)

    def test_full_sell_by_mint_and_by_symbol(self):
        papermod.manual_buy(self.cfg, self.pf, quote(price=0.001, symbol="AAA"), 10.0)
        trade, err = papermod.manual_sell(self.cfg, self.pf, "aaa", "all", 0.0015)
        self.assertIsNone(err)
        self.assertEqual(trade["reason"], "manual")
        self.assertAlmostEqual(trade["pnl_usd"], 5.0)
        self.assertEqual(self.pf["positions"], [])
        self.assertAlmostEqual(self.pf["balance_usd"], 115.0)
        self.assertEqual(len(self.pf["trades"]), 1)

    def test_partial_sell(self):
        papermod.manual_buy(self.cfg, self.pf, quote(price=0.001), 10.0)
        trade, err = papermod.manual_sell(self.cfg, self.pf, MINT_A, 5.0, 0.002)
        self.assertIsNone(err)
        self.assertEqual(trade["reason"], "manual_partial")
        # position worth $20 at 2x; selling $5 worth = 25% of it:
        # portion cost $2.50, exit $5.00, pnl +$2.50
        self.assertAlmostEqual(trade["pnl_usd"], 2.5)
        self.assertEqual(len(self.pf["positions"]), 1)  # rest remains
        self.assertAlmostEqual(self.pf["positions"][0]["amount"], 7500.0)
        self.assertAlmostEqual(self.pf["positions"][0]["size_usd"], 7.5)
        self.assertAlmostEqual(self.pf["balance_usd"], 105.0)  # 100 + 5 exit

    def test_sell_unknown_and_below_minimum(self):
        _, err = papermod.manual_sell(self.cfg, self.pf, MINT_A, "all", 0.001)
        self.assertIn("نداری", err)
        papermod.manual_buy(self.cfg, self.pf, quote(price=0.001), 10.0)
        _, err = papermod.manual_sell(self.cfg, self.pf, MINT_A, 0.5, 0.001)
        self.assertIn("حداقل", err)

    def test_manual_positions_auto_close_with_same_rules(self):
        # SL -8% / TP +50% / max hold apply to manual positions too.
        papermod.manual_buy(self.cfg, self.pf, quote(price=0.001), 10.0)
        eng = papermod.PaperEngine(self.cfg, self.pf)
        closed = eng.update_positions({MINT_A: 0.0009})  # -10% -> SL
        self.assertEqual(len(closed), 1)
        self.assertEqual(closed[0]["reason"], "stop_loss")
        papermod.manual_buy(self.cfg, self.pf, quote(mint=MINT_B, price=0.001), 10.0)
        closed = eng.update_positions({MINT_B: 0.0016})  # +60% -> TP
        self.assertEqual(closed[0]["reason"], "take_profit")

    def test_update_user_portfolios_closes_other_users_only(self):
        cfg = self.cfg
        state = fresh_state()
        # Admin has a manual position too — run_cycle owns it, not this pass.
        mori_pf = storage.get_user_portfolio(state, ADMIN, cfg)
        papermod.manual_buy(cfg, mori_pf, quote(price=0.001), 10.0)
        pf2 = storage.get_user_portfolio(state, USER2, cfg)
        papermod.manual_buy(cfg, pf2, quote(mint=MINT_B, price=0.001), 10.0)
        client = FakeClient({MINT_A: 0.0009, MINT_B: 0.0009})  # both -10%
        out = papermod.update_user_portfolios(cfg, state, client)
        self.assertIn(USER2, out)  # other user closed
        self.assertNotIn(ADMIN, out)  # admin untouched by this pass
        self.assertEqual(len(mori_pf["positions"]), 1)
        self.assertEqual(len(pf2["positions"]), 0)


class TestTopup(unittest.TestCase):
    def setUp(self):
        self.cfg = fresh_config()
        self.state = fresh_state()
        self.pf = storage.get_user_portfolio(self.state, USER2, self.cfg)

    def test_default_100_and_caps(self):
        credited, err, info = papermod.topup_portfolio(self.pf, 100.0, today="2026-12-11")
        self.assertIsNone(err)
        self.assertEqual(credited, 100.0)
        self.assertEqual(self.pf["balance_usd"], 210.0)
        self.assertEqual(info["today_remaining_usd"], 0.0)
        # second top-up same day: daily cap hit
        credited, err, _ = papermod.topup_portfolio(self.pf, 100.0, today="2026-12-11")
        self.assertEqual(credited, 0.0)
        self.assertIn("روزانه", err)

    def test_per_use_cap_and_partial_credit(self):
        credited, err, _ = papermod.topup_portfolio(self.pf, 150.0, today="2026-12-11")
        self.assertEqual(credited, 0.0)
        self.assertIn("هر بار", err)
        # only $60 of room left in the day -> partial credit
        self.pf["topup"] = {"date": "2026-12-11", "amount_usd": 40.0}
        credited, err, info = papermod.topup_portfolio(self.pf, 100.0, today="2026-12-11")
        self.assertIsNone(err)
        self.assertEqual(credited, 60.0)
        self.assertEqual(info["today_remaining_usd"], 0.0)

    def test_balance_cap_1000(self):
        self.pf["balance_usd"] = 950.0
        credited, err, info = papermod.topup_portfolio(self.pf, 100.0, today="2026-12-11")
        self.assertIsNone(err)
        self.assertEqual(credited, 50.0)  # only room to 1000
        self.assertEqual(self.pf["balance_usd"], 1000.0)
        credited, err, _ = papermod.topup_portfolio(self.pf, 10.0, today="2026-12-11")
        self.assertEqual(credited, 0.0)
        self.assertIn("۱٬۰۰۰", err)

    def test_next_day_resets_daily_cap(self):
        papermod.topup_portfolio(self.pf, 100.0, today="2026-12-11")
        credited, err, _ = papermod.topup_portfolio(self.pf, 100.0, today="2026-12-12")
        self.assertIsNone(err)
        self.assertEqual(credited, 100.0)


class TestRateLimiter(unittest.TestCase):
    def test_10_per_minute_then_denied_then_window_passes(self):
        lim = papermod.RateLimiter(10, 60)
        for _ in range(10):
            self.assertTrue(lim.allow("u1", now=1000.0))
        self.assertFalse(lim.allow("u1", now=1000.0))
        self.assertTrue(lim.allow("u2", now=1000.0))  # other key unaffected
        self.assertTrue(lim.allow("u1", now=1061.0))  # window passed


class TestInitData(unittest.TestCase):
    TOKEN = "123456:TESTTOKEN"

    def test_valid_passes_and_user_id_parsed(self):
        init = make_init_data(self.TOKEN, 777)
        self.assertTrue(panelmod.validate_init_data(init, self.TOKEN))
        self.assertEqual(panelmod.init_data_user_id(init, self.TOKEN), 777)

    def test_tampered_hash_fails(self):
        init = make_init_data(self.TOKEN, 777, tamper=True)
        self.assertFalse(panelmod.validate_init_data(init, self.TOKEN))
        self.assertIsNone(panelmod.init_data_user_id(init, self.TOKEN))

    def test_wrong_token_and_missing_hash_fail(self):
        init = make_init_data(self.TOKEN, 777)
        self.assertFalse(panelmod.validate_init_data(init, "999:OTHER"))
        no_hash = urllib.parse.urlencode({"user": json.dumps({"id": 777})})
        self.assertFalse(panelmod.validate_init_data(no_hash, self.TOKEN))
        self.assertIsNone(panelmod.init_data_user_id("", self.TOKEN))
        self.assertIsNone(panelmod.init_data_user_id(init, None))

    def test_user_id_missing_is_none(self):
        user = json.dumps({"first_name": "NoId"}, separators=(",", ":"))
        data = {"auth_date": "1796960000", "user": user}
        check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
        secret = hmac.new(b"WebAppData", self.TOKEN.encode(), hashlib.sha256).digest()
        data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        init = urllib.parse.urlencode(data)
        self.assertTrue(panelmod.validate_init_data(init, self.TOKEN))
        self.assertIsNone(panelmod.init_data_user_id(init, self.TOKEN))


class TestBotCommands(unittest.TestCase):
    def setUp(self):
        self.cfg = fresh_config()
        self.state = fresh_state()
        self.client = FakeClient({MINT_A: 0.001, MINT_B: 0.002})

    def test_buy_sell_topup_flow(self):
        msg = botmod.cmd_buy(self.cfg, self.state, USER2, ["/buy", MINT_A, "10"],
                             client=self.client)
        self.assertIn("✅", msg)
        pf = storage.get_user_portfolio(self.state, USER2, self.cfg)
        self.assertEqual(len(pf["positions"]), 1)
        self.assertEqual(pf["balance_usd"], 100.0)
        msg = botmod.cmd_sell(self.cfg, self.state, USER2, ["/sell", MINT_A, "all"],
                              client=self.client)
        self.assertIn("✅", msg)
        self.assertEqual(len(pf["positions"]), 0)
        # sold at entry price (0.001) -> pnl 0, balance back to 110
        self.assertEqual(pf["balance_usd"], 110.0)
        msg = botmod.cmd_topup(self.cfg, self.state, USER2, ["/topup", "100"])
        self.assertIn("✅", msg)
        self.assertEqual(pf["balance_usd"], 210.0)

    def test_buy_no_args_and_bad_amount(self):
        msg = botmod.cmd_buy(self.cfg, self.state, USER2, ["/buy"], client=self.client)
        self.assertIn("/buy <mint>", msg)
        msg = botmod.cmd_buy(self.cfg, self.state, USER2, ["/buy", MINT_A, "abc"],
                             client=self.client)
        self.assertIn("❌", msg)

    def test_buy_unknown_mint_no_pair(self):
        msg = botmod.cmd_buy(self.cfg, self.state, USER2, ["/buy", "C" * 44],
                             client=self.client)
        self.assertIn("❌", msg)

    def test_buy_rate_limited(self):
        # 1 trade/min limiter: first buy goes through, the next is refused.
        lim = papermod.RateLimiter(1, 60)
        msg = botmod.cmd_buy(self.cfg, self.state, USER2, ["/buy", MINT_A],
                             client=self.client, limiter=lim)
        self.assertIn("✅", msg)
        msg = botmod.cmd_buy(self.cfg, self.state, USER2, ["/buy", MINT_B],
                             client=self.client, limiter=lim)
        self.assertIn("⏳", msg)

    def test_topup_capped_in_bot(self):
        msg = botmod.cmd_topup(self.cfg, self.state, USER2, ["/topup", "500"])
        self.assertIn("❌", msg)
        msg = botmod.cmd_topup(self.cfg, self.state, USER2, ["/topup"])
        self.assertIn("✅", msg)  # default 100

    def test_mori_portfolio_text_uses_main_portfolio(self):
        pf = storage.get_user_portfolio(self.state, ADMIN, self.cfg)
        pf["balance_usd"] = 118.09
        text = botmod.portfolio_text(self.cfg, pf)
        self.assertIn("118.09", text)


class TestPanelHelpers(unittest.TestCase):
    def test_portfolio_view_enriches_positions(self):
        cfg = fresh_config()
        state = fresh_state()
        pf = storage.get_user_portfolio(state, USER2, cfg)
        papermod.manual_buy(cfg, pf, quote(price=0.001), 10.0)
        view = panelmod.portfolio_view(cfg, pf, {MINT_A: 0.0015})
        self.assertEqual(view["stats"]["trades"], 0)
        self.assertEqual(len(view["positions"]), 1)
        self.assertAlmostEqual(view["positions"][0]["pnl_usd"], 5.0)
        self.assertEqual(view["trades"], [])

    def test_portfolio_view_decorates_icon_from_enrichment(self):
        cfg = fresh_config()
        state = fresh_state()
        pf = storage.get_user_portfolio(state, USER2, cfg)
        papermod.manual_buy(cfg, pf, quote(price=0.001), 10.0)
        papermod.manual_sell(cfg, pf, MINT_A, None, 0.0012)
        papermod.manual_buy(cfg, pf, quote(price=0.001), 10.0)
        enrich = {MINT_A: {"icon_url": "https://cdn.example.com/i.png",
                           "boosted": True}}
        view = panelmod.portfolio_view(cfg, pf, {MINT_A: 0.0015}, enrich)
        self.assertEqual(view["positions"][0]["icon_url"],
                         "https://cdn.example.com/i.png")
        self.assertTrue(view["positions"][0]["boosted"])
        self.assertEqual(view["trades"][0]["mint"], MINT_A)
        self.assertEqual(view["trades"][0]["icon_url"],
                         "https://cdn.example.com/i.png")
        # stored state records are not mutated by decoration
        self.assertNotIn("icon_url", pf["trades"][0])

    def test_topup_info(self):
        cfg = fresh_config()
        state = fresh_state()
        pf = storage.get_user_portfolio(state, USER2, cfg)
        info = panelmod.topup_info(pf)
        self.assertEqual(info["today_remaining_usd"], 100.0)
        self.assertEqual(info["max_balance_usd"], 1000.0)
        pf["topup"] = {"date": "2026-12-11", "amount_usd": 100.0}
        # date is "today" only when it matches UTC today; use the stored date
        import time as _t
        today = _t.strftime("%Y-%m-%d", _t.gmtime())
        pf["topup"] = {"date": today, "amount_usd": 100.0}
        info = panelmod.topup_info(pf)
        self.assertEqual(info["today_remaining_usd"], 0.0)


class TestFetchQuote(unittest.TestCase):
    def test_quote_from_fake_client(self):
        cfg = fresh_config()
        q, err = papermod.fetch_live_quote(cfg, MINT_A, client=FakeClient({MINT_A: 0.0025}))
        self.assertIsNone(err)
        self.assertEqual(q["price_usd"], 0.0025)
        self.assertEqual(q["symbol"], "T" + MINT_A[:3].upper())

    def test_quote_invalid_mint_and_no_pair(self):
        cfg = fresh_config()
        q, err = papermod.fetch_live_quote(cfg, "nope", client=FakeClient({}))
        self.assertIsNone(q)
        self.assertIsNotNone(err)
        q, err = papermod.fetch_live_quote(cfg, MINT_A, client=FakeClient({}))
        self.assertIsNone(q)
        self.assertIn("قیمت زنده", err)


if __name__ == "__main__":
    unittest.main(verbosity=2)
