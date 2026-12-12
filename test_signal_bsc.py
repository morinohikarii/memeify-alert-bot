"""Tests for signal_channel.py + bsc_scanner.py. Mocked fetch, no network.

Run: python3 -m unittest test_signal_bsc -v
"""

import copy
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import bsc_scanner  # noqa: E402
import signal_channel  # noqa: E402

NOW = 1_800_000_000.0  # fixed epoch for decision tests
SOL_MINT = "3mMr65oMExampleMint1111111111111111111111"
BSC_ADDR = "0x1234567890AbcdEF1234567890aBcdef12345678"
BSC_ADDR_2 = "0xabcdefabcdefabcdefabcdefabcdefabcdefabcd"


def sol_candidate(**over):
    cand = {
        "mint": SOL_MINT, "name": "Test Coin", "symbol": "TEST",
        "price_usd": 0.00123, "liquidity_usd": 42000.0,
        "market_cap_usd": 210000.0, "volume_5m_usd": 5000.0,
        "buys_5m": 40, "radar_score": 90, "radar_band": "safe",
        "dexscreener_url": "https://dexscreener.com/solana/pool1",
        "passed": True,
    }
    cand.update(over)
    return cand


def enabled_cfg(**over):
    section = {"enabled": True, "channel_id": "@memeify_signals",
               "min_score": 85, "max_posts_per_hour": 4}
    section.update(over)
    return {"signal_channel": section}


class TestSignalConfig(unittest.TestCase):
    def test_ships_disabled_by_default(self):
        for cfg in ({}, None, {"signal_channel": {}}, {"unrelated": 1}):
            conf = signal_channel.signal_config(cfg)
            self.assertFalse(conf["enabled"])
            self.assertEqual(conf["channel_id"], "")
            self.assertEqual(conf["min_score"], 85)
            self.assertEqual(conf["max_posts_per_hour"], 4)

    def test_numeric_channel_id_kept(self):
        conf = signal_channel.signal_config(
            {"signal_channel": {"enabled": True,
                                "channel_id": -1001234567890}})
        self.assertEqual(conf["channel_id"], -1001234567890)


