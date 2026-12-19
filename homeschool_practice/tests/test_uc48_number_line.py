# -*- coding: utf-8 -*-
"""UC-48 (task 142) — Number line cards (« Place 3/8 sur la droite. »).

Acceptance criteria
-------------------
1. **A new answer mode, ``line``.** The answer holds the drawing and the right tick:
   ``line n=8 at=3 0=0 8=1`` (``n`` equal intervals from 2 to 100, both ends labelled, the
   right tick ``at`` on the line and never labelled). An item whose answer breaks one of
   these rules is refused.
2. **Grading.** The learner sends the tick index. A number line is visual estimation (owner
   UAT, 2026-12-19): a tick within 2 % of the line's length of the right one is correct, so
   ±2 ticks on a line of 100 and exact on a line under 50 intervals. A wrong tick is a miss; it comes back later in the round like any
   miss (no part of it is right), and after the miss the learner moves the marker and checks
   again (« Montre-moi » puts it on the right tick): the correction is recorded on the
   attempt, never scored.
3. **The server rejects a tick off the line** (past ``n``, negative, not a number): nothing
   is recorded and the API answers ``error: invalid`` with the card again.
4. **A line of 100 intervals** accepts ticks 23 to 27 for 0,25; 22 and 28 are misses.
5. **API.** The item payload carries ``line`` (``n``, ``at``, ``labels`` as ``[tick, text]``)
   and the « Comment jouer » ``tip`` (once per learner); a miss returns ``parts_right`` (empty)
   and ``expected``; ``/session/correct`` accepts the right tick. No timing field ever.
6. **Screen.** The drawn board has pointer events with a snap to the nearest tick, arrow
   buttons for a line of more than 20 intervals, « Vérifier », « Montre-moi » and
   ``/session/correct``; ``touch-action: none`` on the drawing; no clock.

Fixtures are synthetic.
"""
import json

from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from odoo.addons.homeschool_practice.controllers.api import FORBIDDEN_KEYS
from odoo.addons.homeschool_practice.generators import core
from odoo.addons.homeschool_practice.models.session import InvalidAnswer

from .common import LINE, LINE_100, PracticeCase, PracticeHttpCase, draw_deck


def serve(session, key):
    """Bring the card ``key`` to the current position (the plan's order does not matter here)."""
    item = session.deck_id.item_ids.filtered(lambda i: i.key == key)
    q = session._queue()
    q.remove(item.id)
    q.insert(session.position, item.id)
    session.queue = json.dumps(q)
    return item


