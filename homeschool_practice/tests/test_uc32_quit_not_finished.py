# -*- coding: utf-8 -*-
"""UC-32 — Quitting a session is not finishing it; a break adds no practice time.

Acceptance criteria
-------------------
1. **Quit = abandoned** (owner, 2026-12-01): the lesson's ✕ calls ``session/quit``
   (not ``session/finish``). The session becomes ``abandoned`` with ``ended_at`` set and
   earns no « finished session » credit: the deck, subject, surprise, unit, review and
   perfect quests are not bumped, no session XP, no session badges, the unit is not
   marked as practised (staleness / surprise). Idempotent; finishing a quit session
   afterwards changes nothing.
2. **Effort spent still counts**: the answers given before quitting keep their per-answer
   credit (answer / correct XP, the ``answers`` and ``no_hint`` quests, mastery).
3. Finishing normally (end of the queue, ``session/finish``) still bumps every session quest.
4. Quitting with no answer: abandoned, nothing bumped.
5. ``session/quit`` on another learner's session is refused (Forbidden / NotFound); the
   learner's own: abandoned. The payload carries nothing forbidden (UC-11).
6. **Idle breaks** (owner: « minutes leaving the iPad to take a break shouldn't count »):
   in ``_practice_seconds``, a gap longer than ``GAP_CAP_SECONDS`` is a break and counts
   as a typical answer time — the median of that session's gaps within the cap (10 s when
   there is none) — instead of the cap. Gaps within the cap are unchanged; any state.
"""
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from .common import API, PracticeCase, PracticeHttpCase

SESSION_KINDS = ("deck_session", "subject_sessions", "surprise", "unit_session", "review_session", "perfect")


@tagged("post_install", "-at_install")
class TestQuitNotFinished(PracticeCase):

    def setUp(self):
        super().setUp()
        self.deck.subject_id = self.math
        self.t7.action_unlock(self.student)
        Template = self.env["homeschool.practice.quest.template"]
        today = self.Quest._today(self.student)
        self.quests = {}
        for kind in SESSION_KINDS + ("answers",):
            t = Template.create({"name": kind, "kind": kind, "target": 5})
            vals = {"student_id": self.student.id, "template_id": t.id, "day": today, "target": 50 if kind == "answers" else 5}
            if kind == "deck_session":
                vals["deck_id"] = self.deck.id
            if kind == "subject_sessions":
                vals["subject_id"] = self.math.id
            if kind == "unit_session":
                vals["unit_id"] = self.t7.id
            self.quests[kind] = self.Quest.create(vals)

    def progress(self):
        return {k: q.progress for k, q in self.quests.items()}

    def start(self, kind="unit", quest=None):
        return self.Session._start(self.student, self.deck, kind=kind, unit=self.t7 if kind == "unit" else None,
                                   quest=quest)

    def xp_reasons(self):
        return self.Xp.search([("student_id", "=", self.student.id)]).mapped("reason")

    def test_quit_after_three_answers(self):
        s = self.start(quest=self.quests["surprise"])
        self.answer_all(s, stop=3)
        s._quit()
        self.assertEqual(s.state, "abandoned")
        self.assertTrue(s.ended_at)
        self.assertFalse(s.perfect)
        expected = {**dict.fromkeys(SESSION_KINDS, 0), "answers": 3}
        self.assertEqual(self.progress(), expected)
        reasons = self.xp_reasons()
        self.assertEqual(reasons.count("answer"), 3)
        self.assertNotIn("session_done", reasons)
        self.assertNotIn(self.t7.id, self.student._practice_last_practised())
        # idempotent; a later finish changes nothing
        s._quit()
        s._finish()
        self.assertEqual(s.state, "abandoned")
        self.assertEqual(self.progress(), expected)
        self.assertNotIn("session_done", self.xp_reasons())

    def test_quit_review_session(self):
        self.run_session(unit=self.t7)  # something to review
        self.shift_due()
        self.Quest.browse([q.id for q in self.quests.values()]).write({"progress": 0, "done": False})
        s = self.start(kind="review")
        self.answer_all(s, stop=2)
        self.assertEqual(len(s.attempt_ids), 2)
        s._quit()
        self.assertEqual(s.state, "abandoned")
        self.assertEqual(self.quests["review_session"].progress, 0)
        self.assertEqual(self.quests["answers"].progress, 2)

    def test_finish_still_bumps(self):
        s = self.start(quest=self.quests["surprise"])
        self.answer_all(s, stop=3)
        s._finish()
        self.assertEqual(s.state, "done")
        self.assertTrue(s.perfect)
        p = self.progress()
        for kind in ("deck_session", "subject_sessions", "surprise", "unit_session", "perfect"):
            self.assertEqual(p[kind], 1, kind)
        self.assertEqual(p["answers"], 3)
        self.assertIn("session_done", self.xp_reasons())
        self.assertIn(self.t7.id, self.student._practice_last_practised())
        r = self.start(kind="review")
        self.answer_all(r, stop=1)
        r._finish()
        self.assertEqual(self.quests["review_session"].progress, 1)

    def test_quit_without_answers(self):
        s = self.start(quest=self.quests["surprise"])
        s._quit()
        self.assertEqual(s.state, "abandoned")
        self.assertEqual(self.progress(), {**dict.fromkeys(SESSION_KINDS, 0), "answers": 0})
        self.assertFalse(self.xp_reasons())


