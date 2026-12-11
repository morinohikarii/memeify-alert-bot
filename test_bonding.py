"""Bonding-curve filter tests — run with: python3 test_bonding.py

Covers the 2026-12-12 fix: fresh pump.fun bonding-curve coins were
rejected by scanner.run_filters because (a) RugCheck reports the market
as "pump_fun", not "pump_fun_amm", (b) the curve account itself is the
~84% top holder, and (c) DexScreener reports no USD liquidity for curve
pairs. Synthetic payloads mirror the real shapes in fixtures/
(rugcheck_risky_token.json is the live MDAQ curve coin: marketType
pump_fun, curve holder 83.94% via owner == market pubkey, liquidity
None, RugCheck totalMarketLiquidity $1,773).

No network, no state writes: run_filters/score_token are pure.
"""

import copy
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import rug_radar
import scanner
import storage

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")

CURVE = "CurveAccount1111111111111111111111111111111"
CURVE_TOKEN_ACCT = "CurveTokenAcct11111111111111111111111111111"
WHALE = "WhaleWallet11111111111111111111111111111111"
PERSON = "PersonWallet1111111111111111111111111111111"


def load_fixture(name):
    with open(os.path.join(FIX, name), "r", encoding="utf-8") as f:
        return json.load(f)


def fresh_config():
    cfg = storage.load_config()
    cfg["filters"]["min_smart_wallets"] = 0
    return cfg


def verdict(verdicts, name):
    return next(v for v in verdicts if v["name"] == name)


def component(result, name):
    return next(c for c in result["components"] if c["name"] == name)


def curve_pair(**over):
    """DexScreener pair for a fresh curve coin: liquidity None (no key)."""
    pair = {
        "chainId": "solana",
        "dexId": "pumpfun",
        "pairAddress": CURVE,
        "baseToken": {"address": "FreshMint111111111111111111111111111111pump",
                      "name": "Fresh", "symbol": "FRESH"},
        "priceUsd": "0.00003000",
        "volume": {"m5": 8000.0, "h1": 20000.0},
        "txns": {"m5": {"buys": 60, "sells": 20}},
        "marketCap": 45000.0,
        "fdv": 45000.0,
        # no "liquidity" key at all — exactly like the live fixture
    }
    pair.update(over)
    return pair


def curve_rug(**over):
    """RugCheck report for a fresh curve coin (MDAQ-shaped)."""
    rug = {
        "mintAuthority": None,
        "freezeAuthority": None,
        "rugged": False,
        "lockers": {},
        "graphInsidersDetected": 0,
        "totalMarketLiquidity": 12000.0,
        "markets": [{
            "pubkey": CURVE,
            "marketType": "pump_fun",
            "liquidityA": CURVE_TOKEN_ACCT,
            "liquidityB": CURVE,
            "liquidityAAccount": {"owner": CURVE},
            "liquidityBAccount": {"owner": CURVE},
        }],
        "topHolders": [
            # the bonding curve itself — owner is the market pubkey
            {"address": "CurveHeldAcct111111111111111111111111111111",
             "owner": CURVE, "pct": 83.94, "insider": False},
            {"address": "PersonAcct111111111111111111111111111111111",
             "owner": PERSON, "pct": 8.40, "insider": False},
            {"address": "PersonAcct222222222222222222222222222222222",
             "owner": "PersonWallet2222222222222222222222222222222",
             "pct": 2.79, "insider": False},
        ],
    }
    rug.update(over)
    return rug


def amm_pair(liquidity_usd=30000.0, **over):
    pair = curve_pair(dexId="pumpswap",
                      liquidity={"usd": liquidity_usd} if liquidity_usd is not None else None)
    pair.update(over)
    return pair


def amm_rug(top_pct=8.40, **over):
    """Migrated AMM coin whose largest holder is a person."""
    rug = curve_rug()
    rug["markets"] = [{
        "pubkey": "AmmPool111111111111111111111111111111111111",
        "marketType": "pump_fun_amm",
        "liquidityA": "AmmTokenAcct1111111111111111111111111111111",
        "liquidityB": "AmmQuoteAcct1111111111111111111111111111111",
        "liquidityAAccount": {"owner": "AmmPool111111111111111111111111111111111111"},
        "liquidityBAccount": {"owner": "AmmPool111111111111111111111111111111111111"},
    }]
    rug["topHolders"] = [
        {"address": "WhaleAcct11111111111111111111111111111111111",
         "owner": WHALE, "pct": top_pct, "insider": False},
        {"address": "PersonAcct111111111111111111111111111111111",
         "owner": PERSON, "pct": 3.0, "insider": False},
    ]
    rug.update(over)
    return rug


