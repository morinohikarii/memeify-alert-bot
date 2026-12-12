"""Single-button reply keyboard + clickable trade cards (12 Dec 2026).

One big «🚩 برو به پنل» button, not an 8-button grid.
"""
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

    def test_structure_single_full_width_button(self):
        for lang in LANGS:
            kb = botmod.reply_keyboard(lang, panel_url=PANEL)
            self.assertTrue(kb["resize_keyboard"])
            self.assertTrue(kb["is_persistent"])
            self.assertEqual([len(r) for r in kb["keyboard"]], [1])
            self.assertEqual(kb["keyboard"][0][0]["text"],
                             t(lang, "rk_panel"))
        self.assertEqual(botmod.REPLY_ACTIONS, ("panel",))
        self.assertEqual(t("fa", "rk_panel"), "🚩 برو به پنل")

    def test_web_app_button_when_panel_configured(self):
        kb = botmod.reply_keyboard("en", panel_url=PANEL)
        self.assertEqual(kb["keyboard"][0][0]["web_app"]["url"], PANEL)

    def test_plain_fallback_without_panel_url(self):
        kb = botmod.reply_keyboard("fa", panel_url="")
        self.assertEqual(kb["keyboard"], [[{"text": t("fa", "rk_panel")}]])
        self.assertEqual(botmod.chart_url(""), "")

    def test_old_grid_labels_no_longer_map(self):
        for label in ("📈 نمودار", "💸 سبد من", "🏆 لیگ", "🔔 هشدارها",
                      "📱 پنل و مینی‌اپ"):
            self.assertIsNone(botmod.reply_action(label), label)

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
