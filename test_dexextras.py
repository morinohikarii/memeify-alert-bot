"""DexScreener-extras tests — run with: python3 test_dexextras.py

Covers token profiles/boosts/orders client methods (cache, fail-soft,
Solana filtering), candidate enrichment fields, profile-feed discovery
merge/dedupe in scan_once, and the radar profile bonus / boost caution.
Inline payloads match the shapes verified live on 2026-12-12. No
network, never writes data/state.json.
"""

import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rug_radar
import scanner

MINT_A = "ProfileMintAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAApump"
MINT_B = "BoostedMintBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBpump"
MINT_C = "BoostOnlyMintCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCpump"
SEEN_MINT = "AlreadySeenMintDDDDDDDDDDDDDDDDDDDDDDDDDDDDpump"

PROFILE_A = {
    "url": "https://dexscreener.com/solana/poolA",
    "chainId": "solana",
    "tokenAddress": MINT_A,
    "icon": "https://cdn.dexscreener.com/cms/images/profile-a.png",
    "header": "https://cdn.dexscreener.com/cms/images/header-a.png",
    "openGraph": "https://cdn.dexscreener.com/cms/images/og-a.png",
    "links": [
        {"type": "twitter", "url": "https://x.com/profilea"},
        {"url": "https://profilea.example.com"},
        {"type": "telegram", "url": "not-a-url"},
    ],
    "cto": False,
    "description": "  A profiled meme coin.  ",
}
PROFILE_BASE = {
    "url": "https://dexscreener.com/base/poolX",
    "chainId": "base",
    "tokenAddress": "0xBASE",
    "icon": "https://cdn.dexscreener.com/cms/images/base.png",
    "links": [],
    "cto": False,
}
PROFILE_B_RECENT = {
    "url": "https://dexscreener.com/solana/poolB",
    "chainId": "solana",
    "tokenAddress": MINT_B,
    "icon": "https://cdn.dexscreener.com/cms/images/profile-b.png",
    "links": [{"type": "website", "url": "https://profileb.example.com"}],
    "cto": True,
    "description": "B" * 250,
}
# Boost icon is a BARE ID, not a URL (verified live) — must be rejected.
BOOST_B = {
    "url": "https://dexscreener.com/solana/poolB",
    "chainId": "solana",
    "tokenAddress": MINT_B,
    "description": "Boosted B, buy now!",
    "icon": "H2J1CFaPwdQIhO4j",
    "header": "https://cdn.dexscreener.com/cms/images/boost-header-b.png",
    "links": [{"type": "twitter", "url": "https://x.com/boostedb"}],
    "totalAmount": 500,
}
BOOST_C = {
    "url": "https://dexscreener.com/solana/poolC",
    "chainId": "solana",
    "tokenAddress": MINT_C,
    "description": "Boost only, no profile.",
    "icon": "AbCdEfGh12345678",
    "header": "https://cdn.dexscreener.com/cms/images/boost-header-c.png",
    "links": [],
    "totalAmount": 100,
}
BOOST_B_TOP = dict(BOOST_B, totalAmount=900)


def make_pair(mint=MINT_A, liquidity=6000.0, volume=2000.0, buys=20):
    return {
        "chainId": "solana", "dexId": "pumpswap",
        "url": f"https://dexscreener.com/solana/{mint}",
        "baseToken": {"name": "Test Coin", "symbol": "TEST"},
        "priceUsd": "0.001",
        "liquidity": {"usd": liquidity},
        "marketCap": 100000.0,
        "volume": {"m5": volume},
        "txns": {"m5": {"buys": buys, "sells": 5}},
        "pairCreatedAt": int(time.time() * 1000) - 60_000,
    }


def make_rug():
    return {
        "mintAuthority": None, "freezeAuthority": None,
        "lockers": {"locker1": {}}, "markets": [],
        "topHolders": [{"address": "Holder1", "owner": "Owner1", "pct": 3.0}],
        "graphInsidersDetected": 0, "score_normalised": 1,
    }


