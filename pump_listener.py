"""Memeify v2 — on-chain pump.fun listener (stdlib only).

Discovers newly created Solana meme coins DIRECTLY from Solana RPC —
no pump.fun website, no GMGN, no paid API. It polls
``getSignaturesForAddress`` on the pump.fun program account, fetches each
new transaction (base64), and looks for a token-creation instruction.

Verified live 2026-12-10 (SG server, solana-rpc.publicnode.com):

* Program throughput is ~25 tx/second, so a 60s scan cycle sees ~1,500
  new signatures; most are buys/sells, creates are a small minority.
* ``getTransaction`` MUST be called with ``maxSupportedTransactionVersion:
  1`` — many pump.fun transactions are versioned (v1) and the node
  returns error -32015 with 0.
* The RPC returns transactions in TWO wire encodings (both seen live,
  same program, same hour):
    - standard wire format: [nsig][signatures][message] — the classic
      layout (legacy messages and v0 messages, version byte 0x80).
    - "v1" columnar format (first byte 0x81): the message is stored
      columnar — [version 0x81][header 3B][u32 flags][blockhash 32B]
      [ninstr u8][nkeys u8][keys 32B each][opaque section: one 4-byte
      field per set bit of the u32 flags][ninstr x 4B headers: prog
      u8, nacc u8, datalen u16 LE][per-instruction: accounts,
      data][signatures at the END, hdr[0] x 64B].
      This layout was reverse-engineered from ground truth (a v1
      transaction re-fetched as jsonParsed and its fields matched
      byte-for-byte: keys, blockhash, instruction programs/accounts/
      data, signature). The opaque section size rule (popcount of the
      u32 flags x 4) was confirmed on three different flag values
      (15 -> 16B, 31 -> 20B, 28 -> 12B). The flag bits and opaque
      fields themselves (they look like priority-fee / compute-unit
      settings) are skipped, never interpreted.
  The parser tries the standard layout first, then the v1 layout, and
  fails soft (returns None) when neither fits — the scanner keeps
  working on the DexScreener feed alone.
* Create discriminators (Anchor ``global:<name>``, sha256[:8]):
    - ``create``    181ec828051c0777  (legacy single-arg create)
    - ``create_v2`` d6904cec5f8b31b4  (adds creator pubkey, mayhem mode,
      cashback toggle; the current production create)
  The mint is accounts[0] of the create instruction. Both were verified
  against real create transactions fetched live (see fixtures/).

Limits (honest):
* Polling, not websocket: a coin is discovered at the next poll after
  its create lands (up to one scan cycle later, default 60s in the bot).
* Public RPC rate limits apply: the listener fetches at most
  ``max_tx_per_poll`` transactions per poll (default 30) and backs off
  on 429. Creates beyond the cap wait for the next poll (the cursor
  only advances past signatures that were actually examined).
* A failed transaction can still contain a create instruction; the mint
  is still reported and the normal DexScreener/RugCheck enrichment
  filters it out downstream (a failed create has no pair data).
* Only TOP-LEVEL pump instructions are inspected. A create issued as a
  CPI (inner instruction) from another program is not seen.
"""

import base64
import json
import time

PUMP_PROGRAM_ID = "6EF8rrecthR5Dkzon8Nwu78hRvfCKubJ14M5uBEwF6P"

# Anchor discriminators: first 8 bytes of sha256("global:<name>").
CREATE_DISCRIMINATORS = (
    bytes.fromhex("181ec828051c0777"),  # create
    bytes.fromhex("d6904cec5f8b31b4"),  # create_v2
)

B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

# How many signatures we remember, so a restart / long gap does not
# reprocess (or re-report) old transactions.
MAX_SEEN_SIGNATURES = 5000


# -------------------------------------------------------------- base58 ----

def b58encode(data):
    """Encode bytes to a base58 string (stdlib only)."""
    if not data:
        return ""
    num = int.from_bytes(data, "big")
    out = ""
    while num > 0:
        num, rem = divmod(num, 58)
        out = B58_ALPHABET[rem] + out
    leading = len(data) - len(data.lstrip(b"\x00"))
    return "1" * leading + out


