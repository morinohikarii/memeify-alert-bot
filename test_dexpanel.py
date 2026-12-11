"""DexScreener panel-enrichment tests — run: python3 test_dexpanel.py

Covers /api/metas parsing + cache, /api/token profile/orders enrichment
(state-first, then mocked DexScreener), and shape stability for old
records. No network: every fetch is injected; state is in-memory only
(data/state.json is never touched).
"""

import os
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "panel"))

import panel  # noqa: E402

MINT = "CsM7CnSdYpwxZd3AZgd4jz9kUjTtiG7WBfh86s42pump"
POOL = "6Pn2pzYnkNC4d3J4uMbfyYN8KAHDgzZUANeK9ckeBtLJ"
CFG = {"paper": {"starting_balance_usd": 110.0}}
ICON = "https://cdn.dexscreener.com/cms/images/icon.png"


def sample_pair():
    return {
        "chainId": "solana", "dexId": "pumpfun", "pairAddress": POOL,
        "baseToken": {"address": MINT, "name": "PO", "symbol": "PO"},
        "priceUsd": "0.00002839",
        "priceChange": {"m5": 1.5, "h1": -2.0, "h6": 10.0, "h24": 42.0},
        "volume": {"h24": 12345.0}, "liquidity": {"usd": 9876.0},
        "marketCap": 28390.0, "fdv": 28390.0,
        "txns": {"h24": {"buys": 120, "sells": 80}},
        "url": "https://dexscreener.com/solana/" + POOL,
    }


class FakeClient:
    def token_pairs(self, mint):
        return [sample_pair()]


def metas_fixture(n=12):
    return [{
        "name": f"Meta {i}", "slug": f"meta-{i}",
        "description": "d", "icon": {"type": "emoji", "value": "🏆"},
        "marketCap": 1_000_000 + i, "liquidity": 5000,
        "volume": 777_000, "tokenCount": 42 + i,
        "marketCapChange": {"m5": 0.01, "h1": 0.02, "h6": -0.03,
                            "h24": 0.098},
        "marketCapDelta": {"h24": 1234},
    } for i in range(n)]


class DexTestCase(unittest.TestCase):
    def setUp(self):
        panel._dex_cache.clear()

    def tearDown(self):
        panel._dex_cache.clear()


class MetasTests(DexTestCase):
    def test_parse_fraction_to_pct_and_top_n(self):
        rows = panel.parse_metas(metas_fixture(12))
        self.assertEqual(len(rows), 8)  # top ~8
        self.assertEqual(rows[0], {
            "name": "Meta 0", "emoji": "🏆", "market_cap": 1_000_000.0,
            "market_cap_change_h24_pct": 9.8, "token_count": 42,
            "volume": 777_000.0})

    def test_parse_defensive(self):
        self.assertEqual(panel.parse_metas(None), [])
        self.assertEqual(panel.parse_metas({"metas": []}), [])
        rows = panel.parse_metas([
            {"name": "NoIcon", "marketCap": "x", "tokenCount": None,
             "volume": {"h24": 55}, "marketCapChange": {"h24": -0.5}},
            {"slug": "nameless"}, "junk", 42,
        ])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["emoji"], "")
        self.assertIsNone(rows[0]["market_cap"])
        self.assertIsNone(rows[0]["token_count"])
        self.assertEqual(rows[0]["volume"], 55.0)
        self.assertEqual(rows[0]["market_cap_change_h24_pct"], -50.0)

    def test_payload_fail_soft_and_cache(self):
        calls = []

        def boom(url, timeout):
            calls.append(url)
            raise RuntimeError("dex down")

        payload = panel.metas_payload(fetch_json=boom, now=1000.0)
        self.assertEqual(payload, {"ok": True, "metas": []})

        def ok(url, timeout):
            calls.append(url)
            self.assertIn("/metas/trending/v1", url)
            return metas_fixture(3)

        first = panel.metas_payload(fetch_json=ok, now=1000.0)
        second = panel.metas_payload(fetch_json=ok, now=1000.0 + 60)
        self.assertEqual(len(first["metas"]), 3)
        self.assertEqual(first, second)
        self.assertEqual(len(calls), 2)  # boom + one real fetch, then cache
        # past the ~120s TTL it refetches
        panel.metas_payload(fetch_json=ok, now=1000.0 + panel.METAS_TTL + 1)
        self.assertEqual(len(calls), 3)
        # upstream failure after success serves the stale copy
        stale = panel.metas_payload(fetch_json=boom,
                                    now=1000.0 + panel.METAS_TTL + 999)
        self.assertEqual(len(stale["metas"]), 3)


