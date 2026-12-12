"""Edit-in-place navigation + coloured buttons (12 Dec 2026).

Callback menu taps edit the tapped message (editMessageText /
editMessageCaption / editMessageReplyMarkup) instead of sending a
new panel each time; alerts, trade receipts and the PnL photo stay
new messages. Buttons carry Bot API 9.4 styles (primary/success/
danger); if an API server rejects a styled request, the styles are
stripped and the request retried once. All tests are offline and
never touch live state.
"""
import copy
import io
import json
import os
import unittest
import urllib.error

import bot as botmod
from i18n import t

KB = {"inline_keyboard": [[{"text": "x", "callback_data": "portfolio",
                            "style": "primary"}]]}
TEXT_MSG = {"message_id": 42, "chat": {"id": 7, "type": "private"},
            "text": "old menu"}
PHOTO_MSG = {"message_id": 43, "chat": {"id": 7, "type": "private"},
             "photo": [{"file_id": "abc"}], "caption": "card"}


class FakeTelegram(botmod.Telegram):
    """Records API calls; replies from a scripted queue (default ok)."""

    def __init__(self, replies=None):
        super().__init__("test-token")
        self.calls = []
        self.replies = list(replies or [])

    def _raw_call(self, method, payload=None):
        self.calls.append((method, copy.deepcopy(payload)))
        if self.replies:
            return self.replies.pop(0)
        return {"ok": True, "result": {"message_id": 99}}

    def methods(self):
        return [m for m, _p in self.calls]


def err(description):
    return {"ok": False, "description": description}


class TestShowEditsInPlace(unittest.TestCase):
    def test_text_message_edited_not_resent(self):
        tg = FakeTelegram()
        tg.show(7, "new menu", KB, edit_message=TEXT_MSG)
        self.assertEqual(tg.methods(), ["editMessageText"])
        _m, payload = tg.calls[0]
        self.assertEqual(payload["message_id"], 42)
        self.assertEqual(payload["text"], "new menu")
        self.assertEqual(payload["reply_markup"], KB)

    def test_not_modified_is_success_no_duplicate(self):
        tg = FakeTelegram([err(
            "Bad Request: message is not modified: specified new "
            "message content and reply markup are exactly the same")])
        result = tg.show(7, "same", KB, edit_message=TEXT_MSG)
        self.assertFalse(result["ok"])  # reported, but no re-send
        self.assertEqual(tg.methods(), ["editMessageText"])

    def test_uneditable_falls_back_to_send(self):
        for desc in ("Bad Request: message can't be edited",
                     "Bad Request: message to edit not found",
                     "Bad Request: message_id_invalid"):
            tg = FakeTelegram([err(desc), {"ok": True, "result": {}}])
            tg.show(7, "menu", KB, edit_message=TEXT_MSG)
            self.assertEqual(tg.methods(),
                             ["editMessageText", "sendMessage"], desc)

    def test_edit_exception_falls_back_to_send(self):
        tg = FakeTelegram()

        def boom(*_a, **_k):
            raise RuntimeError("network exploded")
        tg.edit_text = boom
        tg.show(7, "menu", KB, edit_message=TEXT_MSG)
        self.assertEqual(tg.methods(), ["sendMessage"])

    def test_photo_message_caption_edited(self):
        tg = FakeTelegram()
        tg.show(7, "short", KB, edit_message=PHOTO_MSG)
        self.assertEqual(tg.methods(), ["editMessageCaption"])
        self.assertEqual(tg.calls[0][1]["caption"], "short")

    def test_photo_message_long_text_sends_new(self):
        tg = FakeTelegram()
        tg.show(7, "x" * 1025, KB, edit_message=PHOTO_MSG)
        self.assertEqual(tg.methods(), ["sendMessage"])

    def test_same_text_only_markup_edited(self):
        tg = FakeTelegram()
        tg.show(7, "old menu", KB, edit_message=TEXT_MSG)
        self.assertEqual(tg.methods(), ["editMessageReplyMarkup"])
        self.assertEqual(tg.calls[0][1]["reply_markup"], KB)

    def test_reply_keyboard_markup_always_sends(self):
        tg = FakeTelegram()
        tg.show(7, "hint", botmod.reply_keyboard("fa"),
                edit_message=TEXT_MSG)
        self.assertEqual(tg.methods(), ["sendMessage"])

    def test_no_edit_message_plain_send(self):
        tg = FakeTelegram()
        tg.show(7, "menu", KB)
        tg.show(7, "menu", KB, edit_message={})
        tg.show(7, "menu", KB, edit_message={"chat": {"id": 7}})
        self.assertEqual(tg.methods(), ["sendMessage"] * 3)

    def test_try_delete_swallows_failures(self):
        tg = FakeTelegram([err("Bad Request: message to delete not found")])
        self.assertFalse(tg.try_delete(7, 42)["ok"])
        self.assertEqual(tg.methods(), ["deleteMessage"])
        self.assertEqual(tg.calls[0][1],
                         {"chat_id": 7, "message_id": 42})

        def boom(*_a, **_k):
            raise RuntimeError("nope")
        tg.delete = boom
        self.assertFalse(tg.try_delete(7, 42)["ok"])  # never raises