@tagged("post_install", "-at_install")
class TestLineGrading(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ddeck, cls.dunit = draw_deck(cls.env)
        cls.l1 = cls.ddeck.item_ids.filtered(lambda i: i.key == "l1")
        cls.l2 = cls.ddeck.item_ids.filtered(lambda i: i.key == "l2")

    def test_answer_format(self):
        self.assertEqual(core.mode_of({"answer": LINE}), "line")
        self.assertEqual(core.parse_line(LINE), {"n": 8, "at": 3, "labels": {0: "0", 8: "1"}})
        self.assertEqual(core.parse_line(LINE_100)["labels"][50], "0,5")
        self.assertEqual(core.canonical("line", LINE_100), LINE_100, "never grouped like a number")
        self.assertEqual(self.l1.answer_mode, "line")

    def test_right_tick_only(self):
        self.assertTrue(self.l1._is_correct("3"))
        self.assertTrue(self.l1._is_correct(" 3 "))
        for wrong in ("2", "4", "0", "8", "", "3,0", "abc"):
            self.assertFalse(self.l1._is_correct(wrong), wrong)
        self.assertEqual(self.l1._parts_right(LINE, "3"), [0])
        self.assertEqual(self.l1._parts_right(LINE, "4"), [])
        for near in ("23", "24", "25", "26", "27"):
            self.assertTrue(self.l2._is_correct(near), "within 2 %% of the line: %s" % near)
        for far in ("22", "28", "0", "100"):
            self.assertFalse(self.l2._is_correct(far), far)
        self.assertEqual(self.l2._parts_right(self.l2.answer, "27"), [0])

    def test_tolerance_by_length(self):
        self.assertEqual([core.line_tolerance(n) for n in (8, 10, 20, 49, 50, 99, 100)], [0, 0, 0, 0, 1, 1, 2])

    @mute_logger("odoo.sql_db")
    def test_bad_lines_refused(self):
        base = {"unit_id": self.dunit.id, "prompt": "x", "answer_mode": "line"}
        for key, answer in [("b1", "line n=8 at=9 0=0 8=1"), ("b2", "line n=8 at=3 0=0"),
                            ("b3", "line n=8 at=3 8=1"), ("b4", "line n=8 at=3 0=0 3=x 8=1"),
                            ("b5", "line n=1 at=0 0=0 1=1"), ("b6", "line n=101 at=3 0=0 101=1"),
                            ("b7", "line n=8 at=3 0=0 8=1 12=2"), ("b8", "3"), ("b9", "shade bar:8:3")]:
            with self.subTest(answer=answer), self.assertRaises(ValidationError):
                self.PItem.create(dict(base, key=key, answer=answer))
        with self.assertRaises(ValidationError):
            self.env["homeschool.practice.item.variant"].create(
                {"item_id": self.l1.id, "prompt": "y", "answer": "line n=8 at=8 0=0 8=1"})
        self.env["homeschool.practice.item.variant"].create(
            {"item_id": self.l1.id, "prompt": "Place 5/8 sur la droite.", "answer": "line n=8 at=5 0=0 8=1"})


@tagged("post_install", "-at_install")
class TestLineSession(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ddeck, cls.dunit = draw_deck(cls.env)

    def setUp(self):
        super().setUp()
        self.dunit.action_unlock(self.student)
        self.s = self.Session._start(self.student, self.ddeck, kind="unit", unit=self.dunit)

    def test_right_tick_counts(self):
        item = serve(self.s, "l1")
        attempt, events = self.s._answer(item, "3")
        self.assertTrue(attempt.correct)
        self.assertTrue(events["correct"])
        self.assertEqual(attempt.parts_right, "0")

    def test_wrong_tick_is_a_miss_that_comes_back(self):
        item = serve(self.s, "l1")
        attempt, _ev = self.s._answer(item, "5")
        self.assertFalse(attempt.correct)
        self.assertFalse(attempt.parts_right)
        rest = self.s._queue()[self.s.position:]
        self.assertIn(item.id, rest, "a wrong tick comes back like any miss")
        row = self.mastery(item)
        self.assertEqual(row.miss_count, 1)
        # the correction on the spot: moved to the right tick (« Montre-moi »), not scored
        right, parts = self.s._correct(attempt, "4")
        self.assertFalse(right)
        right, parts = self.s._correct(attempt, "3", correction_ms=1500, shown=True)
        self.assertTrue(right)
        self.assertEqual(parts, [0])
        self.assertTrue(attempt.corrected)
        self.assertTrue(attempt.correction_shown)
        self.assertFalse(attempt.correct, "the attempt stays a miss")

    def test_tick_off_the_line_rejected(self):
        item = serve(self.s, "l1")
        before = len(self.s.attempt_ids)
        for bad in ("9", "-1", "abc", "", "3|4", "1000"):
            with self.subTest(given=bad), self.assertRaises(InvalidAnswer):
                self.s._answer(item, bad)
        self.s.invalidate_recordset()
        self.assertEqual(len(self.s.attempt_ids), before, "nothing recorded")
        self.assertEqual(self.s._current_item(), item, "the card is still served")
        attempt, _ev = self.s._answer(item, "8")  # the last tick is on the line
        self.assertFalse(attempt.correct)

    def test_hundred_intervals(self):
        item = serve(self.s, "l2")
        self.assertTrue(core.valid_given("line", LINE_100, "100"))
        self.assertFalse(core.valid_given("line", LINE_100, "101"))
        attempt, _ev = self.s._answer(item, "25")
        self.assertTrue(attempt.correct)


@tagged("post_install", "-at_install")
class TestLineApi(PracticeHttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ddeck, cls.dunit = draw_deck(cls.env)
        cls.dunit.action_unlock(cls.student)

    def test_payload_miss_invalid_and_correct(self):
        self.authenticate("hs_learner", "hs_learner")
        res = self.call("/session/start", deck_id=self.ddeck.id, unit_ids=[self.dunit.id])
        session = self.env["homeschool.practice.session"].browse(res["session_id"])
        item, guard, tips = res["item"], 0, []
        while item and item["answer_mode"] != "line" and guard < 12:
            guard += 1
            out = self.call("/session/answer", session_id=res["session_id"], item_id=item["item_id"],
                            given=_right_given(item))
            item = out.get("next")
        self.assertEqual(item["answer_mode"], "line")
        self.assertFalse(set(item) & FORBIDDEN_KEYS)
        line = item["line"]
        parsed = core.parse_line(item["answer"])
        self.assertEqual((line["n"], line["at"]), (parsed["n"], parsed["at"]))
        self.assertEqual(line["labels"], [[t, lb] for t, lb in sorted(parsed["labels"].items())])
        self.assertIn("tip", item)
        tips.append(item["tip"])
        before = len(session.attempt_ids)
        bad = self.call("/session/answer", session_id=res["session_id"], item_id=item["item_id"],
                        given=str(line["n"] + 1))
        self.assertEqual(bad["error"], "invalid")
        self.assertEqual(bad["item"]["item_id"], item["item_id"], "the same card again")
        session.invalidate_recordset()
        self.assertEqual(len(session.attempt_ids), before, "nothing recorded")
        wrong = str((line["at"] + 1) % (line["n"] + 1))
        out = self.call("/session/answer", session_id=res["session_id"], item_id=item["item_id"], given=wrong)
        self.assertFalse(out["correct"])
        self.assertEqual(out["parts_right"], [])
        self.assertEqual(out["expected"], item["answer"])
        self.assertFalse(set(out) & FORBIDDEN_KEYS)
        fix = self.call("/session/correct", session_id=res["session_id"], item_id=item["item_id"],
                        given=str(line["at"]), correction_ms=2000, shown=True)
        self.assertTrue(fix["correct"])
        self.assertFalse(set(fix) & FORBIDDEN_KEYS)
        self.assertTrue(session.attempt_ids.sorted("id")[-1].corrected)

    def test_script_and_style(self):
        js = self.url_open("/homeschool_practice/static/src/js/practice.js").text
        board = js[js.index("function drawBoard("):js.index("// --- end of the drawn board")]
        for word in ('"pointerdown"', '"pointermove"', "setPointerCapture", "tickAt(", "Math.round(", "L.verify",
                     "L.show_me", "L.tick_left", "L.tick_right", '"/session/correct"', "MANY_TICKS"):
            self.assertIn(word, board, word)
        for word in ("setInterval", "countdown", "seconds"):
            self.assertNotIn(word, board, word)
        self.assertIn('item.answer_mode === "line" || item.answer_mode === "shade"', js)
        css = self.url_open("/homeschool_practice/static/src/css/practice.css").text
        self.assertRegex(css, r"\.hp-draw svg\s*\{[^}]*touch-action:\s*none")
        self.assertIn(".hp-pin.is-right", css)
        self.assertIn(".hp-pin.is-wrong", css)
        self.assertRegex(css, r"\.hp-nudge\s*\{[^}]*min-width:\s*72px")


def _right_given(item):
    """The right answer, as the board would send it (any mode of the synthetic deck)."""
    if item["answer_mode"] == "line":
        return str(item["line"]["at"])
    if item["answer_mode"] == "shade":
        return "|".join(",".join(str(i) for i in range(s["want"])) for s in item["shapes"])
    return item["answer"]