class TestBondingCurveFilters(unittest.TestCase):
    def setUp(self):
        self.cfg = fresh_config()

    def test_fresh_curve_coin_passes_all_filters(self):
        # The MDAQ-shaped case, with real curve depth ($12k proxy).
        passed, verdicts = scanner.run_filters(self.cfg, curve_pair(), curve_rug())
        self.assertTrue(passed, [v for v in verdicts if not v["passed"]])
        self.assertTrue(verdict(verdicts, "lp_safe")["passed"])
        conc = verdict(verdicts, "concentration")
        self.assertTrue(conc["passed"])
        self.assertIn("8.40%", conc["detail"])          # largest person
        self.assertIn("excl. bonding curve", conc["detail"])
        size = verdict(verdicts, "size_guard")
        self.assertTrue(size["passed"])
        self.assertIn("bonding curve", size["detail"])
        self.assertIn("n/a", size["detail"])

    def test_real_mdaq_fixture_curve_verdicts_pass_but_tiny_liquidity_fails(self):
        # Honest live finding: the three bonding-curve verdicts now
        # pass on the real fixture, but its RugCheck market liquidity
        # proxy is $1,773 < $5,000 minimum, so size_guard still fails
        # and the coin overall still does not pass (test_inventions
        # relies on this). Genuinely tiny, not just unreported.
        pair = load_fixture("dexscreener_risky_token.json")
        rug = load_fixture("rugcheck_risky_token.json")
        passed, verdicts = scanner.run_filters(self.cfg, pair, rug)
        self.assertTrue(verdict(verdicts, "lp_safe")["passed"])
        conc = verdict(verdicts, "concentration")
        self.assertTrue(conc["passed"], conc)
        self.assertIn("8.40%", conc["detail"])
        size = verdict(verdicts, "size_guard")
        self.assertFalse(size["passed"])
        self.assertIn("bonding curve", size["detail"])
        self.assertFalse(passed)

    def test_curve_coin_without_liquidity_proxy_passes_size_guard(self):
        rug = curve_rug()
        del rug["totalMarketLiquidity"]
        passed, verdicts = scanner.run_filters(self.cfg, curve_pair(), rug)
        self.assertTrue(passed, [v for v in verdicts if not v["passed"]])
        self.assertIn("no proxy data", verdict(verdicts, "size_guard")["detail"])

    def test_curve_coin_tiny_proxy_liquidity_fails(self):
        rug = curve_rug(totalMarketLiquidity=900.0)
        passed, verdicts = scanner.run_filters(self.cfg, curve_pair(), rug)
        self.assertFalse(passed)
        self.assertFalse(verdict(verdicts, "size_guard")["passed"])

    def test_whale_next_to_curve_still_fails_concentration(self):
        # Curve excluded, but a real 84% person next to it must fail:
        # pool identifiers exist, so no presumption is made.
        rug = curve_rug()
        rug["topHolders"][1]["pct"] = 84.0
        rug["topHolders"][1]["owner"] = WHALE
        passed, verdicts = scanner.run_filters(self.cfg, curve_pair(), rug)
        self.assertFalse(passed)
        self.assertFalse(verdict(verdicts, "concentration")["passed"])

    def test_presumed_curve_when_no_pool_identifier_in_payload(self):
        # Partial credit: pump_fun market present but stripped of every
        # pool identifier — the 83.94% holder is presumed to be the
        # curve (detail says unverified) and the next holder is judged.
        rug = curve_rug()
        rug["markets"] = [{"marketType": "pump_fun"}]
        passed, verdicts = scanner.run_filters(self.cfg, curve_pair(), rug)
        self.assertTrue(passed, [v for v in verdicts if not v["passed"]])
        conc = verdict(verdicts, "concentration")
        self.assertIn("presuming", conc["detail"])
        self.assertIn("unverified", conc["detail"])

    def test_pool_flagged_holder_excluded(self):
        rug = curve_rug()
        rug["markets"] = [{"marketType": "pump_fun"}]
        rug["topHolders"][0]["isBondingCurve"] = True
        passed, verdicts = scanner.run_filters(self.cfg, curve_pair(), rug)
        self.assertTrue(passed, [v for v in verdicts if not v["passed"]])
        self.assertIn("excl. bonding curve",
                      verdict(verdicts, "concentration")["detail"])


