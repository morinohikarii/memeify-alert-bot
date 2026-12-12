"""Memeify v2 tests — on-chain pump.fun listener.

Run with: python3 test_pump_listener.py

Uses REAL RPC responses saved in fixtures/ (captured live from
solana-rpc.publicnode.com via the SG server on 2026-12-10) plus a fake
RPC client, so no network is needed. A synthetic create transaction is
built byte-by-byte only to exercise the create-detection logic; the
discriminator and account layout it uses were verified against the
public pump.fun IDL (create 181ec828051c0777, create_v2 d6904cec5f8b31b4)
and against live buy/sell traffic.
"""

import base64
import copy
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pump_listener as pl
import scanner
import storage

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
PUMP = pl.PUMP_PROGRAM_ID


def load_fixture(name):
    with open(os.path.join(FIX, name), "r", encoding="utf-8") as f:
        return json.load(f)


def fresh_config():
    cfg = storage.load_config()
    cfg["filters"]["min_smart_wallets"] = 0
    return cfg


def fresh_state():
    return {"seen_mints": {}, "positions": [], "trades": [],
            "balance_usd": 110.0, "alerts_on": True, "total_alerts": 0,
            "pump": {"last_signature": None, "seen_signatures": []}}


def _shortvec(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _borsh_str(text):
    raw = text.encode("utf-8")
    return len(raw).to_bytes(4, "little") + raw


def build_std_tx(keys, instructions):
    """Build a minimal VALID standard-format transaction.

    keys: list of base58 pubkeys (index 0 is the fee payer / signer).
    instructions: list of (program_index, [account indices], data bytes).
    Returns raw bytes: [nsig][sig 64B][header][nkeys][keys][blockhash]
    [ninstr][instructions]. Signature bytes are zero (parsing does not
    verify signatures).
    """
    out = bytearray()
    out += _shortvec(1) + b"\x00" * 64
    out += bytes([1, 0, 0])  # header: 1 signer, 0 readonly signed/unsigned
    out += _shortvec(len(keys))
    for k in keys:
        out += pl.b58decode(k)
    out += b"\x00" * 32  # blockhash
    out += _shortvec(len(instructions))
    for prog, accs, data in instructions:
        out.append(prog)
        out += _shortvec(len(accs)) + bytes(accs)
        out += _shortvec(len(data)) + data
    return bytes(out)


def build_v1_tx(keys, instructions, nsig=1):
    """Build a minimal VALID v1 columnar-format transaction (first byte 0x81).

    Layout mirrors the reverse-engineered live format: [0x81][header 3B]
    [u32 opaque][blockhash 32B][ninstr u8][nkeys u8][keys][16B opaque]
    [headers: prog u8, nacc u8, datalen u16 LE][accounts+data per ix]
    [signatures: nsig x 64B at the end].
    """
    out = bytearray()
    out.append(0x81)
    out += bytes([nsig, 0, 0])
    out += (15).to_bytes(4, "little")  # opaque u32 (seen as 15 live)
    out += b"\x00" * 32  # blockhash
    out.append(len(instructions))
    out.append(len(keys))
    for k in keys:
        out += pl.b58decode(k)
    out += b"\x00" * 16  # opaque
    for prog, accs, data in instructions:
        out.append(prog)
        out.append(len(accs))
        out += len(data).to_bytes(2, "little")
    for prog, accs, data in instructions:
        out += bytes(accs)
        out += data
    out += b"\x00" * (64 * nsig)
    return bytes(out)


def make_create_data(name="TestCoin", symbol="TEST", uri="https://example.com/m.json",
                     disc=bytes.fromhex("181ec828051c0777")):
    return disc + _borsh_str(name) + _borsh_str(symbol) + _borsh_str(uri)


# Real keys used in the synthetic transactions (valid base58, 32 bytes).
KEY_PAYER = "11111111111111111111111111111111"
KEY_MINT = "HV26ekt6XSrRbz7D1uExmNV21qhCRRRbN8JJ6SkPpump"
KEY_CURVE = "4wTV1YmiEkRvAtNtsSGPtUrqRYQMe5SKy2uB4Jjaxnjf"
KEY_SYS = "11111111111111111111111111111111"


class FakeRpcClient:
    """Stand-in for scanner.LiveClient RPC methods; returns canned data."""

    def __init__(self, signatures, tx_by_sig, fail_sigs=None, fail_rpc=False):
        # signatures: newest-first list of {"signature", "slot"}
        self.signatures = signatures
        self.tx_by_sig = tx_by_sig
        self.fail_sigs = set(fail_sigs or [])
        self.fail_rpc = fail_rpc
        self.tx_calls = 0

    def program_signatures(self, program, limit=100, before=None):
        if self.fail_rpc:
            raise RuntimeError("RPC down")
        assert program == PUMP
        return self.signatures[:limit]

    def transaction_raw(self, signature):
        self.tx_calls += 1
        if signature in self.fail_sigs:
            raise RuntimeError("tx fetch boom")
        return self.tx_by_sig.get(signature)


class FakeScanClient:
    """Fake client for scanner.scan_once: DexScreener + pump RPC."""

    def __init__(self, profiles, pairs_by_mint, rug_by_mint,
                 pump_sigs=None, pump_tx=None):
        self.profiles = profiles
        self.pairs_by_mint = pairs_by_mint
        self.rug_by_mint = rug_by_mint
        self._rpc = FakeRpcClient(pump_sigs or [], pump_tx or {})

    def latest_profiles(self):
        return self.profiles

    def token_pairs(self, mint):
        return self.pairs_by_mint.get(mint, [])

    def token_pairs_multi(self, mints):
        out = []
        for m in mints:
            out.extend(self.pairs_by_mint.get(m, []))
        return out

    def rugcheck(self, mint):
        return self.rug_by_mint[mint]

    def program_signatures(self, program, limit=100, before=None):
        return self._rpc.program_signatures(program, limit, before)

    def transaction_raw(self, signature):
        return self._rpc.transaction_raw(signature)


class TestBase58(unittest.TestCase):
    def test_round_trip(self):
        for raw in (b"\x00" * 32, bytes(range(32)), b"\xff" * 32):
            self.assertEqual(pl.b58decode(pl.b58encode(raw)), raw)

    def test_known_pump_program(self):
        self.assertEqual(pl.b58encode(pl.b58decode(PUMP)), PUMP)

    def test_bad_character_rejected(self):
        with self.assertRaises(ValueError):
            pl.b58decode("not base58! 0OIl")


class TestParseRealTransactions(unittest.TestCase):
    def test_v1_buy_fixture_parses(self):
        fx = load_fixture("pump_tx_v1_buy.json")
        raw = base64.b64decode(fx["transaction_base64"])
        self.assertEqual(raw[0], 0x81)
        keys, ixs = pl.parse_transaction(raw)
        exp = fx["expected"]
        self.assertEqual(len(keys), exp["num_keys"])
        self.assertEqual(len(ixs), exp["num_instructions"])
        self.assertIn(PUMP, keys)
        self.assertEqual([i["program"] for i in ixs], exp["instruction_programs"])
        self.assertEqual(pl.find_creates(keys, ixs), [])

    def test_standard_buy_fixture_parses(self):
        fx = load_fixture("pump_tx_std_buy.json")
        raw = base64.b64decode(fx["transaction_base64"])
        self.assertNotEqual(raw[0], 0x81)
        keys, ixs = pl.parse_transaction(raw)
        exp = fx["expected"]
        self.assertEqual(len(keys), exp["num_keys"])
        self.assertEqual(len(ixs), exp["num_instructions"])
        self.assertIn(PUMP, keys)
        # the direct pump instruction is a buy (e1f7501ed5b38488), not a create
        pump_ixs = [i for i in ixs if i["program"] == PUMP]
        self.assertEqual(len(pump_ixs), 1)
        self.assertEqual(pump_ixs[0]["data"][:8].hex(), "e1f7501ed5b38488")
        self.assertEqual(pl.find_creates(keys, ixs), [])

    def test_real_create_v2_fixture_parses(self):
        """REAL create_v2 tx, detected live by the listener on 2026-12-10."""
        fx = load_fixture("pump_tx_v1_create_v2.json")
        raw = base64.b64decode(fx["transaction_base64"])
        self.assertEqual(raw[0], 0x81)
        keys, ixs = pl.parse_transaction(raw)
        exp = fx["expected"]
        self.assertEqual(len(keys), exp["num_keys"])
        self.assertEqual(len(ixs), exp["num_instructions"])
        self.assertIn(PUMP, keys)
        found = pl.find_creates(keys, ixs)
        self.assertEqual(len(found), 1)
        want = exp["creates"][0]
        self.assertEqual(found[0]["mint"], want["mint"])
        self.assertEqual(found[0]["discriminator"], want["discriminator"])
        self.assertEqual(found[0]["name"], want["name"])
        self.assertEqual(found[0]["symbol"], want["symbol"])
        self.assertEqual(found[0]["uri"], want["uri"])
        # the same tx also carries the creator's first buy (a second pump ix)
        pump_ixs = [i for i in ixs if i["program"] == PUMP]
        self.assertEqual(len(pump_ixs), 2)

    def test_garbage_raises(self):
        with self.assertRaises(ValueError):
            pl.parse_transaction(b"")
        with self.assertRaises(ValueError):
            pl.parse_transaction(b"\x81\x01\x02")  # truncated v1
        with self.assertRaises(ValueError):
            pl.parse_transaction(bytes(200))  # all zeros, implausible counts

    def test_v1_variable_opaque_sections(self):
        """Regression: the v1 opaque section is popcount(flags) x 4 bytes,
        not a fixed 16. Two real txs with flags 31 (20B) and 28 (12B)."""
        for name in ("pump_tx_v1_opaque31.json", "pump_tx_v1_opaque28.json"):
            fx = load_fixture(name)
            raw = base64.b64decode(fx["transaction_base64"])
            self.assertEqual(raw[0], 0x81)
            keys, ixs = pl.parse_transaction(raw)
            exp = fx["expected"]
            self.assertEqual(int.from_bytes(raw[4:8], "little"), exp["flags_u32"])
            self.assertEqual(len(keys), exp["num_keys"])
            self.assertEqual(len(ixs), exp["num_instructions"])
            self.assertEqual(pl.find_creates(keys, ixs), [])


class TestCreateDetection(unittest.TestCase):
    def _keys(self):
        return [KEY_PAYER, KEY_MINT, KEY_CURVE, PUMP, KEY_SYS]

    def test_create_detected_standard(self):
        keys = self._keys()
        data = make_create_data()
        raw = build_std_tx(keys, [(3, [1, 2, 0, 4], data)])
        parsed_keys, ixs = pl.parse_transaction(raw)
        found = pl.find_creates(parsed_keys, ixs)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["mint"], KEY_MINT)
        self.assertEqual(found[0]["discriminator"], "181ec828051c0777")
        self.assertEqual(found[0]["name"], "TestCoin")
        self.assertEqual(found[0]["symbol"], "TEST")
        self.assertEqual(found[0]["uri"], "https://example.com/m.json")

    def test_create_v2_detected_standard(self):
        keys = self._keys()
        data = make_create_data(disc=bytes.fromhex("d6904cec5f8b31b4"))
        raw = build_std_tx(keys, [(3, [1, 2, 0, 4], data)])
        parsed_keys, ixs = pl.parse_transaction(raw)
        found = pl.find_creates(parsed_keys, ixs)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["mint"], KEY_MINT)
        self.assertEqual(found[0]["discriminator"], "d6904cec5f8b31b4")

    def test_create_detected_v1(self):
        keys = self._keys()
        data = make_create_data()
        raw = build_v1_tx(keys, [(3, [1, 2, 0, 4], data)])
        parsed_keys, ixs = pl.parse_transaction(raw)
        found = pl.find_creates(parsed_keys, ixs)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["mint"], KEY_MINT)

    def test_create_v2_detected_v1(self):
        keys = self._keys()
        data = make_create_data(disc=bytes.fromhex("d6904cec5f8b31b4"))
        raw = build_v1_tx(keys, [(3, [1, 2, 0, 4], data)], nsig=2)
        parsed_keys, ixs = pl.parse_transaction(raw)
        found = pl.find_creates(parsed_keys, ixs)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["mint"], KEY_MINT)

    def test_buy_is_not_create(self):
        keys = self._keys()
        buy = bytes.fromhex("e1f7501ed5b38488") + b"\x00" * 17
        raw = build_std_tx(keys, [(3, [2, 0], buy)])
        parsed_keys, ixs = pl.parse_transaction(raw)
        self.assertEqual(pl.find_creates(parsed_keys, ixs), [])

    def test_non_pump_create_disc_ignored(self):
        # Same discriminator bytes, but a different program: not a create.
        keys = self._keys()
        data = make_create_data()
        raw = build_std_tx(keys, [(4, [1, 2, 0], data)])  # program 4 = system
        parsed_keys, ixs = pl.parse_transaction(raw)
        self.assertEqual(pl.find_creates(parsed_keys, ixs), [])

    def test_create_meta_truncated_is_best_effort(self):
        name, symbol, uri = pl._parse_create_meta(b"\x05\x00\x00\x00ab")
        self.assertIsNone(name)
        self.assertIsNone(symbol)
        self.assertIsNone(uri)


