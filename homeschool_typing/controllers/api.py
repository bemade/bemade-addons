# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""The trainer's API: for the learner himself only (``student.user_id``).

Every payload is built by hand from an allowlist: no speed, latency, accuracy,
press or error count, score or timer ever leaves the server. The day's minutes
travel only in the end-of-session payload (``today_minutes``)."""
from werkzeug.exceptions import Forbidden, NotFound

from odoo import http
from odoo.http import request

API = "/my/homeschool/typing/api"
FORBIDDEN_KEYS = {
    "wpm", "speed", "latency", "latency_ms", "median_latency_ms", "ms", "accuracy", "accuracy_recent", "correct",
    "presses", "errors", "misses", "miss_count", "score", "timer", "time", "seconds", "active_seconds",
    "active_minutes", "duration", "elapsed", "clock", "countdown", "outcomes", "confusions", "sure",
    "today_minutes",
}


def learner_labels(env):
    _ = env._
    return {
        "title": _("Typing"),
        "start": _("Start"),
        "gallery": _("My builds"),
        "stop": _("I'm stopping"),
        "back": _("Back"),
        "exit": _("Back to today"),
        "help": _("Show the letters"),
        "computer": _("Open me on the computer: this game needs a real keyboard."),
        "check_title": _("First, let's look at your keyboard"),
        "check_press": _("Press the key"),
        "check_skip": _("I can't find it"),
        "check_help": _("You may look at the keyboard for this part. A grown-up can help."),
        "check_done": _("Thank you! Your keyboard is ready."),
        "new_keys": _("New keys!"),
        "build_done": _("Build finished!"),
        "next_build": _("Another build"),
        "today": _("Today: %(n)s min at the keyboard"),
        "gallery_empty": _("Your finished builds will be here."),
        "milestone": _("Every letter and accent is yours! A special build is waiting for you."),
        "place_hands": _("Fingers on the home row: your index fingers feel the bumps on F and J."),
        "finger_lp": _("left little finger"), "finger_lr": _("left ring finger"),
        "finger_lm": _("left middle finger"), "finger_li": _("left index finger"),
        "finger_ri": _("right index finger"), "finger_rm": _("right middle finger"),
        "finger_rr": _("right ring finger"), "finger_rp": _("right little finger"),
        "finger_th": _("thumb"),
        "then": _("then"),
        "space": _("space"),
        "shift": _("Shift"),
        "offline": _("Connection lost: your words are kept, retrying…"),
        "caps": _("Caps Lock is on: press it once to turn it off."),
    }


class TypingApi(http.Controller):

    def _student(self):
        student = request.env["homeschool.student"].sudo().search([("user_id", "=", request.env.uid)], limit=1)
        if not student or request.env.user._is_internal():
            raise Forbidden()
        return student

    def _session(self, student, session_id):
        try:
            sid = int(session_id or 0)
        except (TypeError, ValueError):
            sid = 0
        session = request.env["homeschool.typing.session"].sudo().browse(sid)
        if not session.exists() or session.student_id != student:
            raise NotFound()
        return session

    def _state(self, profile):
        return {
            "keys": list(profile.unlocked_keys),
            "faded": profile._faded_keys(),
            "layout": profile.layout,
            "layout_codes": profile._layout_codes(),
            "needs_layout_check": profile._needs_layout_check(),
        }

    @http.route(API + "/labels", type="jsonrpc", auth="user")
    def labels(self):
        """The screen's words, in the learner's language (the home screen)."""
        self._student()
        return {"labels": learner_labels(request.env)}

    @http.route(API + "/start", type="jsonrpc", auth="user")
    def start(self, checked=False):
        """Open a session: the learner's keys, his keyboard, his build and a line. While
        his keyboard is not known, the screen first runs the keyboard check — once per
        visit (``checked``: done on this visit, the result was unclear: go on with the
        « Canadien français » drawing, ask again next time)."""
        student = self._student()
        profile = student._typing_profile()
        payload = {"labels": learner_labels(request.env), **self._state(profile)}
        if profile._needs_layout_check() and not checked:
            return payload
        payload["needs_layout_check"] = False
        session = request.env["homeschool.typing.session"].sudo()._start(student)
        payload.update({"session_id": session.id, "build": session.build_id._payload(),
                        "line": profile._next_line()})
        return payload

    @http.route(API + "/layout", type="jsonrpc", auth="user")
    def layout(self, codes=None):
        """The keyboard check: ``codes`` = ``{char: [KeyboardEvent.code, …]}``."""
        student = self._student()
        profile = student._typing_profile()
        profile._set_layout(codes if isinstance(codes, dict) else {})
        return self._state(profile)

    @http.route(API + "/word", type="jsonrpc", auth="user")
    def word(self, session_id, seq=0, events=None, need_line=False):
        """One word typed (its key events): one block; a new line when asked."""
        student = self._student()
        session = self._session(student, session_id)
        res = session._word(seq, events if isinstance(events, list) else [])
        out = {k: res[k] for k in ("placed", "total", "build_done", "new_keys", "faded", "keys", "milestone")}
        if need_line and not out["build_done"]:
            out["line"] = student._typing_profile()._next_line()
        return out

    @http.route(API + "/finish", type="jsonrpc", auth="user")
    def finish(self, session_id):
        """« J'arrête » or the build finished: the build and the day's minutes."""
        student = self._student()
        session = self._session(student, session_id)
        session._finish()
        return {
            "build": session.build_id._payload() if session.build_id else None,
            "today_minutes": student._typing_minutes_shown(student._practice_today()),
        }

    @http.route(API + "/gallery", type="jsonrpc", auth="user")
    def gallery(self):
        student = self._student()
        return {"builds": [b._payload() for b in student._typing_gallery()]}