class TestProtectionKept(unittest.TestCase):
    def setUp(self):
        self.cfg = fresh_config()

    def test_amm_whale_84pct_fails_top_holder(self):
        passed, verdicts = scanner.run_filters(
            self.cfg, amm_pair(), amm_rug(top_pct=84.0))
        self.assertFalse(passed)
        conc = verdict(verdicts, "concentration")
        self.assertFalse(conc["passed"])
        self.assertIn("84.00%", conc["detail"])

    def test_amm_explicit_tiny_liquidity_fails(self):
        passed, verdicts = scanner.run_filters(
            self.cfg, amm_pair(liquidity_usd=250.0), amm_rug())
        self.assertFalse(passed)
        self.assertFalse(verdict(verdicts, "size_guard")["passed"])

    def test_amm_missing_liquidity_fails_closed(self):
        # None liquidity only earns credit on a confirmed curve.
        passed, verdicts = scanner.run_filters(
            self.cfg, amm_pair(liquidity_usd=None), amm_rug())
        self.assertFalse(passed)
        size = verdict(verdicts, "size_guard")
        self.assertFalse(size["passed"])
        self.assertEqual(size["detail"], "no liquidity data")

    def test_curve_coin_live_freeze_authority_still_fails(self):
        rug = curve_rug(freezeAuthority="LiveFreeze1111111111111111111111111111111")
        passed, verdicts = scanner.run_filters(self.cfg, curve_pair(), rug)
        self.assertFalse(passed)
        self.assertFalse(verdict(verdicts, "freeze_revoked")["passed"])

    def test_curve_coin_live_mint_authority_still_fails(self):
        rug = curve_rug(mintAuthority="LiveMint111111111111111111111111111111111")
        passed, verdicts = scanner.run_filters(self.cfg, curve_pair(), rug)
        self.assertFalse(passed)
        self.assertFalse(verdict(verdicts, "mint_revoked")["passed"])

    def test_curve_coin_insiders_still_fail(self):
        rug = curve_rug(graphInsidersDetected=3)
        passed, verdicts = scanner.run_filters(self.cfg, curve_pair(), rug)
        self.assertFalse(passed)
        self.assertFalse(verdict(verdicts, "concentration")["passed"])

    def test_rugged_flag_fails_lp_safe(self):
        rug = curve_rug(rugged=True)
        passed, verdicts = scanner.run_filters(self.cfg, curve_pair(), rug)
        self.assertFalse(passed)
        self.assertFalse(verdict(verdicts, "lp_safe")["passed"])

    def test_no_market_no_lockers_still_fails_lp_safe(self):
        rug = curve_rug(markets=[])
        passed, verdicts = scanner.run_filters(self.cfg, curve_pair(), rug)
        self.assertFalse(passed)
        self.assertFalse(verdict(verdicts, "lp_safe")["passed"])


class TestRadarAgreement(unittest.TestCase):
    def test_curve_coin_score_not_tanked_by_curve_holder(self):
        r = rug_radar.score_token(curve_pair(), curve_rug())
        conc = component(r, "concentration")
        self.assertEqual(conc["points"], 12)  # 8.40% person, not 83.94%
        self.assertIn("8.40%", conc["detail"])
        self.assertIn("excluded 1 pool account", conc["detail"])
        self.assertEqual(component(r, "lp_safe")["points"], 12)   # pump_fun
        self.assertEqual(component(r, "liquidity")["points"], 5)  # curve n/a
        self.assertGreaterEqual(r["score"], 80)
        self.assertEqual(r["band"], "safe")

    def test_real_mdaq_radar_unchanged(self):
        r = rug_radar.score_token(load_fixture("dexscreener_risky_token.json"),
                                  load_fixture("rugcheck_risky_token.json"))
        self.assertEqual(r["score"], 84)
        self.assertEqual(r["band"], "safe")

    def test_amm_missing_liquidity_scores_zero(self):
        r = rug_radar.score_token(amm_pair(liquidity_usd=None), amm_rug())
        self.assertEqual(component(r, "liquidity")["points"], 0)

    def test_amm_whale_scores_zero_concentration(self):
        r = rug_radar.score_token(amm_pair(), amm_rug(top_pct=84.0))
        self.assertEqual(component(r, "concentration")["points"], 0)

    def test_rugged_flag_zeroes_lp_component(self):
        r = rug_radar.score_token(curve_pair(), curve_rug(rugged=True))
        self.assertEqual(component(r, "lp_safe")["points"], 0)
        self.assertTrue(any("rugged" in x for x in r["reasons"]))

    def test_component_shape_unchanged(self):
        r = rug_radar.score_token(curve_pair(), curve_rug())
        self.assertEqual([c["name"] for c in r["components"]],
                         ["mint_revoked", "freeze_revoked", "lp_safe",
                          "concentration", "insiders", "liquidity", "activity"])
        self.assertEqual(sum(c["points"] for c in r["components"]), r["score"])
        self.assertEqual(r["max_score"], 100)


class TestHelpers(unittest.TestCase):
    def test_pool_accounts_bonding_only_vs_all(self):
        rug = copy.deepcopy(load_fixture("rugcheck_risky_token.json"))
        bonding = scanner.pool_accounts(rug, types=("pump_fun",))
        self.assertIn(rug["markets"][0]["pubkey"], bonding)
        self.assertIn(rug["markets"][0]["liquidityA"], bonding)
        # AMM market ids are not collected under a bonding-only filter
        amm = amm_rug()
        self.assertEqual(scanner.pool_accounts(amm, types=("pump_fun",)), set())
        self.assertTrue(scanner.pool_accounts(amm))

    def test_is_bonding_curve_signals(self):
        self.assertTrue(scanner.is_bonding_curve(curve_rug(), None))
        self.assertTrue(scanner.is_bonding_curve(None, curve_pair()))
        self.assertFalse(scanner.is_bonding_curve(amm_rug(), amm_pair()))
        self.assertFalse(scanner.is_bonding_curve(None, None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