class TestSignalDecision(unittest.TestCase):
    def test_disabled_and_no_channel(self):
        cand = sol_candidate()
        self.assertIsNone(signal_channel.decide_signal({}, {}, cand, now=NOW))
        result = signal_channel.evaluate_signal({}, {}, cand, now=NOW)
        self.assertEqual(result["reason"], "disabled")
        result = signal_channel.evaluate_signal(
            enabled_cfg(channel_id=""), {}, cand, now=NOW)
        self.assertEqual(result["reason"], "no_channel")
        self.assertIsNone(result["post"])

    def test_threshold(self):
        cfg, state = enabled_cfg(), {}
        self.assertIsNone(signal_channel.decide_signal(
            cfg, state, sol_candidate(radar_score=84), now=NOW))
        self.assertEqual(signal_channel.evaluate_signal(
            cfg, state, sol_candidate(radar_score=84), now=NOW)["reason"],
            "below_threshold")
        # Exactly at the threshold posts; explicit score overrides field.
        self.assertIsNotNone(signal_channel.decide_signal(
            cfg, state, sol_candidate(radar_score=85), now=NOW))
        self.assertIsNotNone(signal_channel.decide_signal(
            cfg, state, sol_candidate(radar_score=10), score=99, now=NOW))
        # Missing score fails closed.
        cand = sol_candidate()
        del cand["radar_score"]
        self.assertEqual(signal_channel.evaluate_signal(
            cfg, state, cand, now=NOW)["reason"], "no_score")

    def test_decide_does_not_mutate_state(self):
        state = {}
        post = signal_channel.decide_signal(
            enabled_cfg(), state, sol_candidate(), now=NOW)
        self.assertIsNotNone(post)
        self.assertEqual(state, {})  # caller marks only after a real send

    def test_dedupe_24h(self):
        cfg, state = enabled_cfg(), {}
        cand = sol_candidate()
        signal_channel.mark_posted(state, cand, now=NOW)
        self.assertEqual(
            state["signal_channel"]["posted"][f"solana:{SOL_MINT}"], NOW)
        # 1h later: duplicate. Exactly 24h later: allowed again.
        self.assertEqual(signal_channel.evaluate_signal(
            cfg, state, cand, now=NOW + 3600)["reason"], "duplicate_24h")
        self.assertIsNotNone(signal_channel.decide_signal(
            cfg, state, cand, now=NOW + 24 * 3600))
        # A different mint is not deduped.
        other = sol_candidate(mint="OtherMint111111111111111111111111111111")
        self.assertIsNotNone(signal_channel.decide_signal(
            cfg, state, other, now=NOW + 60))

    def test_dedupe_bsc_case_insensitive_solana_not(self):
        state = {}
        bsc = sol_candidate(mint=BSC_ADDR, chain="bsc")
        signal_channel.mark_posted(state, bsc, now=NOW)
        lowered = sol_candidate(mint=BSC_ADDR.lower(), chain="bsc")
        self.assertEqual(signal_channel.evaluate_signal(
            enabled_cfg(), state, lowered, now=NOW + 60)["reason"],
            "duplicate_24h")
        # Same address string on Solana is a different dedupe key.
        self.assertNotEqual(signal_channel.dedupe_key(bsc),
                            signal_channel.dedupe_key(
                                sol_candidate(mint=BSC_ADDR)))

    def test_hourly_cap(self):
        cfg = enabled_cfg(max_posts_per_hour=2)
        state = {}
        for i in range(2):
            cand = sol_candidate(mint=f"Mint{i}" + "1" * 38)
            self.assertIsNotNone(signal_channel.decide_signal(
                cfg, state, cand, now=NOW + i))
            signal_channel.mark_posted(state, cand, now=NOW + i)
        third = sol_candidate(mint="MintX" + "1" * 38)
        self.assertEqual(signal_channel.evaluate_signal(
            cfg, state, third, now=NOW + 120)["reason"], "hourly_cap")
        # After the rolling hour passes, posting resumes.
        self.assertIsNotNone(signal_channel.decide_signal(
            cfg, state, third, now=NOW + 3601))
        # Cap of 0 blocks everything.
        self.assertEqual(signal_channel.evaluate_signal(
            enabled_cfg(max_posts_per_hour=0), {}, sol_candidate(),
            now=NOW)["reason"], "hourly_cap")

    def test_post_shape_text_and_buttons(self):
        post = signal_channel.decide_signal(
            enabled_cfg(), {}, sol_candidate(), now=NOW,
            bot_url="https://t.me/YourBot",
            token_url="https://example.com/token?mint=x")
        self.assertEqual(post["channel_id"], "@memeify_signals")
        self.assertEqual(post["chain"], "solana")
        self.assertEqual(post["score"], 90)
        text = post["text"]
        for needle in ("Test Coin", "TEST", "Solana", "90/100",
                       "Liquidity", "$42,000", SOL_MINT,
                       "پول مجازی", "virtual money",
                       "توصیه‌ی مالی نیست", "not"):
            self.assertIn(needle, text)
        urls = [b["url"] for row in post["buttons"] for b in row]
        self.assertEqual(urls, [
            "https://example.com/token?mint=x",
            "https://t.me/YourBot"])
        self.assertEqual(post["reply_markup"],
                         {"inline_keyboard": post["buttons"]})

    def test_buttons_fallback_and_bad_urls_dropped(self):
        # No URLs passed: candidate dexscreener_url becomes chart button.
        post = signal_channel.decide_signal(
            enabled_cfg(), {}, sol_candidate(), now=NOW)
        urls = [b["url"] for row in post["buttons"] for b in row]
        self.assertEqual(urls, ["https://dexscreener.com/solana/pool1"])
        # Non-http URLs never become buttons.
        cand = sol_candidate(dexscreener_url="javascript:alert(1)")
        post = signal_channel.decide_signal(
            enabled_cfg(), {}, cand, now=NOW, bot_url="t.me/nope")
        self.assertEqual(post["buttons"], [])
        self.assertIsNone(post["reply_markup"])

    def test_bsc_candidate_chain_label(self):
        cand = sol_candidate(mint=BSC_ADDR, chain="bsc", radar_score=95)
        post = signal_channel.decide_signal(enabled_cfg(), {}, cand, now=NOW)
        self.assertIn("BSC (BNB Chain)", post["text"])
        self.assertEqual(post["chain"], "bsc")


