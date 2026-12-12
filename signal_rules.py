"""Memeify signal builder — per-user custom rules (paper only).

Rules live in the user portfolio dict: pf["signal_rules"] = [rule, ...]
rule = {id, mint, symbol, tf, conditions[<=3], logic and|or,
        action alert|buy|sell, usd, sl_pct, tp_pct, enabled,
        cooldown_sec, last_fired, last_state}
Engine: check_rules(state, candle_provider, now) -> events; the bot
executes alert/buy/sell. Edge-triggered (fires when conditions become
true) + cooldown, so a rule never spams while conditions stay true.
"""

import time
import uuid

import indicators

MAX_RULES = 10
TFS = ("1m", "5m", "15m", "1h", "4h", "1d")
ACTIONS = ("alert", "buy", "sell")


def list_rules(pf):
    return list((pf or {}).get("signal_rules") or [])


def validate_rule(rule):
    """(clean_rule, error_code). Pure."""
    rule = dict(rule or {})
    mint = str(rule.get("mint") or "").strip()
    if not mint or len(mint) > 64:
        return None, "invalid_mint"
    tf = rule.get("tf") or "15m"
    if tf not in TFS:
        return None, "invalid_tf"
    conditions = rule.get("conditions") or []
    if not conditions or len(conditions) > 3:
        return None, "invalid_conditions"
    clean_conds = []
    for cond in conditions:
        kind = (cond or {}).get("type")
        if kind not in indicators.CONDITION_TYPES:
            return None, "invalid_condition"
        clean = {"type": kind}
        if cond.get("value") is not None:
            try:
                clean["value"] = float(cond["value"])
            except (TypeError, ValueError):
                return None, "invalid_value"
        if cond.get("bars") is not None:
            try:
                clean["bars"] = max(1, min(100, int(cond["bars"])))
            except (TypeError, ValueError):
                return None, "invalid_value"
        clean_conds.append(clean)
    logic = rule.get("logic") or "and"
    if logic not in ("and", "or"):
        return None, "invalid_logic"
    action = rule.get("action") or "alert"
    if action not in ACTIONS:
        return None, "invalid_action"
    usd = rule.get("usd")
    if action == "buy":
        try:
            usd = float(usd)
        except (TypeError, ValueError):
            return None, "invalid_usd"
        if usd < 1:
            return None, "invalid_usd"
    clean = {
        "id": rule.get("id") or uuid.uuid4().hex[:10],
        "mint": mint,
        "symbol": str(rule.get("symbol") or mint)[:16],
        "tf": tf, "conditions": clean_conds, "logic": logic,
        "action": action, "usd": usd if action == "buy" else None,
        "sl_pct": rule.get("sl_pct"), "tp_pct": rule.get("tp_pct"),
        "enabled": bool(rule.get("enabled", True)),
        "cooldown_sec": int(rule.get("cooldown_sec") or 3600),
        "last_fired": rule.get("last_fired"),
        "last_state": bool(rule.get("last_state")),
        "preset": rule.get("preset"),
    }
    return clean, None


def add_rule(pf, rule):
    clean, err = validate_rule(rule)
    if err:
        return None, err
    rules = pf.setdefault("signal_rules", [])
    if len(rules) >= MAX_RULES:
        return None, "max_rules"
    rules.append(clean)
    return clean, None


def delete_rule(pf, rule_id):
    rules = (pf or {}).get("signal_rules") or []
    before = len(rules)
    pf["signal_rules"] = [r for r in rules if r.get("id") != rule_id]
    return len(pf["signal_rules"]) < before


def toggle_rule(pf, rule_id):
    for rule in (pf or {}).get("signal_rules") or []:
        if rule.get("id") == rule_id:
            rule["enabled"] = not rule.get("enabled", True)
            rule["last_state"] = False
            return rule["enabled"]
    return None


def describe_rule(rule, lang="fa"):
    preset = rule.get("preset")
    if preset in indicators.PRESETS:
        desc = indicators.it(lang, "preset_" + preset)
    else:
        parts = []
        for cond in rule.get("conditions") or []:
            label = cond["type"].replace("_", " ")
            if cond.get("value") is not None:
                label += f" {cond['value']:g}"
            parts.append(label)
        joiner = " + " if rule.get("logic") != "or" else " / "
        desc = joiner.join(parts)
        action = rule.get("action") or "alert"
        if action == "buy":
            desc += f" → buy ${float(rule.get('usd') or 0):,.0f}"
        elif action == "sell":
            desc += " → sell"
    return f"{rule.get('symbol') or rule.get('mint')} ({rule.get('tf')}) — {desc}"


def check_rules(state, candle_provider, now=None):
    """Evaluate every enabled rule; return fire events.

    candle_provider(mint, tf) -> candles list or None (cached by caller).
    Mutates rule last_state/last_fired in state; caller saves.
    Event: {user_id, rule, price}
    """
    now = time.time() if now is None else now
    events, cache = [], {}
    for uid, pf in ((state or {}).get("users") or {}).items():
        if not isinstance(pf, dict):
            continue
        for rule in pf.get("signal_rules") or []:
            if not rule.get("enabled", True):
                continue
            key = (rule.get("mint"), rule.get("tf") or "15m")
            if key not in cache:
                try:
                    cache[key] = candle_provider(*key)
                except Exception:
                    cache[key] = None
            candles = cache[key]
            if not candles or len(candles) < 30:
                continue
            result = indicators.evaluate_conditions(
                candles, rule.get("conditions"), rule.get("logic"))
            if result is None:
                continue
            was = bool(rule.get("last_state"))
            rule["last_state"] = bool(result)
            if not result or was:
                continue
            last = rule.get("last_fired") or 0
            if now - float(last) < int(rule.get("cooldown_sec") or 3600):
                continue
            rule["last_fired"] = now
            events.append({"user_id": uid, "rule": rule,
                           "price": float(candles[-1]["c"])})
    return events
