"""Tests for leaderboard.py + journal.py. No network, synthetic state.

Run: python3 -m unittest test_leaderboard_journal -v
(2026-12-12 is a Saturday, so 2026-12-07 / 14 / 21 are Mondays.)
"""

import json
import unittest
from datetime import datetime, timedelta, timezone

import journal
import leaderboard as lb

UTC = timezone.utc


def pf(balance, trades=(), positions=()):
    return {"balance_usd": balance, "positions": list(positions),
            "trades": list(trades)}


def trade(pnl_pct, closed_at, symbol="AAA"):
    return {"mint": "Mint" + symbol, "symbol": symbol, "pnl_usd": pnl_pct,
            "pnl_pct": pnl_pct, "size_usd": 10.0, "closed_at": closed_at}


def base_state():
    return {"users": {
        "111": pf(132.0, [trade(50.0, "2026-12-09T10:00:00Z")]),   # +20% all-time
        "222": pf(99.0, [trade(-10.0, "2026-12-09T10:00:00Z")]),   # -10%
        "333": pf(500.0),                                          # never opts in
        "444": pf(200.0),                                          # opts in, hidden
    }}


class TestOptInPrivacy(unittest.TestCase):
    def test_non_opted_and_hidden_excluded_and_no_ids_leaked(self):
        state = base_state()
        lb.set_opt_in(state, "111", True, "Alice")
        lb.set_opt_in(state, "222", True, "Bob")
        lb.set_opt_in(state, "444", True, "Ghost", hide=True)
        rows = lb.rankings(state, "all_time")
        self.assertEqual([r["display_name"] for r in rows], ["Alice", "Bob"])
        blob = json.dumps(rows) + json.dumps(lb.contest_status(state))
        for uid in ("111", "222", "333", "444"):
            self.assertNotIn(uid, blob)

    def test_opt_out_removes_from_board(self):
        state = base_state()
        lb.set_opt_in(state, "111", True, "Alice")
        lb.set_opt_in(state, "111", False)
        self.assertEqual(lb.rankings(state, "all_time"), [])
        self.assertEqual(lb.get_entry(state, "111")["display_name"], "Alice")

    def test_sanitize_display_name(self):
        self.assertEqual(lb.sanitize_display_name("  <b>Al</b>\n ice  "), "bAl/b ice")
        self.assertEqual(len(lb.sanitize_display_name("x" * 40)), 24)
        self.assertEqual(lb.sanitize_display_name(""), "Trader")
        self.assertEqual(lb.sanitize_display_name(None), "Trader")
        self.assertEqual(lb.sanitize_display_name("<>`\x00\x1f"), "Trader")


class TestRankingMath(unittest.TestCase):
    def test_all_time_and_weekly_math(self):
        state = base_state()
        lb.set_opt_in(state, "111", True, "Alice")
        lb.set_opt_in(state, "222", True, "Bob")
        state["contest"] = {"week_start": "2026-12-07",
                            "snapshots": {"111": 110.0, "222": 110.0},
                            "winners": []}
        weekly = lb.rankings(state, "weekly", viewer_uid="222")
        self.assertEqual(weekly[0]["display_name"], "Alice")
        self.assertEqual(weekly[0]["pnl_pct"], 20.0)    # 132 vs 110 snapshot
        self.assertEqual(weekly[0]["trades"], 1)        # closed in week
        self.assertEqual(weekly[1]["pnl_pct"], -10.0)
        self.assertFalse(weekly[0]["is_you"])
        self.assertTrue(weekly[1]["is_you"])
        all_time = lb.rankings(state, "all_time")
        self.assertEqual(all_time[0]["pnl_pct"], 20.0)  # 132 vs 110 start

    def test_open_position_valued_at_live_price_else_entry(self):
        state = {"users": {"111": pf(100.0, positions=[{
            "mint": "M1", "symbol": "AAA", "amount": 2.0,
            "entry_price": 5.0, "size_usd": 10.0}])}}
        lb.set_opt_in(state, "111", True, "Alice")
        self.assertEqual(lb.rankings(state, "all_time")[0]["pnl_pct"], 0.0)
        rows = lb.rankings(state, "all_time", prices={"M1": 10.0})
        self.assertEqual(rows[0]["pnl_pct"], 9.09)  # equity 120 vs 110

    def test_tie_break_more_trades_first(self):
        state = {"users": {
            "111": pf(121.0, [trade(1.0, "2026-12-09T10:00:00Z")]),
            "222": pf(121.0, [trade(1.0, "2026-12-09T10:00:00Z"),
                              trade(1.0, "2026-12-10T10:00:00Z")]),
        }}
        lb.set_opt_in(state, "111", True, "Alice")
        lb.set_opt_in(state, "222", True, "Bob")
        rows = lb.rankings(state, "all_time")
        self.assertEqual([r["display_name"] for r in rows], ["Bob", "Alice"])
        self.assertEqual([r["rank"] for r in rows], [1, 2])

    def test_bad_period_raises(self):
        with self.assertRaises(ValueError):
            lb.rankings(base_state(), "daily")