def fresh_cfg():
    return {"scanner": {"max_new_per_cycle": 10, "max_age_minutes": 120},
            "filters": {}, "smart_money_watchlist": [],
            "pump_listener": {"enabled": False}}


def fresh_state():
    return {"seen_mints": {}, "positions": [], "trades": []}


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


# ------------------------------------------------------------ client ----

class TestLiveClientExtras(unittest.TestCase):
    def setUp(self):
        scanner.clear_dex_cache()
        self.clock = FakeClock()
        self.client = scanner.LiveClient({}, clock=self.clock)
        self.calls = []

    def tearDown(self):
        scanner.clear_dex_cache()

    def _http(self, payloads):
        def fake(url, timeout=20):
            self.calls.append(url)
            for suffix, payload in payloads.items():
                if url.endswith(suffix):
                    if isinstance(payload, Exception):
                        raise payload
                    return payload
            raise AssertionError(f"unexpected URL {url}")
        return fake

    def test_profiles_latest_filters_solana_only(self):
        payload = [PROFILE_A, PROFILE_BASE, {"chainId": "solana"},
                   "junk", dict(PROFILE_B_RECENT, tokenAddress="")]
        with mock.patch.object(scanner, "http_get_json",
                               self._http({"/token-profiles/latest/v1": payload})):
            out = self.client.token_profiles_latest()
        self.assertEqual([p["tokenAddress"] for p in out], [MINT_A])
        self.assertTrue(self.calls[0].endswith("/token-profiles/latest/v1"))

    def test_all_feed_endpoints_and_orders(self):
        payloads = {
            "/token-profiles/recent-updates/v1": [PROFILE_B_RECENT, PROFILE_BASE],
            "/token-boosts/latest/v1": [BOOST_B],
            "/token-boosts/top/v1": [BOOST_B_TOP, BOOST_C],
            f"/orders/v1/solana/{MINT_A}": {"orders": [{"type": "tokenProfile"}],
                                            "boosts": []},
        }
        with mock.patch.object(scanner, "http_get_json", self._http(payloads)):
            self.assertEqual(len(self.client.token_profiles_recent()), 1)
            self.assertEqual(self.client.token_boosts_latest()[0]["totalAmount"], 500)
            self.assertEqual(len(self.client.token_boosts_top()), 2)
            orders = self.client.token_orders(MINT_A)
        self.assertEqual(orders["orders"][0]["type"], "tokenProfile")
        self.assertEqual(orders["boosts"], [])

    def test_fail_soft_on_endpoint_error_and_malformed(self):
        payloads = {
            "/token-profiles/latest/v1": RuntimeError("HTTP 429"),
            "/token-boosts/latest/v1": {"not": "a list"},
            f"/orders/v1/solana/{MINT_A}": RuntimeError("boom"),
        }
        with mock.patch.object(scanner, "http_get_json", self._http(payloads)):
            self.assertEqual(self.client.token_profiles_latest(), [])
            self.assertEqual(self.client.token_boosts_latest(), [])
            self.assertEqual(self.client.token_orders(MINT_A), {})

    def test_cache_ttl_and_clear(self):
        with mock.patch.object(scanner, "http_get_json",
                               self._http({"/token-profiles/latest/v1": [PROFILE_A]})):
            self.client.token_profiles_latest()
            self.client.token_profiles_latest()  # cached, no 2nd HTTP call
            self.assertEqual(len(self.calls), 1)
            self.clock.now += scanner.DEX_CACHE_TTL_SECONDS - 1
            self.client.token_profiles_latest()
            self.assertEqual(len(self.calls), 1)
            self.clock.now += 2  # past the 120s TTL
            self.client.token_profiles_latest()
            self.assertEqual(len(self.calls), 2)
            scanner.clear_dex_cache()  # bypassable
            self.client.token_profiles_latest()
            self.assertEqual(len(self.calls), 3)

    def test_cache_is_per_endpoint_and_failures_not_cached(self):
        state = {"fail": True}

        def fake(url, timeout=20):
            self.calls.append(url)
            if url.endswith("/token-boosts/latest/v1"):
                return [BOOST_B]
            if state["fail"]:
                raise RuntimeError("down")
            return [PROFILE_A]

        with mock.patch.object(scanner, "http_get_json", fake):
            self.assertEqual(self.client.token_profiles_latest(), [])
            state["fail"] = False
            # Failure was not cached: immediate retry succeeds.
            self.assertEqual(len(self.client.token_profiles_latest()), 1)
            self.assertEqual(len(self.client.token_boosts_latest()), 1)
            self.assertEqual(len(self.calls), 3)

    def test_cached_payload_not_mutated_by_caller(self):
        with mock.patch.object(scanner, "http_get_json",
                               self._http({"/token-profiles/latest/v1": [dict(PROFILE_A)]})):
            first = self.client.token_profiles_latest()
            first[0]["tokenAddress"] = "MUTATED"
            second = self.client.token_profiles_latest()
        self.assertEqual(second[0]["tokenAddress"], MINT_A)


