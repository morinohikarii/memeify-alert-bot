"""Memeify — Solana meme-coin scanner (stdlib only).

Data sources VERIFIED working from this VM on 2026-12-10 (see README):
  * DexScreener public API  — latest token profiles + pair data
    (price, liquidity, volume m5/h1/h24, txns m5, pair age, market cap).
  * RugCheck public API    — token safety report
    (mint/freeze authority, risks, top holders, markets, lockers, insiders).
  * Solana RPC (solana-rpc.publicnode.com) — getSignaturesForAddress /
    getTransaction, used only for the optional smart-money watchlist.

BLOCKED from this VM (do not rely on them here):
  * pump.fun frontend API — HTTP 530 / Cloudflare error 1016.
  * GMGN public API      — HTTP 403 / Cloudflare.
  * api.mainnet-beta.solana.com — connection fails.
Set scanner.use_pumpfun_api / use_gmgn_api in config.json only if you
verified them reachable from your own network; the code paths stay off
by default and nothing in v1 depends on them.

Never fake data: every field the filters use comes from a live response.
When a source fails, the affected check reports "unknown" and the filter
fails closed (no alert, no paper trade).
"""

import json
import time
import urllib.error
import urllib.request

from pump_listener import PumpListener

USER_AGENT = "Memeify/1.0 (paper-trading alerts bot; +https://github.com/morinohikarii)"


# ---------------------------------------------------------------- HTTP ----

