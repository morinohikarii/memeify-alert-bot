"""Memeify — JSON file storage (stdlib only).

State lives in data/state.json:
  seen_mints: {mint: iso-timestamp first seen}
  positions:  [open paper positions]   \
  trades:     [closed paper trades, newest last]   > Mori's own portfolio
  balance_usd: virtual cash balance   /  (moved under users["<admin_user_id>"]
  users:      {user_id: {balance_usd, positions, trades, topup}} — one
              virtual portfolio per Telegram user (manual trading)
  alerts_on:  whether Telegram alerts are enabled
  stats:      cached counters (recomputed from trades on load)
"""

import json
import os

STATE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "state.json")

# Mori's Telegram id — the admin. The ORIGINAL global portfolio
# (balance_usd / positions / trades at the top level) is HIS portfolio;
# migrate_main_to_users() moves it under users["<admin_user_id>"] once.
def load_config(path=None):
    """Load config.json next to this file."""
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _load_admin_user_id():
    """The admin's Telegram id, from "admin_user_id" in config.json.

    Falls back to "0" (not configured) when missing/unreadable.
    """
    try:
        cfg = load_config()
    except Exception:
        return "0"
    return str(cfg.get("admin_user_id") or 0)


ADMIN_USER_ID = _load_admin_user_id()

STARTING_BALANCE_DEFAULT = 110.0


def _fresh_user_portfolio(starting_balance):
    """A brand-new per-user paper portfolio (virtual money only)."""
    return {
        "balance_usd": float(starting_balance),
        "positions": [],
        "trades": [],
        # virtual-money top-ups: {"date": "YYYY-MM-DD", "amount_usd": 0.0}
        "topup": {"date": None, "amount_usd": 0.0},
    }


def default_state():
    return {
        "seen_mints": {},
        "positions": [],
        "trades": [],
        "balance_usd": None,  # None = use config starting balance
        "alerts_on": True,
        "total_alerts": 0,
        # panel (v2): alert records for the web dashboard + daily counters.
        "recent_alerts": [],
        "daily": {},
        # panel (v2): mints the user wants live prices for.
        "mint_watchlist": [],
        # panel (v2, Itachi-style redesign): last scored candidates with
        # radar sub-scores + per-cycle scan events for the activity log.
        "recent_scores": [],
        "recent_activity": [],
        # on-chain pump.fun listener cursor (v2): last signature seen on
        # the pump program + a bounded set of seen signatures, so a
        # restart does not reprocess / re-report old transactions.
        "pump": {"last_signature": None, "seen_signatures": []},
        # smart-money watcher (v2): signatures already examined per
        # wallet, so a restart does not re-alert old buys.
        "smart_money": {"seen_signatures": {}},
        # paper-trading league (v2): one sub-portfolio per strategy.
        "league": {"portfolios": {}},
        # manual paper trading (v2): per-user portfolios.
        # Mori's own portfolio is the original top-level balance_usd /
        # positions / trades until migrate_main_to_users() moves it here
        # under users["<admin_user_id>"]; other users live here from the start.
        "users": {},
        # bot UI language per Telegram user: {user_id: fa|en|ru|zh}.
        # Additive and separate from portfolios; old state files simply
        # gain this empty map on load and are detected on next contact.
        "user_lang": {},
    }


def get_user_portfolio(state, user_id, cfg=None):
    """The paper portfolio dict for one Telegram user id.

    Mori (0) owns the original global portfolio: before
    migration that IS the top-level state dict itself, so his history
    is preserved with zero data movement; after migration it is
    users["<admin_user_id>"]. Other users get their own sub-dict under
    state["users"], created on demand with the starting balance.
    The returned dict is the LIVE dict inside ``state`` (mutate it,
    then save_state).
    """
    uid = str(user_id)
    users = state.setdefault("users", {})
    if uid == ADMIN_USER_ID:
        if ADMIN_USER_ID in users:
            return users[ADMIN_USER_ID]
        return state  # pre-migration: the top level IS Mori's portfolio
    starting = STARTING_BALANCE_DEFAULT
    if cfg is not None:
        starting = float(cfg.get("paper", {}).get("starting_balance_usd",
                                                  STARTING_BALANCE_DEFAULT))
    pf = users.setdefault(uid, _fresh_user_portfolio(starting))
    pf.setdefault("balance_usd", float(starting))
    pf.setdefault("positions", [])
    pf.setdefault("trades", [])
    pf.setdefault("topup", {"date": None, "amount_usd": 0.0})
    return pf


def migrate_main_to_users(state):
    """Move the original global portfolio into Mori's user portfolio.

    One-time, idempotent: only runs when users["<admin_user_id>"] does not
    exist yet AND the top level actually holds a portfolio
    (balance set, or positions/trades present). After the move the top
    level is left empty (balance None, no positions/trades) so no code
    path can double-count it. Returns True when something moved.
    """
    users = state.setdefault("users", {})
    if ADMIN_USER_ID in users:
        return False
    balance = state.get("balance_usd")
    positions = state.get("positions") or []
    trades = state.get("trades") or []
    if balance is None and not positions and not trades:
        return False
    users[ADMIN_USER_ID] = {
        "balance_usd": float(balance) if balance is not None else None,
        "positions": positions,
        "trades": trades,
        "topup": {"date": None, "amount_usd": 0.0},
    }
    state["balance_usd"] = None
    state["positions"] = []
    state["trades"] = []
    return True


def load_state(path=STATE_PATH):
    """Load state from disk; return defaults when missing or corrupt."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return default_state()
        merged = default_state()
        merged.update(data)
        return merged
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return default_state()


def save_state(state, path=STATE_PATH):
    """Save state atomically (write temp file, then replace)."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_config(path=None):
    """Load config.json next to this file."""
    if path is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