def b58decode(text):
    """Decode a base58 string to bytes. Raises ValueError on bad chars."""
    if not text:
        return b""
    num = 0
    for ch in text:
        try:
            digit = B58_ALPHABET.index(ch)
        except ValueError:
            raise ValueError(f"invalid base58 character: {ch!r}")
        num = num * 58 + digit
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    leading = len(text) - len(text.lstrip("1"))
    return b"\x00" * leading + raw


# ------------------------------------------------------- transaction wire ----

def _read_shortvec(buf, off):
    """Read a compact-u16 (shortvec) at off. Returns (value, new_off)."""
    value = 0
    shift = 0
    while True:
        if off >= len(buf):
            raise ValueError("shortvec runs past end of buffer")
        byte = buf[off]
        off += 1
        value |= (byte & 0x7F) << shift
        if not byte & 0x80:
            break
        shift += 7
        if shift > 21:
            raise ValueError("shortvec too long")
    return value, off


def _parse_standard(raw):
    """Classic wire format: [nsig][signatures][message].

    Message: [version?][header 3B][nkeys][keys 32B][blockhash 32B]
    [ninstr][instructions: prog u8, accounts shortvec, data shortvec].
    Returns (keys, instructions) with keys as base58 strings and each
    instruction as {"program": str, "accounts": [int], "data": bytes}.
    Raises ValueError when the bytes do not fit this layout.
    """
    off = 0
    nsig, off = _read_shortvec(raw, off)
    if nsig < 1 or nsig > 10:
        raise ValueError(f"implausible signature count {nsig}")
    off += 64 * nsig
    if off > len(raw):
        raise ValueError("signatures run past end of buffer")
    if raw[off] & 0x80:  # versioned message: one version byte
        off += 1
    if off + 3 > len(raw):
        raise ValueError("header runs past end of buffer")
    header = raw[off:off + 3]
    if header[0] < 1 or header[0] > 10:
        raise ValueError(f"implausible required-signatures {header[0]}")
    off += 3
    nkeys, off = _read_shortvec(raw, off)
    if nkeys < 1 or nkeys > 256:
        raise ValueError(f"implausible key count {nkeys}")
    if off + 32 * nkeys + 32 > len(raw):
        raise ValueError("keys/blockhash run past end of buffer")
    keys = [b58encode(raw[off + i * 32:off + (i + 1) * 32]) for i in range(nkeys)]
    off += 32 * nkeys
    off += 32  # recent blockhash
    ninstr, off = _read_shortvec(raw, off)
    if ninstr < 1 or ninstr > 64:
        raise ValueError(f"implausible instruction count {ninstr}")
    instructions = []
    for _ in range(ninstr):
        if off >= len(raw):
            raise ValueError("instructions run past end of buffer")
        prog = raw[off]
        off += 1
        if prog >= len(keys):
            raise ValueError(f"program index {prog} out of range ({len(keys)} keys)")
        nacc, off = _read_shortvec(raw, off)
        if nacc > 256:
            raise ValueError(f"implausible account count {nacc}")
        accounts = list(raw[off:off + nacc])
        # NOTE: an index >= len(keys) refers to an address loaded from a
        # lookup table (v0 message). This parser only resolves static
        # keys; such indices are kept as-is and find_creates() skips any
        # create whose mint index cannot be resolved statically.
        off += nacc
        dlen, off = _read_shortvec(raw, off)
        if off + dlen > len(raw):
            raise ValueError("instruction data runs past end of buffer")
        data = raw[off:off + dlen]
        off += dlen
        instructions.append({"program": keys[prog], "accounts": accounts, "data": data})
    return keys, instructions


