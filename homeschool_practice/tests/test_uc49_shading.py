# -*- coding: utf-8 -*-
"""UC-49 (task 142) — Shading cards (« Colorie 3/8 de la bande. »).

Acceptance criteria
-------------------
1. **A new answer mode, ``shade``.** The answer holds the shapes and how many parts of each
   to shade: ``shade bar:8:3``, ``shade circle:5:2``, ``shade grid:2x4:3``, or two shapes
   (``shade bar:4:2 bar:2:1``). 1 or 2 shapes, 2 to 24 parts each, 1 to all of them to
   shade; anything else is refused.
2. **Right = the count.** The learner sends the parts he shaded, shape by shape (``0,1,5|2``).
   Any ``a`` parts out of ``b`` are right, whichever they are (scattered too); ``a − 1`` and
   ``a + 1`` are misses.
3. **Two shapes: both or it is a miss.** One shape right is a PARTLY right card: a miss
   (mastery as for any miss), corrected on the spot, and it does not come back in the round
   (as an ordering card in task 137). A one-shape miss comes back like any miss.
4. **The server rejects** a part the shape does not have, a part twice or the wrong number
   of shapes: nothing is recorded.
5. **API.** The payload carries ``shapes`` (``kind``, ``parts``, ``rows``, ``cols``, ``want``);
   a miss returns ``parts_right`` (the shapes right); ``/session/correct`` accepts any right
   count.

Fixtures are synthetic.
"""
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from odoo.addons.homeschool_practice.controllers.api import FORBIDDEN_KEYS
from odoo.addons.homeschool_practice.generators import core
from odoo.addons.homeschool_practice.models.session import InvalidAnswer

from .common import SHADE, SHADE_TWO, PracticeCase, PracticeHttpCase, draw_deck
from .test_uc48_number_line import _right_given, serve