class TestContest(unittest.TestCase):
    def _contest_state(self):
        state = base_state()
        lb.set_opt_in(state, "111", True, "Alice")
        lb.set_opt_in(state, "222", True, "Bob")
        lb.set_opt_in(state, "444", True, "Ghost", hide=True)
        state["contest"] = {"week_start": "2026-12-07",
                            "snapshots": {"111": 110.0, "222": 110.0,
                                          "444": 110.0},
                            "winners": []}
        return state

    def test_rollover_picks_winner_and_resnapshots(self):
        state = self._contest_state()
        now = datetime(2026, 12, 14, 1, 0, tzinfo=lb.TEHRAN_TZ)  # Monday
        result = lb.maybe_rollover(state, now=now)
        self.assertTrue(result["rolled"])
        self.assertEqual(result["week_start"], "2026-12-14")
        self.assertEqual(result["winner"]["display_name"], "Alice")
        self.assertEqual(result["winner"]["pnl_pct"], 20.0)
        self.assertNotIn("uid", result["winner"])  # public dict, no id
        self.assertEqual(state["contest"]["snapshots"]["111"], 132.0)
        self.assertEqual(state["contest"]["winners"][-1]["uid"], "111")
        # badge shows on the champion's row + own profile lookup
        rows = lb.rankings(state, "weekly")
        self.assertEqual(rows[0]["badge"], "🏆")
        self.assertEqual(lb.badge_for(state, "111")["wins"], 1)
        self.assertIsNone(lb.badge_for(state, "222"))
        # same week again: no-op
        self.assertFalse(lb.maybe_rollover(state, now=now)["rolled"])

    def test_idle_user_cannot_win(self):
        state = {"users": {
            "111": pf(110.0),  # idle 0%
            "222": pf(104.5, [trade(-5.0, "2026-12-09T10:00:00Z")]),
        }}
        lb.set_opt_in(state, "111", True, "Idle")
        lb.set_opt_in(state, "222", True, "Active")
        state["contest"] = {"week_start": "2026-12-07",
                            "snapshots": {"111": 110.0, "222": 110.0},
                            "winners": []}
        result = lb.maybe_rollover(
            state, now=datetime(2026, 12, 14, 1, 0, tzinfo=lb.TEHRAN_TZ))
        self.assertEqual(result["winner"]["display_name"], "Active")
        self.assertEqual(result["winner"]["pnl_pct"], -5.0)

    def test_no_eligible_winner(self):
        state = {"users": {"111": pf(110.0)}}
        lb.set_opt_in(state, "111", True, "Idle")
        state["contest"] = {"week_start": "2026-12-07",
                            "snapshots": {"111": 110.0}, "winners": []}
        result = lb.maybe_rollover(
            state, now=datetime(2026, 12, 21, 1, 0, tzinfo=lb.TEHRAN_TZ))
        self.assertTrue(result["rolled"])          # skipped week collapses
        self.assertIsNone(result["winner"])
        self.assertEqual(result["week_start"], "2026-12-21")
        self.assertEqual(state["contest"]["winners"], [])

    def test_initialize_then_midweek_optin_snapshot_not_reset(self):
        state = base_state()
        lb.set_opt_in(state, "111", True, "Alice")
        wed = datetime(2026, 12, 9, 12, 0, tzinfo=lb.TEHRAN_TZ)
        result = lb.maybe_rollover(state, now=wed)
        self.assertTrue(result["initialized"])
        self.assertEqual(result["week_start"], "2026-12-07")
        self.assertEqual(state["contest"]["snapshots"], {"111": 132.0})
        # Bob joins mid-week: baseline = equity at opt-in
        lb.set_opt_in(state, "222", True, "Bob", now=wed)
        self.assertEqual(state["contest"]["snapshots"]["222"], 99.0)
        # opt out + back in after balance change: snapshot NOT reset
        state["users"]["222"]["balance_usd"] = 50.0
        lb.set_opt_in(state, "222", False)
        lb.set_opt_in(state, "222", True, "Bob")
        self.assertEqual(state["contest"]["snapshots"]["222"], 99.0)

    def test_contest_status_shape_no_ids(self):
        state = self._contest_state()
        status = lb.contest_status(
            state, now=datetime(2026, 12, 9, 12, 0, tzinfo=lb.TEHRAN_TZ))
        self.assertEqual(status["week_start"], "2026-12-07")
        self.assertTrue(status["ends_at"].startswith("2026-12-14T00:00:00"))
        self.assertEqual(status["participants"], 2)  # hidden excluded
        self.assertEqual(status["leader"]["display_name"], "Alice")
        self.assertIsNone(status["last_winner"])
        self.assertNotIn("111", json.dumps(status))

    def test_week_start_tehran_boundary(self):
        # Sunday 23:00 Tehran still belongs to the week of Mon Dec 7;
        # Monday 00:30 Tehran starts the Dec 14 week. In UTC the latter
        # is still Sunday — Tehran date must win.
        sun = datetime(2026, 12, 13, 23, 0, tzinfo=lb.TEHRAN_TZ)
        mon_utc = datetime(2026, 12, 13, 21, 0, tzinfo=UTC)  # Mon 00:30 Tehran
        self.assertEqual(lb.week_start_date(sun).isoformat(), "2026-12-07")
        self.assertEqual(lb.week_start_date(mon_utc).isoformat(), "2026-12-14")


