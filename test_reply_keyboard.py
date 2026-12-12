"""Single-button reply keyboard + clickable trade cards (12 Dec 2026).

Mori correction: one big «🚩 منوی اصلی» plain-text button, not an
8-button grid and NOT a web_app button — pressing it must run the
/start handler (inline glass menu), not open the mini-app. The
mini-app stays on the inline «📱 پنل و مینی‌اپ» glass button.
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

    def test_structure_single_full_width_plain_button(self):
        for lang in LANGS:
            kb = botmod.reply_keyboard(lang)
            self.assertTrue(kb["resize_keyboard"])
            self.assertTrue(kb["is_persistent"])
            self.assertEqual([len(r) for r in kb["keyboard"]], [1])
            # plain text only — no web_app (must not open mini-app)
            self.assertEqual(kb["keyboard"][0][0],
                             {"text": t(lang, "rk_menu"),
                              "style": "primary"})
        self.assertEqual(botmod.REPLY_ACTIONS, ("menu",))
        self.assertEqual(t("fa", "rk_menu"), "🚩 منوی اصلی")

    def test_no_web_app_even_when_panel_configured(self):
        old = botmod.PANEL_URL
        botmod.PANEL_URL = PANEL
        try:
            for lang in LANGS:
                kb = botmod.reply_keyboard(lang)
                self.assertNotIn("web_app", kb["keyboard"][0][0])
            # mini-app entry stays on the inline glass button
            inline = botmod.main_keyboard(True, "fa")["inline_keyboard"]
            self.assertEqual(inline[0][0]["text"], t("fa", "btn_panel"))
            self.assertEqual(inline[0][0]["web_app"]["url"], PANEL)
        finally:
            botmod.PANEL_URL = old
        self.assertEqual(botmod.chart_url(""), "")

    def test_press_runs_start_handler(self):
        base = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(base, "bot.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn('if action == "menu" or cmd in ("/start", "/help"):',
                      src)

    def test_old_labels_no_longer_map(self):
        for label in ("📈 نمودار", "💸 سبد من", "🏆 لیگ", "🔔 هشدارها",
                      "📱 پنل و مینی‌اپ", "🚩 برو به پنل",
                      "🚩 Go to panel", "🚩 Перейти в панель",
                      "🚩 前往面板"):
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