# -------------------------------------------------------- enrichment ----

class TestEnrichmentIndex(unittest.TestCase):
    def test_profile_fields_and_link_cleaning(self):
        index = scanner.build_enrichment_index([PROFILE_A, PROFILE_BASE], [])
        self.assertNotIn("0xBASE", index)  # non-Solana ignored
        enr = index[MINT_A]
        self.assertTrue(enr["has_profile"])
        self.assertFalse(enr["boosted"])
        self.assertIsNone(enr["boost_total"])
        self.assertEqual(enr["icon_url"], PROFILE_A["icon"])
        self.assertEqual(enr["header_url"], PROFILE_A["header"])
        self.assertEqual(enr["description"], "A profiled meme coin.")
        self.assertEqual(enr["links"], [
            {"type": "twitter", "url": "https://x.com/profilea"},
            {"type": None, "url": "https://profilea.example.com"},
        ])  # non-http link dropped, missing type -> None

    def test_boost_bare_icon_id_rejected(self):
        index = scanner.build_enrichment_index([], [BOOST_C])
        enr = index[MINT_C]
        self.assertFalse(enr["has_profile"])
        self.assertTrue(enr["boosted"])
        self.assertEqual(enr["boost_total"], 100)
        self.assertIsNone(enr["icon_url"])  # bare ID never passes
        self.assertEqual(enr["header_url"], BOOST_C["header"])  # URL ok

    def test_profile_wins_boost_fills_and_total_is_max(self):
        index = scanner.build_enrichment_index(
            [PROFILE_B_RECENT], [BOOST_B, BOOST_B_TOP])
        enr = index[MINT_B]
        self.assertTrue(enr["has_profile"])
        self.assertTrue(enr["boosted"])
        self.assertEqual(enr["boost_total"], 900)  # max across feeds
        self.assertEqual(enr["icon_url"], PROFILE_B_RECENT["icon"])
        # Profile had no header; boost header (a URL) fills the gap.
        self.assertEqual(enr["header_url"], BOOST_B["header"])
        self.assertEqual(len(enr["description"]), 200)  # truncated ~200
        self.assertTrue(enr["description"].endswith("…"))

    def test_defaults_and_bool_total_rejected(self):
        self.assertEqual(scanner.default_enrichment(), {
            "icon_url": None, "header_url": None, "description": None,
            "links": [], "has_profile": False, "boosted": False,
            "boost_total": None})
        index = scanner.build_enrichment_index(
            [], [dict(BOOST_C, totalAmount=True)])
        self.assertIsNone(index[MINT_C]["boost_total"])


# ------------------------------------------------------------- scanner ----

