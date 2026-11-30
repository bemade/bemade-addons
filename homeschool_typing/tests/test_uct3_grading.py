# -*- coding: utf-8 -*-
"""UC-T3 — Grading: a wrong key types nothing and is logged.

Acceptance criteria
-------------------
1. The screen grades the typed character (``InputEvent.data``, or the composed text at
   the end of a dead-key composition), never the physical key: a wrong key inserts
   nothing (the expected character stays the next one), with no red, no sound and no
   counter (the script has no audio, no red colour, no error count on screen).
2. Each key event the screen sends (expected, typed, physical code, latency) is one
   press of the **expected** key: right when typed == expected. A miss also records what
   was typed instead (confusions, for the parent).
3. A composed accent (dead key + letter → « è ») is one press, right. A dead key alone
   is no press (the screen waits for the composition to end).
4. Junk is ignored: an expected character outside the curriculum, an empty one, or a
   typed value longer than 2 characters. Latency is clamped to 0…10 min and a latency
   above 10 s stays out of the median (a pause, not speed).
"""
import re

from odoo.tools.misc import file_open

from .common import TypingCase


class TestGrading(TypingCase):

    def test_wrong_key_logged_on_expected(self):
        prof = self.profile()
        prof._record([{"e": "f", "t": "d", "c": "KeyD", "ms": 300},
                      {"e": "f", "t": "d", "c": "KeyD", "ms": 300},
                      {"e": "f", "t": "f", "c": "KeyF", "ms": 300}])
        f = prof._stat("f")
        self.assertEqual((f.presses, f.correct), (3, 1))
        self.assertEqual(f.outcomes, "001")
        self.assertEqual(f._confusions(), {"d": 2})
        self.assertFalse(prof._stat("d", create=False))

    def test_composed_accent_is_one_press(self):
        prof = self.unlock_all_until("à")
        prof._record([{"e": "è", "t": "è", "c": "KeyE", "ms": 900}])
        stat = prof._stat("è")
        self.assertEqual((stat.presses, stat.correct), (1, 1))

    def test_junk_ignored(self):
        prof = self.profile()
        prof._record([{"e": "#", "t": "#", "ms": 1}, {"e": "", "t": "f"}, {"e": "f", "t": "ffff", "ms": 3},
                      {"e": "f", "t": "f", "ms": -50}, {"e": "f", "t": "f", "ms": 20000}, "nope", None])
        f = prof._stat("f")
        self.assertEqual(f.presses, 2)
        self.assertEqual(f.median_latency_ms, 0, "-50 → 0; 20 s is a pause, not in the median")
        self.assertFalse(self.Stat.search([("student_id", "=", self.student.id), ("char", "=", "#")]))

    def test_screen_has_no_red_sound_or_counter(self):
        with file_open("homeschool_typing/static/src/js/typing.js") as f:
            js = f.read()
        with file_open("homeschool_typing/static/src/css/typing.css") as f:
            css = f.read().lower()
        for bad in ("new Audio", "AudioContext", "speechSynthesis", "vibrate("):
            self.assertNotIn(bad, js)
        for bad in (r"\bred\b", r"#f00\b", r"#ff0000", r"crimson"):
            self.assertFalse(re.search(bad, css), bad)
        self.assertIn("beforeinput", js)
        self.assertIn("compositionend", js)
        self.assertIn("isComposing", js)