class TestStyleFallback(unittest.TestCase):
    def test_style_rejection_retries_stripped_once(self):
        tg = FakeTelegram([
            err("Bad Request: can't parse reply markup"),
            {"ok": True, "result": {"message_id": 5}}])
        payload = {"chat_id": 7, "text": "menu", "reply_markup": KB}
        result = tg.call("sendMessage", payload)
        self.assertTrue(result["ok"])
        self.assertEqual(len(tg.calls), 2)
        self.assertIn("style", json.dumps(tg.calls[0][1]))
        self.assertNotIn("style", json.dumps(tg.calls[1][1]))
        # caller's payload is not mutated by the strip
        self.assertIn("style", json.dumps(payload))

    def test_no_retry_for_unrelated_errors(self):
        for desc in ("Bad Request: message is not modified",
                     "Bad Request: chat not found",
                     "Forbidden: bot was blocked by the user",
                     "Bad Request: message to edit not found"):
            tg = FakeTelegram([err(desc)])
            tg.call("editMessageText",
                    {"chat_id": 7, "message_id": 1, "text": "x",
                     "reply_markup": KB})
            self.assertEqual(len(tg.calls), 1, desc)

    def test_no_retry_without_style_or_on_success(self):
        plain = {"inline_keyboard": [[{"text": "x",
                                       "callback_data": "y"}]]}
        tg = FakeTelegram([err("Bad Request: can't parse reply markup")])
        tg.call("sendMessage", {"chat_id": 7, "text": "x",
                                "reply_markup": plain})
        self.assertEqual(len(tg.calls), 1)
        tg = FakeTelegram([{"ok": True, "result": {}}])
        tg.call("sendMessage", {"chat_id": 7, "text": "x",
                                "reply_markup": KB})
        self.assertEqual(len(tg.calls), 1)

    def test_strip_and_has_style_nested(self):
        markup = {"keyboard": [[{"text": "a", "style": "primary"}]],
                  "inline_keyboard": [[{"text": "b", "style": "danger",
                                        "callback_data": "z"}]]}
        self.assertTrue(botmod._has_style(markup))
        stripped = botmod._strip_styles(markup)
        self.assertFalse(botmod._has_style(stripped))
        self.assertEqual(stripped["keyboard"][0][0], {"text": "a"})
        self.assertTrue(botmod._has_style(markup))  # original intact

    def test_send_photo_style_fallback(self):
        bodies = []

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *_a):
                return False

            def read(self):
                return b'{"ok": true, "result": {"message_id": 3}}'

        def fake_urlopen(req, timeout=None):
            bodies.append(req.data.decode("utf-8", "replace"))
            if len(bodies) == 1:
                raise urllib.error.HTTPError(
                    req.full_url, 400, "Bad Request", {},
                    io.BytesIO(b'{"ok": false, "description": '
                               b'"Bad Request: can\'t parse reply '
                               b'markup"}'))
            return Resp()

        old = botmod.urllib.request.urlopen
        botmod.urllib.request.urlopen = fake_urlopen
        try:
            tg = botmod.Telegram("test-token")
            result = tg.send_photo(7, b"\x89PNG", "cap", KB)
        finally:
            botmod.urllib.request.urlopen = old
        self.assertTrue(result["ok"])
        self.assertEqual(len(bodies), 2)
        self.assertIn("primary", bodies[0])
        self.assertNotIn("primary", bodies[1])


