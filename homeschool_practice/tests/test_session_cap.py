# -*- coding: utf-8 -*-
"""Task 140 — A session's length is capped.

With ``size = deck.session_size``, ``cap = 2 * size`` and ``ceiling = 3 * size``:

Acceptance criteria
-------------------
1. **Before the cap** (fewer than ``cap`` cards answered): unchanged. A miss comes back
   two cards later, at most ``MAX_RETRIES`` (2) times per item; already-secure fillers
   space a miss near the end, but only while ``len(queue) < cap``.
2. **After the cap** (``cap`` cards answered or more): no filler ever enters the
   session; a missed item that still has retry budget is the very next card. An item is
   presented at most 3 times per session, then it is dropped and the next queued card is
   served.
3. **Ceiling**: once ``ceiling`` cards have been answered, the session has no next card
   (queued re-presentations are dropped) and it finishes through the normal path
   (``session/answer`` → ``done``): state ``done``, the session quests and XP fire, once.
4. A session with few misses behaves exactly as before (10 planned, 2 misses → 12 cards,
   each miss back two cards later).
5. Nothing of the cap reaches the learner (no count, no cap, no timer in the payload).

Note: past the cap, a session may end on a miss (UC-03 §7 « ends on a correct answer »
holds only before the cap): ending the session wins over one more card.
"""
import json

from odoo.tests import tagged

from .common import PracticeCase, PracticeHttpCase


@tagged("post_install", "-at_install")
class TestSessionCap(PracticeCase):

    def setUp(self):
        super().setUp()
        self.t7.action_unlock(self.student)
        self.t3.action_unlock(self.student)
        # secure history so fillers exist (rows with a correct answer)
        self.run_session(unit=self.t3)
        self.run_session(unit=self.t7)
        self.shift_due()

    def step(self, session, right):
        """Answer the current card; returns (served_n, item_id, queue_before, queue_after)."""
        item = session._current_item()
        before = session._queue()
        given = item.answer if right else ("999" if item.answer_mode == "keypad" else "?")
        session._answer(item, given)
        return session.position, item.id, before, session._queue()

    def run_wrong(self, session, guard=200):
        log = []
        while session._current_item() and len(log) < guard:
            log.append(self.step(session, right=False))
        return log

    def test_helpers(self):
        s = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        self.assertEqual((s._cap(), s._ceiling()), (20, 30))
        self.deck.session_size = 4
        self.assertEqual((s._cap(), s._ceiling()), (8, 12))

    def test_all_wrong_session(self):
        s = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        self.assertEqual(len(s._queue()), 10)
        log = self.run_wrong(s)
        self.assertLessEqual(len(log), 30)
        self.assertFalse(s._current_item())
        served = [item for _n, item, _b, _a in log]
        for n, item, before, after in log:
            if n < s._cap():
                continue
            # past the cap: never a new item; a miss with budget is the very next card
            self.assertLessEqual(set(after), set(before), "no filler after %s cards" % n)
            presented = served[:n].count(item)
            if presented < 3 and n < len(after) and n < 30:
                self.assertEqual(after[n], item, "re-presented right away after card %s" % n)
        for item in set(served):
            self.assertLessEqual(served.count(item), 3)
        s._finish()
        self.assertEqual(s.state, "done")
        self.assertEqual(s.item_count, len(log))

    def test_ceiling_drops_queued(self):
        """At the ceiling the queue is cut: no current item, whatever was still planned."""
        s = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        ids = self.t7.item_ids.sorted("id").ids
        queue = [ids[i % 6] for i in range(35)]
        s.write({"queue": json.dumps(queue), "position": 29, "retries": "{}"})
        self.step(s, right=True)
        self.assertEqual(len(s._queue()), 30)
        self.assertFalse(s._current_item())
        s._finish()
        self.assertEqual(s.state, "done")

    def test_budget_after_cap(self):
        """3 presentations of the same item past the cap → dropped, the next queued card comes."""
        s = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        items = self.t7.item_ids.sorted("id")
        a, b, c = items[:3]
        queue = [items[i % 6].id for i in range(19)] + [a.id, b.id, c.id]
        s.write({"queue": json.dumps(queue), "position": 19, "retries": "{}"})
        for _k in range(3):
            n, item, _before, after = self.step(s, right=False)
            self.assertEqual(item, a.id)
        self.assertEqual(s._current_item(), b)
        self.assertEqual(s._queue()[s.position:], [b.id, c.id])

    def test_few_misses_unchanged(self):
        s = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        planned = s._queue()
        log = []
        while s._current_item():
            missed = len(log) in (1, 4) and len([1 for e in log if not e[4]]) < 2
            n, item, before, after = self.step(s, right=not missed)
            log.append((n, item, before, after, not missed))
            if missed:
                self.assertEqual(after[n + 2], item, "back two cards later")
                self.assertEqual(len(after), len(before) + 1)
        self.assertEqual(len(log), 12)
        self.assertEqual(planned[:2], [e[1] for e in log[:2]])

    def test_filler_only_below_cap(self):
        s = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        ids = self.t7.item_ids.sorted("id").ids
        # 19 cards queued, the 19th is the last: a miss may still bring fillers
        queue = [ids[i % 6] for i in range(19)]
        s.write({"queue": json.dumps(queue), "position": 18, "retries": "{}"})
        _n, item, before, after = self.step(s, right=False)
        self.assertEqual(len(after), len(before) + 3, "two fillers below the cap, then the miss")
        self.assertEqual(after[-1], item)
        # 20 cards queued (len(queue) >= cap), miss on the 19th: no filler
        s2 = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        queue = [ids[i % 6] for i in range(20)]
        s2.write({"queue": json.dumps(queue), "position": 18, "retries": "{}"})
        _n, item, before, after = self.step(s2, right=False)
        self.assertEqual(after, before + [item])
        # out of budget on the last card past the cap: no filler, the session ends
        s3 = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        queue = [ids[i % 6] for i in range(21)]
        s3.write({"queue": json.dumps(queue), "position": 20,
                  "retries": json.dumps({str(queue[20]): 2})})
        _n, item, before, after = self.step(s3, right=False)
        self.assertEqual(after, before)
        self.assertFalse(s3._current_item())


@tagged("post_install", "-at_install")
class TestSessionCapApi(PracticeHttpCase):

    def test_all_wrong_ends_at_ceiling(self):
        """Through the real endpoint: the ceiling ends the session the normal way."""
        self.authenticate("hs_learner", "hs_learner")
        home = self.call("/home")
        quest = [q for q in home["quests"] if q["kind"] == "deck_session"][0]
        res = self.call("/session/start", quest_id=quest["id"], input_type="touch", device="iPad")
        sid, item, n, out = res["session_id"], res["item"], 0, {}
        while item and n < 100:
            out = self.call("/session/answer", session_id=sid, item_id=item["item_id"], given="999",
                            first_touch_ms=900, submit_ms=1400, client_uuid="w%s" % n)
            for key in ("cap", "ceiling", "remaining", "timer"):
                self.assertNotIn(key, out)
            item = out.get("next")
            n += 1
        session = self.env["homeschool.practice.session"].browse(sid)
        self.assertLessEqual(n, 3 * self.deck.session_size)
        self.assertTrue(out.get("done"))
        self.assertIn("summary", out)
        self.assertEqual(session.state, "done")
        self.assertTrue(self.env["homeschool.practice.quest"].browse(quest["id"]).progress >= 1)
        self.assertEqual(self.env["homeschool.practice.xp"].search_count([
            ("source", "=", "homeschool.practice.session,%s" % sid)]), 1)