@tagged("post_install", "-at_install")
class TestShadeGrading(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ddeck, cls.dunit = draw_deck(cls.env)
        cls.s1 = cls.ddeck.item_ids.filtered(lambda i: i.key == "s1")
        cls.s2 = cls.ddeck.item_ids.filtered(lambda i: i.key == "s2")

    def test_answer_format(self):
        self.assertEqual(core.mode_of({"answer": SHADE}), "shade")
        self.assertEqual(core.parse_shade("shade grid:2x4:3"),
                         [{"kind": "grid", "parts": 8, "rows": 2, "cols": 4, "want": 3}])
        self.assertEqual(len(core.parse_shade(SHADE_TWO)), 2)

    def test_any_parts_count(self):
        for given in ("0,1,2", "5,6,7", "0,3,7", "7,0,4"):
            self.assertTrue(self.s1._is_correct(given), given)
        for given in ("0,1", "0,1,2,3", "", "0"):
            self.assertFalse(self.s1._is_correct(given), given)
        self.assertEqual(self.s1._parts_right(SHADE, "1,4,6"), [0])

    def test_two_shapes_both_needed(self):
        self.assertTrue(self.s2._is_correct("0,1|0"))
        self.assertTrue(self.s2._is_correct("1,3|1"))
        self.assertFalse(self.s2._is_correct("0,1|0,1"))
        self.assertEqual(self.s2._parts_right(SHADE_TWO, "0,1|0,1"), [0], "the top shape only")
        self.assertEqual(self.s2._parts_right(SHADE_TWO, "0|0"), [1], "the bottom shape only")
        self.assertEqual(self.s2._parts_right(SHADE_TWO, "0|0,1"), [])

    def test_invalid_given(self):
        for given in ("8", "0,0,1", "0,1,2|0", "a,b,c", "0;1;2"):
            self.assertFalse(core.valid_given("shade", SHADE, given), given)
            self.assertFalse(self.s1._is_correct(given), given)
        self.assertFalse(core.valid_given("shade", SHADE_TWO, "0,1"), "one group for two shapes")
        self.assertFalse(core.valid_given("shade", SHADE_TWO, "0,1|2"), "the bottom strip has 2 parts")
        self.assertTrue(core.valid_given("shade", SHADE_TWO, "|"), "nothing shaded is an answer (a wrong one)")

    @mute_logger("odoo.sql_db")
    def test_bad_shapes_refused(self):
        base = {"unit_id": self.dunit.id, "prompt": "x", "answer_mode": "shade"}
        for key, answer in [("b1", "shade bar:8:9"), ("b2", "shade bar:8:0"), ("b3", "shade bar:1:1"),
                            ("b4", "shade bar:25:3"), ("b5", "shade star:5:2"), ("b6", "shade bar:2:1 bar:4:2 bar:8:4"),
                            ("b7", "shade grid:5x5:3"), ("b8", "shade"), ("b9", "shade bar:8")]:
            with self.subTest(answer=answer), self.assertRaises(ValidationError):
                self.PItem.create(dict(base, key=key, answer=answer))
        for key, answer in [("g1", "shade grid:3x3:4"), ("g2", "shade circle:10:7")]:
            self.PItem.create(dict(base, key=key, answer=answer))


@tagged("post_install", "-at_install")
class TestShadeSession(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ddeck, cls.dunit = draw_deck(cls.env)

    def setUp(self):
        super().setUp()
        self.dunit.action_unlock(self.student)
        self.s = self.Session._start(self.student, self.ddeck, kind="unit", unit=self.dunit)

    def test_scattered_parts_right(self):
        item = serve(self.s, "s1")
        attempt, _ev = self.s._answer(item, "0,4,7")
        self.assertTrue(attempt.correct)

    def test_one_shape_miss_comes_back(self):
        item = serve(self.s, "s1")
        attempt, _ev = self.s._answer(item, "0,1,2,3")
        self.assertFalse(attempt.correct)
        self.assertFalse(attempt.parts_right)
        self.assertIn(item.id, self.s._queue()[self.s.position:])

    def test_two_shapes_partial_not_represented(self):
        item = serve(self.s, "s2")
        attempt, _ev = self.s._answer(item, "0,1|0,1")
        self.assertFalse(attempt.correct)
        self.assertEqual(attempt.parts_right, "0")
        self.assertNotIn(item.id, self.s._queue()[self.s.position:], "a partly right card does not come back")
        self.assertEqual(self.mastery(item).miss_count, 1, "it counts as a miss")
        right, parts = self.s._correct(attempt, "2,3|1", correction_ms=900)
        self.assertTrue(right)
        self.assertEqual(parts, [0, 1])
        self.assertTrue(attempt.corrected)
        while self.s._current_item():
            current = self.s._current_item()
            self.assertNotEqual(current, item, "never again in this round")
            version = self.s._shown_version()
            self.s._answer(current, _right_given(_payload_like(current, version)))

    def test_rejected(self):
        item = serve(self.s, "s1")
        before = len(self.s.attempt_ids)
        for bad in ("8", "0,0,1", "0|1", "x"):
            with self.subTest(given=bad), self.assertRaises(InvalidAnswer):
                self.s._answer(item, bad)
        self.s.invalidate_recordset()
        self.assertEqual(len(self.s.attempt_ids), before)


def _payload_like(item, version):
    out = {"answer_mode": item.answer_mode, "answer": version["answer"]}
    if item.answer_mode == "line":
        out["line"] = core.parse_line(version["answer"])
    elif item.answer_mode == "shade":
        out["shapes"] = core.parse_shade(version["answer"])
    return out


@tagged("post_install", "-at_install")
class TestShadeApi(PracticeHttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ddeck, cls.dunit = draw_deck(cls.env)
        cls.dunit.action_unlock(cls.student)

    def test_payload_and_partial(self):
        self.authenticate("hs_learner", "hs_learner")
        res = self.call("/session/start", deck_id=self.ddeck.id, unit_ids=[self.dunit.id])
        item, guard = res["item"], 0
        while item and not (item["answer_mode"] == "shade" and len(item["shapes"]) == 2) and guard < 12:
            guard += 1
            item = self.call("/session/answer", session_id=res["session_id"], item_id=item["item_id"],
                             given=_right_given(item)).get("next")
        self.assertFalse(set(item) & FORBIDDEN_KEYS)
        self.assertEqual(item["shapes"], [{"kind": "bar", "parts": 4, "rows": 1, "cols": 4, "want": 2},
                                          {"kind": "bar", "parts": 2, "rows": 1, "cols": 2, "want": 1}])
        self.assertIn("tip", item)
        out = self.call("/session/answer", session_id=res["session_id"], item_id=item["item_id"], given="0,1|0,1")
        self.assertFalse(out["correct"])
        self.assertEqual(out["parts_right"], [0])
        bad = self.call("/session/correct", session_id=res["session_id"], item_id=item["item_id"], given="0,1|0,1")
        self.assertFalse(bad["correct"])
        self.assertEqual(bad["parts_right"], [0])
        fix = self.call("/session/correct", session_id=res["session_id"], item_id=item["item_id"], given="1,3|0",
                        correction_ms=1000, shown=False)
        self.assertTrue(fix["correct"])
        self.assertEqual(fix["parts_right"], [0, 1])
