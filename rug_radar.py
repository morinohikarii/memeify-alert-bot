"""Memeify — Rug Radar: a 0-100 safety score for any Solana mint.

Built ONLY from data the bot already fetches (no new source):
  * RugCheck report: mint/freeze authority, LP lockers, markets,
    top holders (excluding the pool / bonding-curve accounts),
    insider graph.
  * DexScreener pair: liquidity, 5-minute volume / buys, pair age.

Bands:
  80+  relatively safe   (green)   — most checks clean
  50-79 caution          (yellow)  — tradeable, but watch the reasons
  <50  danger            (red)     — one or more hard red flags

The score is a RISK HEURISTIC, not a guarantee. A high score means
"nothing obviously wrong was found", never "this coin will go up".
Missing data scores 0 for that component (fail closed) and the reason
is listed, so a low score always explains itself.

One honest adjustment: on pump.fun the bonding curve itself holds most
of the supply at launch, so the largest holder is usually the curve /
pool account, not a person. Holders whose token account appears as a
market's liquidityA/liquidityB are the pool, and are excluded from the
concentration check. The exclusion is shown in the reasons.
"""

import sys
import time

from i18n import (band_label, component_label, t, translate_detail,
                  translate_error, translate_reason)

# ---------------------------------------------------------------- scoring ----

# (name, max points) — the rubric. Keep the total at 100.
COMPONENTS = [
    ("mint_revoked", 20),
    ("freeze_revoked", 15),
    ("lp_safe", 20),
    ("concentration", 15),
    ("insiders", 10),
    ("liquidity", 10),
    ("activity", 10),
]
MAX_SCORE = sum(max_pts for _, max_pts in COMPONENTS)


def band_for(score):
    """(band key, Persian label, emoji) for a score."""
    if score >= 80:
        return ("safe", "نسبتاً امن", "🟢")
    if score >= 50:
        return ("caution", "احتیاط", "🟡")
    return ("danger", "خطرناک", "🔴")


def _pool_accounts(rug):
    """Identifiers of pool / bonding-curve accounts.

    A market's liquidityA/liquidityB are the pool's token accounts
    (or their owner). Live evidence 2026-12-10, two pump.fun tokens:
    the largest holder's token-account ADDRESS matched liquidityA in
    one case, and its OWNER matched liquidityB in the other. Both
    forms are treated as the pool.
    """
    pool = set()
    for market in (rug or {}).get("markets") or []:
        for key in ("liquidityA", "liquidityB"):
            addr = market.get(key)
            if addr:
                pool.add(addr)
    return pool


def _is_pool_holder(holder, pool):
    """True when a top-holder entry is the pool / bonding curve."""
    return holder.get("address") in pool or holder.get("owner") in pool