class TestJournal(unittest.TestCase):
    def test_add_entry_skip_and_validation(self):
        state = {}
        entry, err = journal.add_entry(state, "111", "MintA", "AAA", "buy",
                                       reason="momentum", note="  breaking   out ")
        self.assertIsNone(err)
        self.assertEqual(entry["note"], "breaking out")
        self.assertIsNone(entry["pnl_pct"])
        skipped, err = journal.add_entry(state, "111", "MintB", "BBB", "buy")
        self.assertIsNone(err)
        self.assertIsNone(skipped["reason"])  # skip allowed
        _e, err = journal.add_entry(state, "111", "MintC", "CCC", "buy",
                                    reason="vibes")
        self.assertIsNotNone(err)
        _e, err = journal.add_entry(state, "111", "MintC", "CCC", "hold")
        self.assertIsNotNone(err)
        long_note, _ = journal.add_entry(state, "111", "MintD", "DDD", "buy",
                                         reason="other", note="x" * 300)
        self.assertEqual(len(long_note["note"]), 140)

    def test_attach_close_pnl_newest_open_buy(self):
        state = {}
        journal.add_entry(state, "111", "MintA", "AAA", "buy", reason="fomo")
        journal.add_entry(state, "111", "MintA", "AAA", "buy", reason="news")
        journal.add_entry(state, "222", "MintA", "AAA", "buy", reason="news")
        hit = journal.attach_close_pnl(state, "111", "MintA", -12.5)
        self.assertEqual(hit["reason"], "news")       # newest open buy
        self.assertEqual(hit["pnl_pct"], -12.5)
        self.assertIsNotNone(hit["closed_ts"])
        hit2 = journal.attach_close_pnl(state, "111", "MintA", 30.0)
        self.assertEqual(hit2["reason"], "fomo")      # next open one
        self.assertIsNone(journal.attach_close_pnl(state, "111", "MintA", 1.0))
        self.assertIsNone(journal.attach_close_pnl(state, "999", "MintA", 1.0))

    def _summary_state(self):
        state = {}
        now = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
        rows = [  # (reason, pnl) closed within window
            ("momentum", 40.0), ("momentum", -10.0),
            ("fomo", -30.0), ("fomo", -20.0), ("fomo", 10.0),
            ("smart_money", 25.0),
            (None, 90.0),  # skipped: excluded from best_reason
        ]
        for i, (reason, pnl) in enumerate(rows):
            entry, _ = journal.add_entry(
                state, "111", f"Mint{i}", f"S{i}", "buy", reason=reason,
                note=f"note{i}", ts=now - timedelta(days=1, hours=i))
            journal.attach_close_pnl(state, "111", f"Mint{i}", pnl, ts=now)
        # open entry + old entry + other user's entry: all excluded
        journal.add_entry(state, "111", "MintOpen", "OPN", "buy",
                          reason="news", ts=now - timedelta(hours=2))
        old, _ = journal.add_entry(state, "111", "MintOld", "OLD", "buy",
                                   reason="momentum",
                                   ts=now - timedelta(days=30))
        journal.attach_close_pnl(state, "111", "MintOld", 500.0, ts=now)
        other, _ = journal.add_entry(state, "222", "MintX", "XXX", "buy",
                                     reason="fomo", ts=now - timedelta(days=1))
        journal.attach_close_pnl(state, "222", "MintX", -99.0, ts=now)
        return state, now

    def test_weekly_summary_math(self):
        state, now = self._summary_state()
        s = journal.weekly_summary(state, "111", now=now)
        self.assertEqual(s["count"], 7)
        self.assertEqual(s["open_count"], 1)
        self.assertEqual(s["win_rate_pct"], round(4 / 7 * 100, 1))
        self.assertEqual(s["avg_pnl_pct"],
                         round((40 - 10 - 30 - 20 + 10 + 25 + 90) / 7, 2))
        self.assertEqual(s["by_reason"]["momentum"],
                         {"count": 2, "wins": 1, "win_rate_pct": 50.0,
                          "avg_pnl_pct": 15.0})
        self.assertEqual(s["by_reason"]["fomo"]["avg_pnl_pct"],
                         round(-40 / 3, 2))
        self.assertEqual(s["by_reason"]["skipped"]["count"], 1)
        self.assertEqual(s["best_reason"], "smart_money")  # avg +25, not skipped
        mistakes = s["biggest_mistakes"]
        self.assertEqual([m["pnl_pct"] for m in mistakes], [-30.0, -20.0, -10.0])
        self.assertEqual(mistakes[0]["reason"], "fomo")
        self.assertEqual(mistakes[0]["symbol"], "S2")

    def test_weekly_summary_empty(self):
        s = journal.weekly_summary({}, "111")
        self.assertEqual(s["count"], 0)
        self.assertEqual(s["win_rate_pct"], 0.0)
        self.assertIsNone(s["best_reason"])
        self.assertEqual(s["biggest_mistakes"], [])


if __name__ == "__main__":
    unittest.main()