class TestButtonColours(unittest.TestCase):
    def buttons(self, kb, key="inline_keyboard"):
        return [b for row in kb[key] for b in row]

    def by_callback(self, kb):
        return {b.get("callback_data"): b for b in self.buttons(kb)}

    def test_main_keyboard_scheme(self):
        old = botmod.PANEL_URL
        botmod.PANEL_URL = "https://panel.example.com/app"
        try:
            kb = botmod.main_keyboard(True, "fa", rug_on=False,
                                      daily_on=False)
        finally:
            botmod.PANEL_URL = old
        btns = self.buttons(kb)
        self.assertEqual(btns[0]["style"], "primary")  # panel CTA
        by_cb = self.by_callback(kb)
        self.assertEqual(by_cb["portfolio"]["style"], "primary")
        self.assertEqual(by_cb["alerts_toggle"]["style"], "success")
        self.assertEqual(by_cb["rug_toggle"]["style"], "danger")
        self.assertNotIn("style", by_cb["daily_toggle"])  # neutral off
        for cb in ("trades", "filters", "watch", "league", "manual",
                   "report", "pnlcard", "limits", "palerts", "language"):
            self.assertNotIn("style", by_cb[cb], cb)  # not everything

    def test_toggle_states_flip_colour(self):
        by_cb = self.by_callback(botmod.main_keyboard(
            False, "en", rug_on=True, daily_on=True))
        self.assertEqual(by_cb["alerts_toggle"]["style"], "danger")
        self.assertEqual(by_cb["rug_toggle"]["style"], "success")
        self.assertEqual(by_cb["daily_toggle"]["style"], "success")

    def test_destructive_and_confirm_buttons(self):
        rules = self.buttons(botmod.rules_keyboard("MINT", "fa"))
        styles = {b["text"]: b.get("style") for b in rules}
        self.assertTrue(all(styles[k] == "danger" for k in styles
                            if k.startswith("SL")))
        self.assertTrue(all(styles[k] == "success" for k in styles
                            if k.startswith("TP")))
        self.assertTrue(all(styles[k] is None for k in styles
                            if "Trailing" in k or "تریلینگ" in k))
        limits = self.buttons(botmod.limits_keyboard(
            [{"id": 1, "symbol": "ABC"}], "fa"))
        self.assertEqual(limits[0]["style"], "danger")
        palerts = self.buttons(botmod.palerts_keyboard(
            [{"id": 2, "symbol": "ABC"}], "fa"))
        self.assertEqual(palerts[0]["style"], "danger")
        disc = self.buttons(botmod.smartcandidates_keyboard(
            [{"address": "Wallet123456", "score": 80}], "fa"))
        self.assertEqual(disc[0]["style"], "success")   # approve
        self.assertEqual(disc[1]["style"], "danger")    # reject
        self.assertNotIn("style", disc[2])              # back

    def test_reply_and_picker_and_portfolio(self):
        for lang in ("fa", "en", "ru", "zh"):
            btn = botmod.reply_keyboard(lang)["keyboard"][0][0]
            self.assertEqual(btn["style"], "primary")
            self.assertNotIn("web_app", btn)
        picker = self.buttons(botmod.language_keyboard("fa"))
        self.assertEqual(picker[-1]["callback_data"], "start_menu")
        self.assertEqual(picker[-1]["text"], t("fa", "btn_back_menu"))
        self.assertTrue(all("style" not in b for b in picker))
        pf = {"positions": [{"symbol": "ABC", "mint": "MINT"}]}
        by_cb = self.by_callback(botmod.portfolio_keyboard(pf, "fa"))
        self.assertEqual(by_cb["pnlcard"]["style"], "primary")
        self.assertNotIn("style", by_cb["start_menu"])


class TestHandlerWiring(unittest.TestCase):
    """Source-level wiring: callbacks edit, pushes stay new."""

    @classmethod
    def setUpClass(cls):
        base = os.path.dirname(os.path.abspath(__file__))
        with open(os.path.join(base, "bot.py"), encoding="utf-8") as f:
            cls.src = f.read()
        start = cls.src.index("            if cb:\n")
        end = cls.src.index("            if not msg:\n")
        cls.branch = cls.src[start:end]

    def test_callback_navigation_edits_in_place(self):
        self.assertIn("edit_message=cb_msg", self.branch)
        self.assertGreaterEqual(self.branch.count("show("), 20)
        # the only fresh sends left in the callback branch: the
        # reply-keyboard relabel hint after a language change, and
        # the PnL card photo
        self.assertEqual(self.branch.count("tg.send(chat_id"), 1)
        self.assertIn('t(lang, "rk_hint")', self.branch)
        self.assertIn("tg.send_photo(chat_id, png, caption, kb)",
                      self.branch)

    def test_bottom_menu_deletes_press_then_fresh_menu(self):
        self.assertIn("tg.try_delete(chat_id, msg[\"message_id\"])",
                      self.src)
        self.assertIn('"private"', self.src)

    def test_alerts_and_receipts_still_send_new(self):
        # send_alert + scheduled/order notifications use tg.send,
        # never the edit path
        self.assertIn("return tg.send(chat_id, text)", self.src)
        outside = self.src.replace(self.branch, "")
        # only the show() definition itself mentions edit_message
        # outside the callback branch — no push path edits
        self.assertEqual(outside.count("edit_message="), 1)


if __name__ == "__main__":
    unittest.main()