def score_token(pair, rug, now_ms=None):
    """Score one token from already-fetched DexScreener pair + RugCheck.

    pair: best Solana pair dict (or None). rug: RugCheck report (or None).
    Returns {"score", "band", "band_fa", "emoji", "reasons", "components"}.
    Never raises on missing data — unknown components score 0 and the
    reason says so.
    """
    now_ms = now_ms if now_ms is not None else int(time.time() * 1000)
    components = []
    reasons = []

    def add(name, max_pts, points, detail):
        components.append({"name": name, "max": max_pts, "points": points, "detail": detail})

    # --- 1. mint authority (20) ----------------------------------------
    if rug is None:
        add("mint_revoked", 20, 0, "no RugCheck data")
        reasons.append("بدون داده‌ی RugCheck — نمی‌توان mint authority را چک کرد")
    elif rug.get("mintAuthority") is None:
        add("mint_revoked", 20, 20, "mint authority revoked")
    else:
        add("mint_revoked", 20, 0, f"mint authority live: {rug.get('mintAuthority')}")
        reasons.append("⚠️ mint authority هنوز فعال است — سازنده می‌تواند کوین جدید بسازد")

    # --- 2. freeze authority (15) --------------------------------------
    if rug is None:
        add("freeze_revoked", 15, 0, "no RugCheck data")
    elif rug.get("freezeAuthority") is None:
        add("freeze_revoked", 15, 15, "freeze authority revoked")
    else:
        add("freeze_revoked", 15, 0, f"freeze authority live: {rug.get('freezeAuthority')}")
        reasons.append("⚠️ freeze authority هنوز فعال است — حساب‌ها می‌توانند فریز شوند")

    # --- 3. LP safety (20) ----------------------------------------------
    if rug is None:
        add("lp_safe", 20, 0, "no RugCheck data")
    else:
        lockers = rug.get("lockers") or {}
        markets = rug.get("markets") or []
        amm = any(m.get("marketType") in ("pump_fun_amm", "pump_fun") for m in markets)
        if lockers:
            add("lp_safe", 20, 20, f"LP locked in {len(lockers)} locker(s)")
        elif amm:
            add("lp_safe", 20, 12, "pump.fun bonding curve / AMM — no removable LP (pre-migration)")
        elif markets:
            add("lp_safe", 20, 4, "AMM market exists but no LP lock found")
            reasons.append("⚠️ نقدینگی قفل نشده — سازنده می‌تواند LP را بردارد")
        else:
            add("lp_safe", 20, 0, "no LP lockers and no AMM market found")
            reasons.append("⚠️ هیچ قفل نقدینگی و مارکتی پیدا نشد")

    # --- 4. concentration (15) ------------------------------------------
    # Exclude pool/curve accounts; score the largest PERSON holder.
    if rug is None:
        add("concentration", 15, 0, "no RugCheck data")
    else:
        pool = _pool_accounts(rug)
        holders = [h for h in (rug.get("topHolders") or [])
                   if not _is_pool_holder(h, pool)]
        if not holders:
            add("concentration", 15, 0, "no (non-pool) top-holder data")
            reasons.append("بدون داده‌ی هولدرها — تمرکز مالکیت نامشخص است")
        else:
            top_pct = holders[0].get("pct")
            if top_pct is None:
                add("concentration", 15, 0, "top holder pct unknown")
                reasons.append("سهم بزرگ‌ترین هولدر نامشخص است")
            else:
                if top_pct <= 5:
                    pts = 15
                elif top_pct <= 10:
                    pts = 12
                elif top_pct <= 20:
                    pts = 8
                elif top_pct <= 35:
                    pts = 3
                else:
                    pts = 0
                add("concentration", 15, pts,
                    f"largest non-pool holder {top_pct:.2f}%"
                    + (f" (excluded {len((rug.get('topHolders') or [])) - len(holders)} pool account(s))" if len(holders) < len(rug.get("topHolders") or []) else ""))
                if pts <= 3:
                    reasons.append(f"⚠️ بزرگ‌ترین هولدر (غیر از استخر) {top_pct:.1f}٪ دارد — تمرکز بالا")

    # --- 5. insiders (10) ------------------------------------------------
    if rug is None:
        add("insiders", 10, 0, "no RugCheck data")
    else:
        insiders = rug.get("graphInsidersDetected")
        if insiders is None:
            add("insiders", 10, 0, "insider data unavailable")
            reasons.append("داده‌ی اینسایدر در دسترس نیست")
        elif insiders == 0:
            add("insiders", 10, 10, "0 insiders detected")
        elif insiders == 1:
            add("insiders", 10, 6, "1 insider detected")
            reasons.append("۱ اینسایدر شناسایی شده")
        elif insiders == 2:
            add("insiders", 10, 3, "2 insiders detected")
            reasons.append("⚠️ ۲ اینسایدر شناسایی شده")
        else:
            add("insiders", 10, 0, f"{insiders} insiders detected")
            reasons.append(f"⚠️ {insiders} اینسایدر شناسایی شده")

    # --- 6. liquidity (10) -----------------------------------------------
    if pair is None:
        add("liquidity", 10, 0, "no DexScreener pair data")
        reasons.append("بدون داده‌ی DexScreener — نقدینگی نامشخص است")
    else:
        liq = (pair.get("liquidity") or {}).get("usd")
        if liq is None:
            # pump.fun bonding curve: no USD liquidity figure exists yet.
            # Partial credit — this is normal pre-migration, not a red flag.
            add("liquidity", 10, 5, "bonding curve — no USD liquidity figure (normal pre-migration)")
        elif liq >= 50000:
            add("liquidity", 10, 10, f"liquidity ${liq:,.0f}")
        elif liq >= 20000:
            add("liquidity", 10, 8, f"liquidity ${liq:,.0f}")
        elif liq >= 5000:
            add("liquidity", 10, 5, f"liquidity ${liq:,.0f}")
        elif liq > 0:
            add("liquidity", 10, 2, f"liquidity ${liq:,.0f}")
            reasons.append(f"⚠️ نقدینگی کم: ${liq:,.0f}")
        else:
            add("liquidity", 10, 0, "liquidity $0")
            reasons.append("⚠️ نقدینگی صفر است")

    # --- 7. activity (10) -------------------------------------------------
    if pair is None:
        add("activity", 10, 0, "no DexScreener pair data")
    else:
        vol = (pair.get("volume") or {}).get("m5")
        buys = ((pair.get("txns") or {}).get("m5") or {}).get("buys")
        if vol is None or buys is None:
            add("activity", 10, 0, "no m5 volume/txn data")
            reasons.append("بدون داده‌ی حجم ۵ دقیقه")
        elif vol >= 10000 and buys >= 50:
            add("activity", 10, 10, f"m5 volume ${vol:,.0f}, {buys} buys")
        elif vol >= 1000 and buys >= 10:
            add("activity", 10, 6, f"m5 volume ${vol:,.0f}, {buys} buys")
        elif vol > 0:
            add("activity", 10, 3, f"m5 volume ${vol:,.0f}, {buys} buys")
            reasons.append("فعالیت معاملاتی کم است")
        else:
            add("activity", 10, 0, "no m5 volume")
            reasons.append("⚠️ هیچ معامله‌ای در ۵ دقیقه‌ی اخیر نیست")

    score = sum(c["points"] for c in components)
    band, band_fa, emoji = band_for(score)
    if rug is not None and rug.get("rugged"):
        reasons.insert(0, "⛔️ RugCheck این توکن را rugged علامت زده است")
    return {
        "score": score,
        "max_score": MAX_SCORE,
        "band": band,
        "band_fa": band_fa,
        "emoji": emoji,
        "reasons": reasons,
        "components": components,
        "rugcheck_score": (rug or {}).get("score_normalised"),
    }