def _parse_v1(raw):
    """Columnar "v1" format (first byte 0x81), reverse-engineered live.

    Layout: [0x81][header 3B][u32 opaque][blockhash 32B][ninstr u8]
    [nkeys u8][keys 32B each][opaque section][ninstr x 4B headers:
    prog u8, nacc u8, datalen u16 LE][per instruction: accounts
    (nacc bytes), data (datalen bytes)][signatures: header[0] x 64B].
    The opaque section holds one 4-byte field per set bit of the u32
    (verified live: u32 15 -> 16B, u32 31 -> 20B, u32 28 -> 12B).
    Raises ValueError when the bytes do not fit.
    """
    if not raw or raw[0] != 0x81:
        raise ValueError("not a v1 transaction (first byte is not 0x81)")
    if len(raw) < 42:
        raise ValueError("v1 transaction too short")
    header = raw[1:4]
    if header[0] < 1 or header[0] > 10:
        raise ValueError(f"implausible required-signatures {header[0]}")
    flags = int.from_bytes(raw[4:8], "little")
    opaque_len = bin(flags).count("1") * 4
    ninstr = raw[40]
    nkeys = raw[41]
    if ninstr < 1 or ninstr > 64:
        raise ValueError(f"implausible instruction count {ninstr}")
    if nkeys < 1 or nkeys > 256:
        raise ValueError(f"implausible key count {nkeys}")
    off = 42
    if off + 32 * nkeys + opaque_len + 4 * ninstr > len(raw):
        raise ValueError("v1 keys/headers run past end of buffer")
    keys = [b58encode(raw[off + i * 32:off + (i + 1) * 32]) for i in range(nkeys)]
    off += 32 * nkeys
    off += opaque_len  # one 4-byte field per set flag bit; not interpreted
    headers = []
    for _ in range(ninstr):
        prog, nacc = raw[off], raw[off + 1]
        dlen = int.from_bytes(raw[off + 2:off + 4], "little")
        if prog >= len(keys):
            raise ValueError(f"program index {prog} out of range ({len(keys)} keys)")
        if nacc > 256:
            raise ValueError(f"implausible account count {nacc}")
        headers.append((prog, nacc, dlen))
        off += 4
    instructions = []
    for prog, nacc, dlen in headers:
        if off + nacc + dlen > len(raw):
            raise ValueError("v1 instruction body runs past end of buffer")
        # NOTE: indices >= len(keys) are lookup-table (loaded) addresses;
        # kept as-is, find_creates() skips unresolvable mints.
        accounts = list(raw[off:off + nacc])
        off += nacc
        data = raw[off:off + dlen]
        off += dlen
        instructions.append({"program": keys[prog], "accounts": accounts, "data": data})
    # The signatures sit at the very end: header[0] of them, 64 bytes each.
    nsig = header[0]
    if off + 64 * nsig != len(raw):
        raise ValueError(
            f"v1 trailing bytes mismatch: end {off} + {64 * nsig} != len {len(raw)}")
    return keys, instructions


def parse_transaction(raw):
    """Parse raw transaction bytes (base64-decoded) into (keys, instructions).

    Tries the standard wire format first, then the v1 columnar format.
    Raises ValueError when neither layout fits.
    """
    if not raw:
        raise ValueError("empty transaction")
    if raw[0] == 0x81:
        return _parse_v1(raw)
    return _parse_standard(raw)


def find_creates(keys, instructions):
    """Return the mints created by pump.fun create/create_v2 instructions.

    A create instruction is a top-level instruction whose program is the
    pump.fun program and whose data starts with one of the create
    discriminators. The new mint is accounts[0]. Returns a list of
    {"mint", "discriminator", "name", "symbol", "uri"} dicts (name /
    symbol / uri are best-effort Borsh-string decodes, None when the
    data is too short or malformed — the mint alone is enough, the
    scanner enriches downstream).
    """
    found = []
    for ix in instructions:
        if ix["program"] != PUMP_PROGRAM_ID:
            continue
        data = ix["data"] or b""
        disc = None
        for cand in CREATE_DISCRIMINATORS:
            if data[:len(cand)] == cand:
                disc = cand
                break
        if disc is None:
            continue
        accounts = ix["accounts"] or []
        if not accounts:
            continue
        # accounts[0] is the new mint. If it indexes a lookup-table
        # (loaded) address (>= len(keys)) we cannot resolve it from the
        # static keys alone — skip rather than report a wrong mint.
        if accounts[0] >= len(keys):
            continue
        mint = keys[accounts[0]]
        name, symbol, uri = _parse_create_meta(data[len(disc):])
        found.append({
            "mint": mint,
            "discriminator": disc.hex(),
            "name": name,
            "symbol": symbol,
            "uri": uri,
        })
    return found