class ProfileTests(DexTestCase):
    def test_state_profile_wins_no_fetch(self):
        state = {"recent_scores": [{
            "mint": MINT, "symbol": "PO", "score": 83,
            "icon_url": ICON, "header_url": "https://cdn.dexscreener.com/h.png",
            "description": "  hello  ",
            "links": [{"type": "twitter", "url": "https://x.com/po"},
                      {"type": "evil", "url": "javascript:alert(1)"}],
            "has_profile": True, "boosted": True, "boost_total": 500,
        }], "recent_alerts": []}

        def no_fetch(url, timeout):
            self.fail("state enrichment must not fetch")

        profile = panel.token_profile(state, MINT, fetch_json=no_fetch)
        self.assertEqual(profile["icon_url"], ICON)
        self.assertEqual(profile["description"], "hello")
        self.assertEqual(profile["links"],
                         [{"type": "twitter", "url": "https://x.com/po"}])
        self.assertTrue(profile["has_profile"])
        self.assertTrue(profile["boosted"])
        self.assertEqual(profile["boost_total"], 500.0)

    def test_old_records_empty_profile_no_network(self):
        state = {"recent_scores": [{"mint": MINT, "score": 10}],
                 "recent_alerts": [{"mint": MINT, "symbol": "PO"}]}
        self.assertIsNone(panel.state_profile(state, MINT))
        profile = panel.token_profile(state, MINT)  # no fetcher supplied
        self.assertEqual(profile, panel.empty_profile())

    def test_fetch_profile_and_boost_match(self):
        calls = []

        def fake(url, timeout):
            calls.append(url)
            if "token-profiles" in url:
                return [
                    {"chainId": "ethereum", "tokenAddress": MINT,
                     "icon": "https://cdn.dexscreener.com/wrong.png"},
                    {"chainId": "solana", "tokenAddress": MINT,
                     "icon": ICON, "header": "https://cdn.dexscreener.com/h.png",
                     "description": "desc",
                     "links": [{"url": "https://example.com"}]},
                ]
            if "token-boosts" in url:
                return [{"chainId": "solana", "tokenAddress": MINT,
                         "amount": 100, "totalAmount": 900}]
            raise AssertionError(url)

        profile = panel.token_profile({}, MINT, fetch_json=fake, now=500.0)
        self.assertEqual(profile["icon_url"], ICON)
        self.assertTrue(profile["has_profile"])
        self.assertTrue(profile["boosted"])
        self.assertEqual(profile["boost_total"], 900.0)
        self.assertEqual(profile["links"],
                         [{"type": "", "url": "https://example.com"}])
        # second call inside TTL: both endpoints served from cache
        panel.token_profile({}, MINT, fetch_json=fake, now=560.0)
        self.assertEqual(len(calls), 2)

    def test_fetch_profile_fail_soft(self):
        def boom(url, timeout):
            raise RuntimeError("down")

        profile = panel.token_profile({}, MINT, fetch_json=boom, now=1.0)
        self.assertEqual(profile, panel.empty_profile())


