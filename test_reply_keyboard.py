"""Persistent reply keyboard + clickable trade cards (12 Dec 2026)."""
import os
import unittest

import bot as botmod
from i18n import t

LANGS = ("fa", "en", "ru", "zh")
PANEL = "https://panel.example.com/app"


class TestReplyKeyboard(unittest.TestCase):
    def test_labels_map_in_all_languages(self):
        for lang in LANGS:
            for action in botmod.REPLY_ACTIONS:
                label = t(lang, "rk_" + action)
                self.assertEqual(botmod.reply_action(label), action,
                                 (lang, action))
        self.assertIsNone(botmod.reply_action("hello"))
        self.assertIsNone(botmod.reply_action(""))

    def test_structure_persistent_two_per_row(self):
        kb = botmod.reply_keyboard("fa", panel_url=PANEL)
        self.assertTrue(kb["resize_keyboard"])
        self.assertTrue(kb["is_persistent"])
        self.assertEqual([len(r) for r in kb["keyboard"]], [2, 2, 2, 2])
        labels = [b["text"] for row in kb["keyboard"] for b in row]
        self.assertEqual(labels, [t("fa", "rk_" + a)
                                  for a in botmod.REPLY_ACTIONS])

    def test_web_app_buttons_when_panel_configured(self):
        kb = botmod.reply_keyboard("en", panel_url=PANEL)
        self.assertEqual(kb["keyboard"][0][0]["web_app"]["url"], PANEL)
        self.assertEqual(kb["keyboard"][0][1]["web_app"]["url"],
                         "https://panel.example.com/chart")
        for row in kb["keyboard"][1:]:
            for btn in row:
                self.assertNotIn("web_app", btn)

    def test_plain_fallback_without_panel_url(self):
        kb = botmod.reply_keyboard("fa", panel_url="")
        for row in kb["keyboard"]:
            for btn in row:
                self.assertEqual(set(btn), {"text"})
        self.assertEqual(botmod.chart_url(""), "")

    def test_no_reply_keyboard_remove_anywhere(self):
        base = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(base, "bot.py"), encoding="utf-8") as f:
            self.assertNotIn("ReplyKeyboardRemove", f.read())


class TestClickableTradeCards(unittest.TestCase):
    def test_dashboard_js_card_nav(self):
        base = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(base, "panel", "static", "dashboard.js"),
                  encoding="utf-8") as f:
            js = f.read()
        for needle in ("data-token-mint", "cardAttrs", "bindCardNav",
                       "trade clickable", "poscard clickable",
                       "/token?mint="):
            self.assertIn(needle, js)
        for name in ("index.html", "app.html"):
            with open(os.path.join(base, "panel", name),
                      encoding="utf-8") as f:
                self.assertIn(".clickable{", f.read(), name)


if __name__ == "__main__":
    unittest.main()