# --------------------------------------------------------------- BSC ----

def bsc_pair(**over):
    pair = {
        "chainId": "bsc", "dexId": "pancakeswap",
        "url": "https://dexscreener.com/bsc/0xpool",
        "pairAddress": "0x" + "ab" * 20,
        "baseToken": {"address": BSC_ADDR, "name": "BSC Test",
                      "symbol": "BTEST"},
        "quoteToken": {"address": "0xbb4cdb9cbd36b01bd1cbaebf2de08d9173bc095c",
                       "name": "Wrapped BNB", "symbol": "WBNB"},
        "priceUsd": "0.00042",
        "liquidity": {"usd": 30000.0},
        "volume": {"m5": 2500.0, "h1": 9000.0},
        "txns": {"m5": {"buys": 25, "sells": 9}},
        "marketCap": 180000.0,
        "pairCreatedAt": 1_800_000_000_000 - 30 * 60 * 1000,
    }
    pair.update(over)
    return pair


def profile(address, chain="bsc", **over):
    item = {"url": "https://dexscreener.com/bsc/x", "chainId": chain,
            "tokenAddress": address,
            "icon": "https://cdn.example/icon.png",
            "header": "https://cdn.example/header.png",
            "description": "  a bsc meme  ",
            "links": [{"type": "twitter", "url": "https://x.com/btest"}]}
    item.update(over)
    return item


class FakeFetch:
    """URL-substring router; records every URL. No network."""

    def __init__(self, routes):
        self.routes = routes  # list of (substring, payload-or-Exception)
        self.urls = []

    def __call__(self, url, timeout=20):
        self.urls.append(url)
        for needle, payload in self.routes:
            if needle in url:
                if isinstance(payload, Exception):
                    raise payload
                return copy.deepcopy(payload)
        raise AssertionError(f"unexpected fetch URL: {url}")


def scan_fetch(pairs=None, profiles=None, boosts=None):
    return FakeFetch([
        ("/token-profiles/latest/v1",
         profiles if profiles is not None else [profile(BSC_ADDR)]),
        ("/token-profiles/recent-updates/v1", []),
        ("/token-boosts/latest/v1", boosts or []),
        ("/token-boosts/top/v1", []),
        ("/latest/dex/tokens/",
         {"pairs": pairs if pairs is not None else [bsc_pair()]}),
    ])


class TestBscConfig(unittest.TestCase):
    def test_chains_default_both_on(self):
        self.assertEqual(bsc_scanner.chains_enabled({}),
                         {"solana": True, "bsc": True})
        self.assertEqual(
            bsc_scanner.chains_enabled({"chains": {"bsc": False}}),
            {"solana": True, "bsc": False})

    def test_filters_mirror_solana_then_override(self):
        cfg = {"filters": {"min_liquidity_usd": 7000.0},
               "scanner": {"max_age_minutes": 90},
               "bsc": {"filters": {"min_buys_5m": 3}}}
        f = bsc_scanner.bsc_filters(cfg)
        self.assertEqual(f["min_liquidity_usd"], 7000.0)   # shared
        self.assertEqual(f["max_age_minutes"], 90)          # scanner
        self.assertEqual(f["min_buys_5m"], 3)               # bsc override
        self.assertEqual(f["min_volume_5m_usd"], 1000.0)    # default