class FakeExtrasClient:
    """LiveClient stand-in WITH the DexScreener-extra feeds."""

    def __init__(self, latest=(), recent=(), boosts_latest=(), boosts_top=(),
                 fail_recent=False, fail_boosts=False):
        self.latest = list(latest)
        self.recent = list(recent)
        self.boosts_latest = list(boosts_latest)
        self.boosts_top = list(boosts_top)
        self.fail_recent = fail_recent
        self.fail_boosts = fail_boosts

    def token_profiles_latest(self):
        return self.latest

    def token_profiles_recent(self):
        if self.fail_recent:
            raise RuntimeError("recent down")
        return self.recent

    def token_boosts_latest(self):
        if self.fail_boosts:
            raise RuntimeError("boosts down")
        return self.boosts_latest

    def token_boosts_top(self):
        if self.fail_boosts:
            raise RuntimeError("boosts down")
        return self.boosts_top

    def token_pairs(self, mint):
        return [make_pair(mint)]

    def rugcheck(self, mint):
        return make_rug()


class TestScanDiscovery(unittest.TestCase):
    def test_merge_dedupe_seen_and_enrichment(self):
        client = FakeExtrasClient(
            latest=[PROFILE_A, PROFILE_BASE,
                    dict(PROFILE_A, tokenAddress=SEEN_MINT)],
            recent=[PROFILE_A, PROFILE_B_RECENT],  # A duplicated
            boosts_latest=[BOOST_B],
            boosts_top=[BOOST_B_TOP, BOOST_C],
        )
        state = fresh_state()
        state["seen_mints"][SEEN_MINT] = "2026-12-12T00:00:00Z"
        cands = scanner.scan_once(fresh_cfg(), state, client)
        by_mint = {c["mint"]: c for c in cands}
        # A + B discovered once each; seen/base skipped; boost-only C
        # is NOT discovered (paid promotion never discovers).
        self.assertEqual(sorted(by_mint), sorted([MINT_A, MINT_B]))
        self.assertEqual(by_mint[MINT_A]["source"], "dexscreener")
        self.assertTrue(by_mint[MINT_A]["has_profile"])
        self.assertFalse(by_mint[MINT_A]["boosted"])
        self.assertEqual(by_mint[MINT_A]["icon_url"], PROFILE_A["icon"])
        b = by_mint[MINT_B]
        self.assertTrue(b["has_profile"])  # found via recent-updates
        self.assertTrue(b["boosted"])
        self.assertEqual(b["boost_total"], 900)
        self.assertIn(MINT_A, state["seen_mints"])
        self.assertIn(MINT_B, state["seen_mints"])
        # Radar got the signals: A has the +3 component, B nets 0 and
        # carries the boost caution reason.
        a_names = [c["name"] for c in by_mint[MINT_A]["radar_components"]]
        self.assertIn("dex_profile", a_names)
        self.assertIn(rug_radar.BOOST_REASON_FA, b["radar_reasons"])

    def test_feed_errors_fail_soft(self):
        client = FakeExtrasClient(latest=[PROFILE_A], fail_recent=True,
                                  fail_boosts=True)
        cands = scanner.scan_once(fresh_cfg(), fresh_state(), client)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["mint"], MINT_A)
        self.assertTrue(cands[0]["has_profile"])
        self.assertFalse(cands[0]["boosted"])

    def test_legacy_client_defaults_and_seven_components(self):
        class LegacyClient:
            def latest_profiles(self):
                return [{"chainId": "solana", "tokenAddress": MINT_A}]

            def token_pairs(self, mint):
                return [make_pair(mint)]

            def rugcheck(self, mint):
                return make_rug()

        cands = scanner.scan_once(fresh_cfg(), fresh_state(), LegacyClient())
        self.assertEqual(len(cands), 1)
        cand = cands[0]
        for key, default in scanner.default_enrichment().items():
            self.assertEqual(cand[key], default, key)
        self.assertEqual(len(cand["radar_components"]), 7)

    def test_error_candidate_carries_enrichment(self):
        class NoPairClient(FakeExtrasClient):
            def token_pairs(self, mint):
                return []

        client = NoPairClient(latest=[PROFILE_A])
        cands = scanner.scan_once(fresh_cfg(), fresh_state(), client)
        self.assertEqual(len(cands), 1)
        self.assertIn("error", cands[0])
        self.assertTrue(cands[0]["has_profile"])
        self.assertEqual(cands[0]["icon_url"], PROFILE_A["icon"])