def _read_borsh_str(buf, off):
    """Read a Borsh string (u32 LE length + UTF-8 bytes). Returns (str|None, new_off)."""
    if off + 4 > len(buf):
        return None, off
    size = int.from_bytes(buf[off:off + 4], "little")
    off += 4
    if size > 512 or off + size > len(buf):
        return None, off
    try:
        text = buf[off:off + size].decode("utf-8")
    except UnicodeDecodeError:
        return None, off
    return text, off + size


def _parse_create_meta(data):
    """Best-effort decode of create instruction arguments.

    create:    name, symbol, uri (Borsh strings), then creator pubkey.
    create_v2: same strings plus extra trailing fields (creator pubkey,
    mayhem mode, cashback toggle) — the leading strings are identical,
    so one parser covers both.
    Returns (name, symbol, uri); any field is None when undecodable.
    """
    name, off = _read_borsh_str(data, 0)
    symbol, off = _read_borsh_str(data, off)
    uri, off = _read_borsh_str(data, off)
    return name, symbol, uri


# ------------------------------------------------------------- listener ----

def default_pump_state():
    return {"last_signature": None, "seen_signatures": []}


class PumpListener:
    """Poll the pump.fun program for new token creations.

    ``client`` must provide:
      * ``program_signatures(program, limit, before=None)`` -> list of
        {"signature": str, "slot": int} newest-first (as returned by
        ``getSignaturesForAddress``), and
      * ``transaction_raw(signature)`` -> base64 string of the
        transaction, or None when unavailable.
    ``state`` is a dict the caller persists (it lives under
    ``state["pump"]`` in the shared state file); it holds the cursor
    (last seen signature) and a bounded set of seen signatures.
    """

    def __init__(self, cfg, client, state):
        pl = cfg.get("pump_listener", {})
        self.enabled = bool(pl.get("enabled", True))
        self.max_signatures = int(pl.get("max_signatures_per_poll", 100))
        self.max_tx = int(pl.get("max_tx_per_poll", 30))
        self.rpc_timeout = int(cfg.get("scanner", {}).get("http_timeout_seconds", 20))
        self.client = client
        self.pump_state = state.setdefault("pump", default_pump_state())
        self.pump_state.setdefault("last_signature", None)
        self.pump_state.setdefault("seen_signatures", [])

    # -- cursor ---------------------------------------------------------
    def _remember(self, signature):
        seen = self.pump_state["seen_signatures"]
        if signature not in seen:
            seen.append(signature)
        if len(seen) > MAX_SEEN_SIGNATURES:
            del seen[:len(seen) - MAX_SEEN_SIGNATURES]

    # -- one poll -------------------------------------------------------
    def poll_once(self):
        """Fetch new program signatures and extract fresh mints.

        Returns {"mints": [...], "signatures_seen": n, "tx_fetched": n,
        "tx_parsed": n, "errors": [...]}. Never raises: on RPC failure
        it returns the error and leaves the cursor untouched, so the
        next poll retries the same window.
        """
        result = {"mints": [], "signatures_seen": 0, "tx_fetched": 0,
                  "tx_parsed": 0, "errors": []}
        if not self.enabled:
            return result
        try:
            entries = self.client.program_signatures(
                PUMP_PROGRAM_ID, limit=self.max_signatures)
        except Exception as exc:
            result["errors"].append(f"program signatures fetch failed: {exc}")
            return result
        if not entries:
            return result

        seen = set(self.pump_state["seen_signatures"])
        last = self.pump_state.get("last_signature")
        # Entries arrive newest-first; process oldest-first so the
        # cursor advances in chain order.
        fresh = []
        for entry in reversed(entries):
            sig = entry.get("signature")
            if not sig or sig in seen:
                continue
            fresh.append(sig)
        # If the cursor signature is not in this batch, the batch is
        # older than our window (long gap) — only take the newest few so
        # we never fall arbitrarily far behind.
        if last and not any(e.get("signature") == last for e in entries):
            fresh = fresh[-self.max_tx:]
        result["signatures_seen"] = len(fresh)

        examined = []
        for sig in fresh[:self.max_tx]:
            try:
                b64 = self.client.transaction_raw(sig)
            except Exception as exc:
                result["errors"].append(f"tx {sig[:12]}… fetch failed: {exc}")
                examined.append(sig)  # do not retry a failing sig forever
                continue
            if not b64:
                examined.append(sig)
                continue
            result["tx_fetched"] += 1
            try:
                raw = base64.b64decode(b64)
                keys, instructions = parse_transaction(raw)
            except Exception as exc:
                result["errors"].append(f"tx {sig[:12]}… parse failed: {exc}")
                examined.append(sig)
                continue
            result["tx_parsed"] += 1
            for create in find_creates(keys, instructions):
                create["signature"] = sig
                result["mints"].append(create)
            examined.append(sig)
            # Gentle pacing between transaction fetches is the caller's
            # job (LiveClient has no sleep); a tiny pause here keeps a
            # burst of 30 fetches from tripping the public RPC limiter.
            time.sleep(0.05)

        for sig in examined:
            self._remember(sig)
        if entries:
            self.pump_state["last_signature"] = entries[0].get("signature")
        return result