class TestBscScan(unittest.TestCase):
    def test_normalisation_and_chain_marking(self):
        fetch = scan_fetch()
        state = {}
        cands = bsc_scanner.scan_bsc_once(
            {}, state, fetch_json=fetch, now_ms=1_800_000_000_000)
        self.assertEqual(len(cands), 1)
        cand = cands[0]
        self.assertEqual(cand["chain"], "bsc")
        self.assertEqual(cand["mint"], BSC_ADDR)
        self.assertEqual(cand["address"], BSC_ADDR)
        self.assertEqual(cand["name"], "BSC Test")
        self.assertEqual(cand["symbol"], "BTEST")
        self.assertEqual(cand["price_usd"], 0.00042)
        self.assertEqual(cand["liquidity_usd"], 30000.0)
        self.assertEqual(cand["market_cap_usd"], 180000.0)
        self.assertEqual(cand["volume_5m_usd"], 2500.0)
        self.assertEqual(cand["buys_5m"], 25)
        self.assertEqual(cand["dex_id"], "pancakeswap")
        self.assertEqual(cand["pair_address"], "0x" + "ab" * 20)
        self.assertTrue(cand["has_profile"])
        self.assertEqual(cand["icon_url"], "https://cdn.example/icon.png")
        self.assertEqual(cand["description"], "a bsc meme")
        self.assertTrue(cand["passed"])
        self.assertIn(BSC_ADDR.lower(), state["seen_bsc_tokens"])
        self.assertNotIn("seen_mints", state)  # Solana state untouched
        # Discovery hit the same endpoint patterns as scanner.py.
        self.assertTrue(any("/token-profiles/latest/v1" in u
                            for u in fetch.urls))
        self.assertTrue(any(f"/latest/dex/tokens/{BSC_ADDR}" in u
                            for u in fetch.urls))

    def test_seen_and_non_bsc_and_bad_address_skipped(self):
        profiles = [profile(BSC_ADDR), profile(BSC_ADDR_2, chain="solana"),
                    profile("not-an-address"), profile(BSC_ADDR.lower())]
        fetch = scan_fetch(profiles=profiles)
        state = {"seen_bsc_tokens": {BSC_ADDR.lower(): "2026-12-12T00:00:00Z"}}
        cands = bsc_scanner.scan_bsc_once(
            {}, state, fetch_json=fetch, now_ms=1_800_000_000_000)
        self.assertEqual(cands, [])

    def test_disabled_chain_returns_empty_without_fetch(self):
        fetch = FakeFetch([])  # any fetch would raise AssertionError
        cands = bsc_scanner.scan_bsc_once(
            {"chains": {"solana": True, "bsc": False}}, {},
            fetch_json=fetch, now_ms=1_800_000_000_000)
        self.assertEqual(cands, [])
        self.assertEqual(fetch.urls, [])

    def test_filters_fail_closed(self):
        # Tiny liquidity + low volume: known filters fail.
        pair = bsc_pair(liquidity={"usd": 100.0},
                        volume={"m5": 10.0},
                        txns={"m5": {"buys": 1, "sells": 0}})
        passed, verdicts = bsc_scanner.run_bsc_filters({}, pair)
        self.assertFalse(passed)
        by_name = {v["name"]: v for v in verdicts}
        self.assertFalse(by_name["volume_5m"]["passed"])
        self.assertFalse(by_name["size_guard"]["passed"])
        # Missing liquidity fails closed (no bonding-curve credit on BSC).
        pair = bsc_pair()
        del pair["liquidity"]
        passed, _ = bsc_scanner.run_bsc_filters({}, pair)
        self.assertFalse(passed)
        # Oversized market cap fails.
        passed, _ = bsc_scanner.run_bsc_filters(
            {}, bsc_pair(marketCap=9_000_000.0))
        self.assertFalse(passed)
        # No pair at all fails.
        passed, _ = bsc_scanner.run_bsc_filters({}, None)
        self.assertFalse(passed)

    def test_unknown_safety_verdicts_present_not_passed(self):
        passed, verdicts = bsc_scanner.run_bsc_filters({}, bsc_pair())
        self.assertTrue(passed)  # known filters only
        by_name = {v["name"]: v for v in verdicts}
        for name in ("honeypot", "lp_safe", "mint_authority",
                     "concentration"):
            self.assertIn(name, by_name)
            self.assertFalse(by_name[name]["enabled"])
            self.assertFalse(by_name[name]["passed"])
            self.assertIn("unknown", by_name[name]["detail"])

    def test_old_pair_and_no_pair_and_fetch_error(self):
        old = bsc_pair(pairCreatedAt=1_800_000_000_000 - 999 * 60 * 1000)
        cands = bsc_scanner.scan_bsc_once(
            {}, {}, fetch_json=scan_fetch(pairs=[old]),
            now_ms=1_800_000_000_000)
        self.assertEqual(cands[0]["error"], "pair too old, skipped")
        self.assertEqual(cands[0]["chain"], "bsc")

        sol_pair = bsc_pair(chainId="solana")
        cands = bsc_scanner.scan_bsc_once(
            {}, {}, fetch_json=scan_fetch(pairs=[sol_pair]),
            now_ms=1_800_000_000_000)
        self.assertEqual(cands[0]["error"], "no BSC pair on DexScreener yet")

        fetch = FakeFetch([
            ("/token-profiles/latest/v1", [profile(BSC_ADDR)]),
            ("/token-profiles/recent-updates/v1", []),
            ("/token-boosts/", []),
            ("/latest/dex/tokens/", RuntimeError("boom")),
        ])
        cands = bsc_scanner.scan_bsc_once(
            {}, {}, fetch_json=fetch, now_ms=1_800_000_000_000)
        self.assertIn("pairs fetch failed", cands[0]["error"])

    def test_best_pair_prefers_pancakeswap_then_liquidity(self):
        thin_pancake = bsc_pair(liquidity={"usd": 6000.0})
        fat_other = bsc_pair(dexId="biswap", liquidity={"usd": 90000.0})
        self.assertIs(bsc_scanner.best_bsc_pair([fat_other, thin_pancake]),
                      thin_pancake)
        self.assertIsNone(bsc_scanner.best_bsc_pair(
            [bsc_pair(chainId="ethereum")]))
        self.assertIsNone(bsc_scanner.best_bsc_pair([]))