class TestListenerCursor(unittest.TestCase):
    def _make_listener(self, sigs, tx_by_sig, cfg=None):
        cfg = cfg or fresh_config()
        state = fresh_state()
        client = FakeRpcClient(sigs, tx_by_sig)
        return pl.PumpListener(cfg, client, state), state, client

    def _create_tx_b64(self, mint):
        keys = [KEY_PAYER, mint, KEY_CURVE, PUMP, KEY_SYS]
        raw = build_std_tx(keys, [(3, [1, 2, 0, 4], make_create_data())])
        return base64.b64encode(raw).decode()

    def test_poll_finds_create_and_advances_cursor(self):
        sigs = [{"signature": "sig-new", "slot": 3},
                {"signature": "sig-mid", "slot": 2},
                {"signature": "sig-old", "slot": 1}]
        tx_by_sig = {"sig-new": self._create_tx_b64(KEY_MINT)}
        listener, state, client = self._make_listener(sigs, tx_by_sig)
        res = listener.poll_once()
        self.assertEqual(len(res["mints"]), 1)
        self.assertEqual(res["mints"][0]["mint"], KEY_MINT)
        self.assertEqual(state["pump"]["last_signature"], "sig-new")
        self.assertIn("sig-new", state["pump"]["seen_signatures"])

    def test_second_poll_does_not_reprocess(self):
        sigs = [{"signature": "sig-new", "slot": 3},
                {"signature": "sig-mid", "slot": 2}]
        tx_by_sig = {"sig-new": self._create_tx_b64(KEY_MINT)}
        listener, state, client = self._make_listener(sigs, tx_by_sig)
        listener.poll_once()
        calls_after_first = client.tx_calls
        res = listener.poll_once()
        self.assertEqual(res["mints"], [])
        self.assertEqual(client.tx_calls, calls_after_first)  # no re-fetch

    def test_rpc_failure_fails_soft_and_keeps_cursor(self):
        cfg = fresh_config()
        state = fresh_state()
        client = FakeRpcClient([], {}, fail_rpc=True)
        listener = pl.PumpListener(cfg, client, state)
        res = listener.poll_once()
        self.assertEqual(res["mints"], [])
        self.assertTrue(res["errors"])
        self.assertIsNone(state["pump"]["last_signature"])

    def test_tx_fetch_failure_does_not_block_others(self):
        sigs = [{"signature": "sig-bad", "slot": 2},
                {"signature": "sig-good", "slot": 1}]
        tx_by_sig = {"sig-good": self._create_tx_b64(KEY_MINT)}
        cfg = fresh_config()
        state = fresh_state()
        client = FakeRpcClient(sigs, tx_by_sig, fail_sigs={"sig-bad"})
        listener = pl.PumpListener(cfg, client, state)
        res = listener.poll_once()
        self.assertEqual(len(res["mints"]), 1)
        self.assertTrue(res["errors"])

    def test_disabled_listener_does_nothing(self):
        cfg = fresh_config()
        cfg["pump_listener"]["enabled"] = False
        state = fresh_state()
        client = FakeRpcClient([{"signature": "s", "slot": 1}], {})
        listener = pl.PumpListener(cfg, client, state)
        res = listener.poll_once()
        self.assertEqual(res["mints"], [])
        self.assertEqual(client.tx_calls, 0)

    def test_max_tx_per_poll_caps_work(self):
        cfg = fresh_config()
        cfg["pump_listener"]["max_tx_per_poll"] = 1
        sigs = [{"signature": f"sig-{i}", "slot": i} for i in (2, 1)]
        tx_by_sig = {f"sig-{i}": self._create_tx_b64(KEY_MINT) for i in (2, 1)}
        state = fresh_state()
        client = FakeRpcClient(sigs, tx_by_sig)
        listener = pl.PumpListener(cfg, client, state)
        res = listener.poll_once()
        self.assertEqual(client.tx_calls, 1)
        # cursor still advanced to the newest signature seen
        self.assertEqual(state["pump"]["last_signature"], "sig-2")