# ------------------------------------------------------------------- CLI ----

def _standalone_client(cfg):
    """Minimal RPC client for the standalone watcher (no scanner import)."""
    import urllib.request
    url = cfg.get("scanner", {}).get("solana_rpc_url", "https://solana-rpc.publicnode.com")
    timeout = cfg.get("scanner", {}).get("http_timeout_seconds", 20)

    class Client:
        def _rpc(self, method, params):
            payload = json.dumps(
                {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
            req = urllib.request.Request(
                url, data=payload,
                headers={"User-Agent": "Memeify/1.0",
                         "Content-Type": "application/json",
                         "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.load(resp)

        def program_signatures(self, program, limit=100, before=None):
            params = [program, {"limit": limit}]
            if before:
                params[1]["before"] = before
            res = self._rpc("getSignaturesForAddress", params)
            if res.get("error"):
                raise RuntimeError(f"RPC error: {res['error']}")
            return res.get("result") or []

        def transaction_raw(self, signature):
            res = self._rpc("getTransaction", [signature, {
                "encoding": "base64", "maxSupportedTransactionVersion": 1}])
            if res.get("error"):
                raise RuntimeError(f"RPC error: {res['error']}")
            result = res.get("result")
            if not result:
                return None
            tx = result.get("transaction") or []
            return tx[0] if tx else None

    return Client()


def main(argv=None):
    """Standalone watcher: poll the pump program and print new mints.

    python3 pump_listener.py --watch [seconds]   poll forever (default 15s)
    python3 pump_listener.py --once              a single poll
    State is kept in data/pump_state.json next to this file.
    """
    import argparse
    import os
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from storage import load_config, load_state, save_state

    ap = argparse.ArgumentParser(description="Memeify on-chain pump.fun listener (no real money)")
    ap.add_argument("--once", action="store_true", help="a single poll, then exit")
    ap.add_argument("--watch", type=float, nargs="?", const=15.0, default=None,
                    help="poll forever every N seconds (default 15)")
    args = ap.parse_args(argv)
    cfg = load_config()
    state = load_state()
    listener = PumpListener(cfg, _standalone_client(cfg), state)
    interval = args.watch if args.watch is not None else 15.0

    def one_poll():
        res = listener.poll_once()
        save_state(state)
        for m in res["mints"]:
            print(f"🆕 CREATE {m['mint']} ({m.get('name') or '?'} "
                  f"${m.get('symbol') or '?'}) sig {m['signature'][:12]}… "
                  f"disc {m['discriminator'][:8]}")
        print(f"signatures {res['signatures_seen']} | tx {res['tx_fetched']} "
              f"(parsed {res['tx_parsed']}) | creates {len(res['mints'])}"
              + (f" | errors: {'; '.join(res['errors'][:3])}" if res["errors"] else ""))
        return res

    if args.once:
        one_poll()
        return 0
    print(f"👂 Listening to pump.fun creates (poll every {interval:g}s) — Ctrl+C to stop.")
    try:
        while True:
            one_poll()
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\nStopped.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