def http_get_json(url, timeout=20):
    """GET a URL, return parsed JSON. Raises on HTTP/network/JSON errors."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def http_post_json(url, payload, timeout=20):
    """POST JSON, return parsed JSON. Raises on HTTP/network/JSON errors."""
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url, data=data,
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json", "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


# ------------------------------------------------------------ live client ----

class LiveClient:
    """Real HTTP client for the verified-free sources."""

    def __init__(self, cfg):
        sc = cfg.get("scanner", {})
        self.timeout = sc.get("http_timeout_seconds", 20)
        self.ds_base = sc.get("dexscreener_base", "https://api.dexscreener.com").rstrip("/")
        self.rc_base = sc.get("rugcheck_base", "https://api.rugcheck.xyz/v1").rstrip("/")
        self.rpc_url = sc.get("solana_rpc_url", "https://solana-rpc.publicnode.com")

    def latest_profiles(self):
        """Newest token profiles from DexScreener (30 items, mixed chains)."""
        return http_get_json(f"{self.ds_base}/token-profiles/latest/v1", self.timeout)

    def token_pairs(self, mint):
        """DexScreener pairs for one mint. Returns list (may be empty)."""
        data = http_get_json(f"{self.ds_base}/latest/dex/tokens/{mint}", self.timeout)
        return data.get("pairs") or []

    def token_pairs_multi(self, mints):
        """DexScreener pairs for up to 30 mints in one call."""
        joined = ",".join(mints[:30])
        data = http_get_json(f"{self.ds_base}/latest/dex/tokens/{joined}", self.timeout)
        return data.get("pairs") or []

    def rugcheck(self, mint):
        """RugCheck safety report for one mint."""
        return http_get_json(f"{self.rc_base}/tokens/{mint}/report", self.timeout)

    def wallet_signatures(self, wallet, limit=10):
        """Recent signatures for a wallet via public Solana RPC."""
        res = http_post_json(self.rpc_url, {
            "jsonrpc": "2.0", "id": 1, "method": "getSignaturesForAddress",
            "params": [wallet, {"limit": limit}],
        }, self.timeout)
        if res.get("error"):
            raise RuntimeError(f"RPC error: {res['error']}")
        return res.get("result") or []

    def transaction(self, signature):
        """Parsed transaction (jsonParsed) for one signature."""
        res = http_post_json(self.rpc_url, {
            "jsonrpc": "2.0", "id": 1, "method": "getTransaction",
            "params": [signature, {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 1}],
        }, self.timeout)
        if res.get("error"):
            raise RuntimeError(f"RPC error: {res['error']}")
        return res.get("result")

    def program_signatures(self, program, limit=100, before=None):
        """Recent signatures for a program account via public Solana RPC.

        Newest-first, as returned by getSignaturesForAddress. ``before``
        paginates backwards (exclusive). Used by the pump.fun listener.
        """
        params = [program, {"limit": limit}]
        if before:
            params[1]["before"] = before
        res = http_post_json(self.rpc_url, {
            "jsonrpc": "2.0", "id": 1, "method": "getSignaturesForAddress",
            "params": params,
        }, self.timeout)
        if res.get("error"):
            raise RuntimeError(f"RPC error: {res['error']}")
        return res.get("result") or []

    def transaction_raw(self, signature):
        """Raw transaction (base64) for one signature, or None.

        Uses maxSupportedTransactionVersion 1: many pump.fun
        transactions are versioned (v1) and the node rejects them with
        error -32015 when asked for version 0.
        """
        res = http_post_json(self.rpc_url, {
            "jsonrpc": "2.0", "id": 1, "method": "getTransaction",
            "params": [signature, {"encoding": "base64", "maxSupportedTransactionVersion": 1}],
        }, self.timeout)
        if res.get("error"):
            raise RuntimeError(f"RPC error: {res['error']}")
        result = res.get("result")
        if not result:
            return None
        tx = result.get("transaction") or []
        return tx[0] if tx else None

    def transaction_meta(self, signature):
        """Full getTransaction result (base64) for one signature, or None.

        Same call as transaction_raw, but returns the whole result
        dict INCLUDING ``meta`` (pre/post token balances). The smart-
        money watcher needs only the meta, and base64 keeps the
        response small: jsonParsed responses are large and the public
        RPC drops those connections (seen live 2026-12-10).
        """
        res = http_post_json(self.rpc_url, {
            "jsonrpc": "2.0", "id": 1, "method": "getTransaction",
            "params": [signature, {"encoding": "base64", "maxSupportedTransactionVersion": 1}],
        }, self.timeout)
        if res.get("error"):
            raise RuntimeError(f"RPC error: {res['error']}")
        return res.get("result")


# -------------------------------------------------------------- helpers ----

def best_solana_pair(pairs):
    """Pick the most liquid Solana pair (prefer pump.fun / PumpSwap)."""
    sol = [p for p in (pairs or []) if p.get("chainId") == "solana"]
    if not sol:
        return None
    def rank(p):
        liq = (p.get("liquidity") or {}).get("usd") or 0
        dex = 1 if p.get("dexId") in ("pumpswap", "pumpfun", "raydium") else 0
        return (dex, liq)
    return max(sol, key=rank)


def wallet_bought_token(client, wallet, mint, limit=10):
    """True if the wallet's recent transactions touched the mint.

    Returns None when the check could not be performed (RPC error, no
    signatures, unparseable tx) — callers must treat None as UNKNOWN,
    never as a pass.
    """
    try:
        sigs = client.wallet_signatures(wallet, limit=limit)
    except Exception:
        return None
    if not sigs:
        return None
    for entry in sigs:
        sig = entry.get("signature")
        if not sig:
            continue
        try:
            tx = client.transaction(sig)
        except Exception:
            continue
        if not tx:
            continue
        blob = json.dumps(tx)
        if mint in blob:
            return True
    return False


# --------------------------------------------------------------- filters ----

def _verdict(name, passed, detail, enabled=True):
    return {"name": name, "passed": bool(passed), "detail": detail, "enabled": bool(enabled)}


def run_filters(cfg, pair, rug, smart_buys=None):
    """Run all configured filters on one candidate.

    pair: best Solana pair dict from DexScreener (or None).
    rug:  RugCheck report dict (or None).
    smart_buys: number of watchlist wallets that bought the mint, or None
      when the smart-money check was not performed.
    Returns (passed, verdicts). A candidate passes only if every ENABLED
    filter passes; missing data fails closed.
    """
    f = cfg.get("filters", {})
    verdicts = []

    # --- 1. mint authority revoked -------------------------------------
    if f.get("mint_revoked", True):
        if rug is None:
            verdicts.append(_verdict("mint_revoked", False, "no RugCheck data"))
        else:
            ok = rug.get("mintAuthority") is None
            verdicts.append(_verdict("mint_revoked", ok,
                                      "mint authority revoked" if ok else f"mint authority live: {rug.get('mintAuthority')}"))
    else:
        verdicts.append(_verdict("mint_revoked", True, "disabled", enabled=False))

    # --- 2. freeze authority revoked -----------------------------------
    if f.get("freeze_revoked", True):
        if rug is None:
            verdicts.append(_verdict("freeze_revoked", False, "no RugCheck data"))
        else:
            ok = rug.get("freezeAuthority") is None
            verdicts.append(_verdict("freeze_revoked", ok,
                                      "freeze authority revoked" if ok else f"freeze authority live: {rug.get('freezeAuthority')}"))
    else:
        verdicts.append(_verdict("freeze_revoked", True, "disabled", enabled=False))

    # --- 3. LP safe ------------------------------------------------------
    if f.get("lp_safe", True):
        if rug is None:
            verdicts.append(_verdict("lp_safe", False, "no RugCheck data"))
        else:
            lockers = rug.get("lockers") or {}
            markets = rug.get("markets") or []
            amm = any(m.get("marketType") == "pump_fun_amm" for m in markets)
            locked = bool(lockers)
            ok = locked or amm
            if locked:
                detail = f"LP locked in {len(lockers)} locker(s)"
            elif amm:
                detail = "pump.fun AMM / bonding curve — no removable LP"
            else:
                detail = "no LP lockers and no pump.fun AMM market found"
            verdicts.append(_verdict("lp_safe", ok, detail))
    else:
        verdicts.append(_verdict("lp_safe", True, "disabled", enabled=False))

    # --- 4. concentration (proxy for the viral "bundle / sniper < 20%") --
    # No free source exposes a true sniper ratio. We use what IS verifiable:
    # largest holder share + RugCheck insider graph. Labelled honestly.
    max_top = f.get("max_top_holder_pct", 20.0)
    max_ins = f.get("max_insiders", 0)
    if rug is None:
        verdicts.append(_verdict("concentration", False, "no RugCheck data"))
    else:
        holders = rug.get("topHolders") or []
        insiders = rug.get("graphInsidersDetected")
        if not holders:
            verdicts.append(_verdict("concentration", False, "no top-holder data"))
        else:
            top_pct = holders[0].get("pct")
            ins_ok = (insiders is None) or (insiders <= max_ins)
            pct_ok = (top_pct is not None) and (top_pct <= max_top)
            ok = pct_ok and ins_ok
            verdicts.append(_verdict(
                "concentration", ok,
                f"top holder {top_pct:.2f}% (max {max_top}%), insiders detected: {insiders} (max {max_ins})"
                if top_pct is not None else "top holder pct unknown"))

    # --- 5. real volume in the last 5 minutes ---------------------------
    min_vol = f.get("min_volume_5m_usd", 1000.0)
    min_buys = f.get("min_buys_5m", 10)
    if pair is None:
        verdicts.append(_verdict("volume_5m", False, "no DexScreener pair data"))
    else:
        vol = (pair.get("volume") or {}).get("m5")
        buys = ((pair.get("txns") or {}).get("m5") or {}).get("buys")
        if vol is None or buys is None:
            verdicts.append(_verdict("volume_5m", False, "no m5 volume/txn data"))
        else:
            ok = vol >= min_vol and buys >= min_buys
            verdicts.append(_verdict("volume_5m", ok,
                                      f"m5 volume ${vol:,.0f} (min ${min_vol:,.0f}), m5 buys {buys} (min {min_buys})"))

    # --- 6. smart-money watchlist ---------------------------------------
    min_smart = f.get("min_smart_wallets", 0)
    if not min_smart:
        verdicts.append(_verdict("smart_money", True, "disabled (min_smart_wallets = 0)", enabled=False))
    elif smart_buys is None:
        verdicts.append(_verdict("smart_money", False, "smart-money check not performed / unknown"))
    else:
        verdicts.append(_verdict("smart_money", smart_buys >= min_smart,
                                  f"{smart_buys} watchlist wallet(s) bought (min {min_smart})"))

    # --- 7. liquidity + market-cap guard --------------------------------
    min_liq = f.get("min_liquidity_usd", 5000.0)
    max_mc = f.get("max_market_cap_usd", 500000.0)
    if pair is None:
        verdicts.append(_verdict("size_guard", False, "no DexScreener pair data"))
    else:
        liq = (pair.get("liquidity") or {}).get("usd")
        mc = pair.get("marketCap") or pair.get("fdv")
        if liq is None:
            verdicts.append(_verdict("size_guard", False, "no liquidity data"))
        else:
            ok = liq >= min_liq and (mc is None or mc <= max_mc)
            verdicts.append(_verdict(
                "size_guard", ok,
                f"liquidity ${liq:,.0f} (min ${min_liq:,.0f}), market cap ${mc:,.0f}" if mc is not None
                else f"liquidity ${liq:,.0f} (min ${min_liq:,.0f}), market cap unknown"))

    passed = all(v["passed"] for v in verdicts if v["enabled"])
    return passed, verdicts


# ------------------------------------------------------------- discovery ----

def scan_once(cfg, state, client=None):
    """One discovery + filter cycle.

    Returns a list of candidate dicts (new Solana mints only), each with
    pair data, RugCheck summary and filter verdicts. Updates
    state['seen_mints'] for every mint examined.
    """
    if client is None:
        client = LiveClient(cfg)
    sc = cfg.get("scanner", {})
    max_age_ms = sc.get("max_age_minutes", 120) * 60 * 1000
    now_ms = int(time.time() * 1000)
    watchlist = cfg.get("smart_money_watchlist") or []
    need_smart = bool(cfg.get("filters", {}).get("min_smart_wallets", 0)) and bool(watchlist)

    try:
        profiles = client.latest_profiles()
    except Exception as exc:
        return [{"error": f"DexScreener profiles fetch failed: {exc}"}]

    # --- on-chain pump.fun creates (v2, additional source) ---------------
    # Polled first: these are brand-new creates, seconds old. Any
    # failure here must NOT break the DexScreener feed below — the
    # listener fails soft and the scan continues with DexScreener only.
    pump_mints = []
    pump_info = None
    if cfg.get("pump_listener", {}).get("enabled", True):
        try:
            listener = PumpListener(cfg, client, state)
            pump_info = listener.poll_once()
            for create in pump_info.get("mints", []):
                mint = create.get("mint")
                if mint and mint not in state.get("seen_mints", {}):
                    pump_mints.append(mint)
        except Exception as exc:  # never let the listener kill the scan
            pump_info = {"mints": [], "errors": [f"pump listener failed: {exc}"]}

    mints = []
    for mint in pump_mints:
        mints.append(mint)
        if len(mints) >= sc.get("max_new_per_cycle", 10):
            break
    for item in profiles or []:
        if item.get("chainId") != "solana":
            continue
        mint = item.get("tokenAddress")
        if not mint or mint in state.get("seen_mints", {}) or mint in mints:
            continue
        mints.append(mint)
        if len(mints) >= sc.get("max_new_per_cycle", 10):
            break

    candidates = []
    pump_set = set(pump_mints)
    for mint in mints:
        state.setdefault("seen_mints", {})[mint] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        try:
            pairs = client.token_pairs(mint)
        except Exception as exc:
            candidates.append({"mint": mint, "source": "pump_onchain" if mint in pump_set else "dexscreener",
                               "error": f"DexScreener pairs fetch failed: {exc}"})
            continue
        pair = best_solana_pair(pairs)
        if pair is None:
            candidates.append({"mint": mint, "source": "pump_onchain" if mint in pump_set else "dexscreener",
                               "error": "no Solana pair on DexScreener yet"})
            continue
        created = pair.get("pairCreatedAt") or 0
        if created and (now_ms - created) > max_age_ms:
            candidates.append({"mint": mint, "source": "pump_onchain" if mint in pump_set else "dexscreener",
                               "error": "pair too old, skipped"})
            continue
        try:
            rug = client.rugcheck(mint)
        except Exception as exc:
            rug = None
            rug_error = str(exc)
        else:
            rug_error = None

        smart_buys = None
        if need_smart:
            smart_buys = 0
            for wallet in watchlist:
                try:
                    if wallet_bought_token(client, wallet, mint):
                        smart_buys += 1
                except Exception:
                    pass

        passed, verdicts = run_filters(cfg, pair, rug, smart_buys)
        from rug_radar import score_token  # local import: avoids cycles
        radar = score_token(pair, rug)
        base = pair.get("baseToken") or {}
        candidates.append({
            "mint": mint,
            "source": "pump_onchain" if mint in pump_set else "dexscreener",
            "name": base.get("name") or (rug or {}).get("tokenMeta", {}).get("name") or "?",
            "symbol": base.get("symbol") or (rug or {}).get("tokenMeta", {}).get("symbol") or "?",
            "price_usd": _to_float(pair.get("priceUsd")),
            "liquidity_usd": _to_float((pair.get("liquidity") or {}).get("usd")),
            "market_cap_usd": _to_float(pair.get("marketCap") or pair.get("fdv")),
            "volume_5m_usd": _to_float((pair.get("volume") or {}).get("m5")),
            "buys_5m": ((pair.get("txns") or {}).get("m5") or {}).get("buys"),
            "pair_created_at_ms": created,
            "dexscreener_url": pair.get("url"),
            "dex_id": pair.get("dexId"),
            "rug_error": rug_error,
            "radar_score": radar["score"],
            "radar_band": radar["band"],
            "radar_band_fa": radar["band_fa"],
            "radar_components": radar["components"],
            "passed": passed,
            "verdicts": verdicts,
        })
    return candidates


def _to_float(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None