class TestScannerIntegration(unittest.TestCase):
    def test_pump_mint_flows_through_filters(self):
        cfg = fresh_config()
        state = fresh_state()
        mint = KEY_MINT
        pair = copy.deepcopy(load_fixture("dexscreener_token.json")["pairs"][0])
        pair["pairCreatedAt"] = int(__import__("time").time() * 1000) - 60_000
        rug = load_fixture("rugcheck_pump_token.json")
        keys = [KEY_PAYER, mint, KEY_CURVE, PUMP, KEY_SYS]
        raw = build_std_tx(keys, [(3, [1, 2, 0, 4], make_create_data())])
        pump_tx = base64.b64encode(raw).decode()
        client = FakeScanClient(
            [{"chainId": "solana", "tokenAddress": "OtherMint"}],
            {mint: [pair], "OtherMint": [pair]},
            {mint: rug, "OtherMint": rug},
            pump_sigs=[{"signature": "sig-1", "slot": 1}],
            pump_tx={"sig-1": pump_tx},
        )
        cands = scanner.scan_once(cfg, state, client)
        by_mint = {c["mint"]: c for c in cands if c.get("mint")}
        self.assertIn(mint, by_mint)
        self.assertEqual(by_mint[mint]["source"], "pump_onchain")
        self.assertTrue(by_mint[mint]["passed"])
        # DexScreener mint is still there too (dedup keeps both)
        self.assertIn("OtherMint", by_mint)
        self.assertEqual(by_mint["OtherMint"]["source"], "dexscreener")

    def test_pump_mint_deduped_against_dexscreener(self):
        cfg = fresh_config()
        state = fresh_state()
        mint = KEY_MINT
        pair = copy.deepcopy(load_fixture("dexscreener_token.json")["pairs"][0])
        pair["pairCreatedAt"] = int(__import__("time").time() * 1000) - 60_000
        rug = load_fixture("rugcheck_pump_token.json")
        keys = [KEY_PAYER, mint, KEY_CURVE, PUMP, KEY_SYS]
        raw = build_std_tx(keys, [(3, [1, 2, 0, 4], make_create_data())])
        pump_tx = base64.b64encode(raw).decode()
        client = FakeScanClient(
            [{"chainId": "solana", "tokenAddress": mint}],
            {mint: [pair]},
            {mint: rug},
            pump_sigs=[{"signature": "sig-1", "slot": 1}],
            pump_tx={"sig-1": pump_tx},
        )
        cands = scanner.scan_once(cfg, state, client)
        mines = [c for c in cands if c.get("mint") == mint]
        self.assertEqual(len(mines), 1)  # not examined twice
        self.assertEqual(mines[0]["source"], "pump_onchain")

    def test_listener_failure_falls_back_to_dexscreener(self):
        cfg = fresh_config()
        state = fresh_state()
        mint = "OtherMint"
        pair = copy.deepcopy(load_fixture("dexscreener_token.json")["pairs"][0])
        pair["pairCreatedAt"] = int(__import__("time").time() * 1000) - 60_000
        rug = load_fixture("rugcheck_pump_token.json")

        class BrokenRpcClient(FakeScanClient):
            def program_signatures(self, program, limit=100, before=None):
                raise RuntimeError("RPC down")

        client = BrokenRpcClient(
            [{"chainId": "solana", "tokenAddress": mint}],
            {mint: [pair]},
            {mint: rug},
        )
        cands = scanner.scan_once(cfg, state, client)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["mint"], mint)
        self.assertTrue(cands[0]["passed"])

    def test_listener_disabled_skips_rpc(self):
        cfg = fresh_config()
        cfg["pump_listener"]["enabled"] = False
        state = fresh_state()
        mint = "OtherMint"
        pair = copy.deepcopy(load_fixture("dexscreener_token.json")["pairs"][0])
        pair["pairCreatedAt"] = int(__import__("time").time() * 1000) - 60_000
        rug = load_fixture("rugcheck_pump_token.json")
        client = FakeScanClient(
            [{"chainId": "solana", "tokenAddress": mint}],
            {mint: [pair]},
            {mint: rug},
            pump_sigs=[{"signature": "sig-1", "slot": 1}],
            pump_tx={"sig-1": "AAAA"},
        )
        cands = scanner.scan_once(cfg, state, client)
        self.assertEqual(len(cands), 1)
        self.assertEqual(cands[0]["source"], "dexscreener")


if __name__ == "__main__":
    unittest.main(verbosity=2)