# --------------------------------------------------------------- radar ----

class TestRadarAdjustment(unittest.TestCase):
    def setUp(self):
        self.pair = make_pair()   # liquidity 6k, activity mid
        self.rug = make_rug()
        self.base = rug_radar.score_token(self.pair, self.rug)

    def test_defaults_unchanged(self):
        self.assertEqual(len(self.base["components"]), 7)
        self.assertEqual(self.base["profile_bonus"], 0)
        self.assertEqual(self.base["boost_penalty"], 0)
        self.assertEqual(sum(c["points"] for c in self.base["components"]),
                         self.base["score"])

    def test_profile_bonus_plus_three(self):
        r = rug_radar.score_token(self.pair, self.rug, has_profile=True)
        self.assertEqual(r["score"], self.base["score"] + 3)
        self.assertEqual(r["profile_bonus"], 3)
        comp = next(c for c in r["components"] if c["name"] == "dex_profile")
        self.assertEqual((comp["points"], comp["max"]), (3, 3))
        self.assertEqual(sum(c["points"] for c in r["components"]), r["score"])

    def test_boost_caution_never_increases_score(self):
        for pair, rug in ((self.pair, self.rug), (None, None),
                          (make_pair(liquidity=90000.0, volume=50000.0,
                                     buys=100), self.rug)):
            plain = rug_radar.score_token(pair, rug)
            boosted = rug_radar.score_token(pair, rug, boosted=True,
                                            boost_total=500)
            self.assertLessEqual(boosted["score"], plain["score"])
            self.assertIn(rug_radar.BOOST_REASON_FA, boosted["reasons"])
            self.assertEqual(boosted["boost_penalty"], -3)
        r = rug_radar.score_token(self.pair, self.rug, boosted=True,
                                  boost_total=500)
        self.assertEqual(r["score"], self.base["score"] - 3)
        comp = next(c for c in r["components"] if c["name"] == "dex_boost")
        self.assertEqual(comp["points"], -3)
        self.assertIn("500", comp["detail"])

    def test_profile_plus_boost_nets_zero_and_clamps(self):
        r = rug_radar.score_token(self.pair, self.rug, has_profile=True,
                                  boosted=True, boost_total=10)
        self.assertEqual(r["score"], self.base["score"])
        perfect_pair = make_pair(liquidity=90000.0, volume=50000.0, buys=100)
        perfect = rug_radar.score_token(perfect_pair, self.rug)
        self.assertEqual(perfect["score"], 100)
        capped = rug_radar.score_token(perfect_pair, self.rug,
                                       has_profile=True)
        self.assertEqual(capped["score"], 100)  # clamped, band unchanged
        self.assertEqual(capped["band"], "safe")
        floored = rug_radar.score_token(None, None, boosted=True)
        self.assertEqual(floored["score"], 0)

    def test_score_mint_lookup_and_explicit_override(self):
        client = FakeExtrasClient(latest=[PROFILE_A], boosts_latest=[])
        result = rug_radar.score_mint(client, MINT_A)
        self.assertTrue(result["has_profile"])
        self.assertEqual(result["icon_url"], PROFILE_A["icon"])
        self.assertEqual(result["score"], self.base["score"] + 3)
        # Explicit params win over the lookup.
        forced = rug_radar.score_mint(client, MINT_A, has_profile=False,
                                      boosted=True, boost_total=42)
        self.assertFalse(forced["has_profile"])
        self.assertTrue(forced["boosted"])
        self.assertEqual(forced["boost_total"], 42)
        self.assertEqual(forced["score"], self.base["score"] - 3)

    def test_score_mint_legacy_client_unchanged(self):
        class LegacyClient:
            def token_pairs(self, mint):
                return [make_pair(mint)]

            def rugcheck(self, mint):
                return make_rug()

        result = rug_radar.score_mint(LegacyClient(), MINT_A)
        self.assertEqual(result["score"], self.base["score"])
        self.assertFalse(result["has_profile"])
        self.assertIsNone(result["icon_url"])
        self.assertEqual(result["links"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