def score_mint(client, mint):
    """Fetch pair + RugCheck for a mint and score it.

    Returns the score_token() dict plus mint/name/symbol, or
    {"error": ...} when a fetch fails. Never raises.
    """
    try:
        pairs = client.token_pairs(mint)
    except Exception as exc:
        return {"mint": mint, "error": f"DexScreener pairs fetch failed: {exc}"}
    from scanner import best_solana_pair
    pair = best_solana_pair(pairs)
    if pair is None:
        return {"mint": mint, "error": "no Solana pair on DexScreener yet"}
    try:
        rug = client.rugcheck(mint)
    except Exception:
        rug = None
    result = score_token(pair, rug)
    base = pair.get("baseToken") or {}
    result.update({
        "mint": mint,
        "name": base.get("name") or (rug or {}).get("tokenMeta", {}).get("name") or "?",
        "symbol": base.get("symbol") or (rug or {}).get("tokenMeta", {}).get("symbol") or "?",
        "price_usd": pair.get("priceUsd"),
        "liquidity_usd": (pair.get("liquidity") or {}).get("usd"),
        "dexscreener_url": pair.get("url"),
    })
    return result


def format_score(result, lang="fa"):
    """One localized human-readable block for a score result."""
    if result.get("error"):
        return f"❌ {result.get('mint', '')[:16]}… — {translate_error(result['error'], lang)}"
    lines = [
        t(lang, "score_title", emoji=result["emoji"],
          name=result.get("name"), symbol=result.get("symbol")),
        t(lang, "score_line", score=result["score"],
          max_score=result["max_score"],
          band=band_label(result.get("band"), lang)),
        "",
    ]
    for c in result["components"]:
        lines.append(
            f"• {component_label(c['name'], lang)}: {c['points']}/{c['max']} — "
            f"{translate_detail(c['detail'], lang)}")
    if result.get("reasons"):
        lines.append("")
        lines.append(t(lang, "warnings"))
        for r in result["reasons"]:
            lines.append(f"  {translate_reason(r, lang)}")
    if result.get("dexscreener_url"):
        lines.append("")
        lines.append(f"🔗 {result['dexscreener_url']}")
    lines.append("")
    lines.append(t(lang, "score_warning"))
    return "\n".join(lines)

# --------------------------------------------------------------------- CLI ----

def main(argv=None):
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from scanner import LiveClient
    from storage import load_config

    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help"):
        print("Usage: python3 rug_radar.py <mint> [mint ...]")
        print("Scores one or more Solana mints (live DexScreener + RugCheck).")
        return 0
    cfg = load_config()
    client = LiveClient(cfg)
    rc = 0
    for mint in argv:
        result = score_mint(client, mint)
        print(format_score(result))
        print()
        if result.get("error"):
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