@tagged("post_install", "-at_install")
class TestIdleBreaks(PracticeCase):

    def setUp(self):
        super().setUp()
        self.t7.action_unlock(self.student)

    def backdate(self, session, offsets):
        """Answer k received ``offsets[k]`` seconds after the session started."""
        start = fields.Datetime.now() - timedelta(seconds=max(offsets) + 5)
        session.started_at = start
        for attempt, offset in zip(session.attempt_ids.sorted("id"), offsets):
            attempt.received_at = start + timedelta(seconds=offset)

    def test_break_counts_a_typical_answer(self):
        s = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        self.answer_all(s, stop=5)
        self.assertEqual(len(s.attempt_ids), 5)
        self.backdate(s, [0, 5, 10, 200, 205])  # the 190 s break counts the median gap, 5 s
        today = self.student._practice_today()
        self.assertEqual(self.student._practice_seconds(today), 0 + 5 + 5 + 5 + 5)
        s._quit()  # an abandoned session's time counts the same
        self.assertEqual(self.student._practice_seconds(today), 20)

    def test_break_without_a_typical_gap(self):
        s = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        self.answer_all(s, stop=1)
        self.backdate(s, [300])  # no gap within the cap: 10 s
        self.assertEqual(self.student._practice_seconds(self.student._practice_today()), 10)


@tagged("post_install", "-at_install")
class TestQuitRoute(PracticeHttpCase):

    def test_quit_own_session_only(self):
        self.authenticate("hs_learner", "hs_learner")
        res = self.call("/session/start", deck_id=self.deck.id)
        sid = res["session_id"]
        item = self.env["homeschool.practice.item"].browse(res["item"]["item_id"])
        self.call("/session/answer", session_id=sid, item_id=item.id, given=item.answer)
        self.authenticate("hs_other", "hs_other")
        r = self.url_open(API + "/session/quit", data='{"jsonrpc": "2.0", "method": "call", "params": {"session_id": %d}}' % sid,
                          headers={"Content-Type": "application/json"})
        self.assertRegex(r.json()["error"]["data"]["name"], "Forbidden|NotFound")
        session = self.env["homeschool.practice.session"].browse(sid)
        self.assertEqual(session.state, "open")
        self.authenticate("hs_learner", "hs_learner")
        out = self.call("/session/quit", session_id=sid)
        self.assertNotIn("state", str(out))
        session.invalidate_recordset()
        self.assertEqual(session.state, "abandoned")

    def test_lesson_quit_button_calls_quit(self):
        js = self.url_open("/homeschool_practice/static/src/js/practice.js").text
        quit_fn = js[js.index("function quit("):js.index("// ---", js.index("function quit("))]
        self.assertIn('"/session/quit"', quit_fn)
        self.assertNotIn("/session/finish", quit_fn)