class OrdersTests(DexTestCase):
    def test_counts_cache_and_fail_soft(self):
        calls = []

        def fake(url, timeout):
            calls.append(url)
            self.assertIn("/orders/v1/solana/" + MINT, url)
            return {"orders": [{"type": "tokenProfile"}, {"type": "x"}],
                    "boosts": [{"amount": 100}]}

        self.assertEqual(panel.token_orders(MINT, fetch_json=fake, now=10.0),
                         {"orders_count": 2, "boosts_count": 1})
        panel.token_orders(MINT, fetch_json=fake, now=10.0 + 299)
        self.assertEqual(len(calls), 1)  # ~300s per-mint cache
        panel.token_orders(MINT, fetch_json=fake,
                           now=10.0 + panel.ORDERS_TTL + 1)
        self.assertEqual(len(calls), 2)

    def test_orders_none_without_fetcher_or_on_failure(self):
        self.assertIsNone(panel.token_orders(MINT))
        self.assertIsNone(panel.parse_orders("junk"))
        self.assertEqual(panel.parse_orders({}),
                         {"orders_count": 0, "boosts_count": 0})

        def boom(url, timeout):
            raise RuntimeError("down")

        self.assertIsNone(panel.token_orders(MINT, fetch_json=boom, now=1.0))


class TokenPayloadShapeTests(DexTestCase):
    def test_shape_stable_old_state(self):
        state = {"recent_scores": [{"mint": MINT, "symbol": "PO",
                                    "score": 83, "components": []}],
                 "recent_alerts": []}
        code, payload = panel.token_payload(CFG, state, MINT,
                                            client=FakeClient())
        self.assertEqual(code, 200)
        self.assertEqual(payload["profile"], panel.empty_profile())
        self.assertIsNone(payload["orders"])
        self.assertEqual(payload["meta"]["symbol"], "PO")
        self.assertIsNone(payload["my_position"])

    def test_shape_with_mocked_dex_fetch(self):
        def fake(url, timeout):
            if "token-profiles" in url:
                return [{"chainId": "solana", "tokenAddress": MINT,
                         "icon": ICON, "description": "d", "links": []}]
            if "token-boosts" in url:
                return []
            if "/orders/" in url:
                return {"orders": [{}], "boosts": []}
            raise AssertionError(url)

        code, payload = panel.token_payload(
            CFG, {"recent_scores": [], "recent_alerts": []}, MINT,
            client=FakeClient(), dex_fetch=fake, now=42.0)
        self.assertEqual(code, 200)
        self.assertEqual(payload["profile"]["icon_url"], ICON)
        self.assertFalse(payload["profile"]["boosted"])
        self.assertEqual(payload["orders"],
                         {"orders_count": 1, "boosts_count": 0})


class EnrichmentMapTests(DexTestCase):
    def test_enrichment_by_mint_newest_wins(self):
        state = {
            "recent_scores": [{"mint": MINT, "icon_url": ICON,
                               "boosted": False}],
            "recent_alerts": [{"mint": MINT, "boosted": True,
                               "boost_total": 250},
                              {"mint": "OtherMint1111111111111111111111111111111",
                               "symbol": "X"}],
        }
        enrich = panel.enrichment_by_mint(state)
        self.assertEqual(enrich[MINT], {"icon_url": ICON, "boosted": True,
                                        "boost_total": 250.0})
        self.assertNotIn("OtherMint1111111111111111111111111111111", enrich)
        self.assertEqual(panel.enrichment_by_mint({}), {})


class StaticAssetTests(unittest.TestCase):
    def test_pages_and_js(self):
        base = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "panel")
        for name, needles in (
                ("index.html", ['id="metas-section"', 'id="metas-list"']),
                ("app.html", ['id="metas-section"', 'id="metas-list"']),
                ("token.html", ['id="tok-profile"', 'id="tok-icon"',
                                'id="tok-header"'])):
            with open(os.path.join(base, name), encoding="utf-8") as f:
                html = f.read()
            for needle in needles:
                self.assertIn(needle, html, name)
        for name, needles in (
                ("dashboard.js", ["/api/metas", "metas_h", "boosted_title",
                                  "tokenIcon", "boostBadge"]),
                ("chart.js", ["boosted_badge", "paid_orders",
                              "renderProfile", "link_website"])):
            with open(os.path.join(base, "static", name),
                      encoding="utf-8") as f:
                js = f.read()
            for needle in needles:
                self.assertIn(needle, js, name)
        node = shutil.which("node")
        if not node:
            self.skipTest("node not available")
        for name in ("chart.js", "dashboard.js"):
            proc = subprocess.run(
                [node, "--check", os.path.join(base, "static", name)],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