class TestBscRadar(unittest.TestCase):
    def test_unknown_components_and_fail_closed_score(self):
        radar = bsc_scanner.score_bsc_token(bsc_pair(), has_profile=True)
        by_name = {c["name"]: c for c in radar["components"]}
        for name in ("mint_revoked", "freeze_revoked", "lp_safe",
                     "concentration", "insiders"):
            self.assertIsNone(by_name[name]["points"])
            self.assertEqual(by_name[name]["status"], "unknown")
        self.assertEqual(by_name["liquidity"]["points"], 8)   # $30k tier
        self.assertEqual(by_name["activity"]["points"], 6)    # $2.5k/25
        self.assertEqual(by_name["dex_profile"]["points"], 3)
        self.assertEqual(radar["score"], 17)
        self.assertEqual(radar["known_max"], 23)
        self.assertLess(radar["coverage_pct"], 50)
        self.assertEqual(radar["band"], "unknown")
        self.assertIn("honeypot", radar["unknown_checks"])
        # Even a perfect known-data BSC coin cannot reach signal 85.
        perfect = bsc_pair(liquidity={"usd": 500000.0},
                           volume={"m5": 50000.0},
                           txns={"m5": {"buys": 200, "sells": 50}})
        radar = bsc_scanner.score_bsc_token(perfect, has_profile=True)
        self.assertEqual(radar["score"], 23)
        self.assertLess(radar["score"], 85)

    def test_concentration_only_with_holder_data(self):
        holders = [{"address": "0xpool", "pct": 60.0},
                   {"address": "0xwhale", "pct": 4.0},
                   {"address": "0xsmall", "pct": 1.0}]
        radar = bsc_scanner.score_bsc_token(
            bsc_pair(), holders=holders, pool_addresses=["0xPOOL"])
        by_name = {c["name"]: c for c in radar["components"]}
        self.assertEqual(by_name["concentration"]["points"], 15)
        self.assertEqual(by_name["concentration"]["status"], "known")
        # Empty holder data stays unknown, never a pass.
        radar = bsc_scanner.score_bsc_token(bsc_pair(), holders=[])
        by_name = {c["name"]: c for c in radar["components"]}
        self.assertIsNone(by_name["concentration"]["points"])

    def test_boost_penalty(self):
        radar = bsc_scanner.score_bsc_token(
            bsc_pair(), boosted=True, boost_total=500)
        by_name = {c["name"]: c for c in radar["components"]}
        self.assertEqual(by_name["dex_boost"]["points"], -3)
        self.assertTrue(any("بوست" in r for r in radar["reasons"]))

    def test_geckoterminal_bsc_url(self):
        url = bsc_scanner.geckoterminal_ohlcv_url("0xpool", "5m")
        self.assertEqual(
            url,
            "https://api.geckoterminal.com/api/v2/networks/bsc/pools/"
            "0xpool/ohlcv/minute?aggregate=5&limit=300&currency=usd")
        with self.assertRaises(ValueError):
            bsc_scanner.geckoterminal_ohlcv_url("0xpool", "3d")


if __name__ == "__main__":
    unittest.main()
