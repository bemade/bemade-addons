# -*- coding: utf-8 -*-
"""UC-33 — Short sessions (sittings): the day as a few short sittings of a few quests.

Acceptance criteria
-------------------
1. **Settings** on the learner: ``practice_sittings_per_day`` (default 1),
   ``practice_sitting_minutes`` (default 0 = not time-sized), ``practice_quests_per_sitting``
   (default 3), ``practice_sitting_gap_minutes`` (default 60). No sitting, no quest per
   sitting, a negative time or gap: refused.
2. **One sitting a day = today's behaviour.** With ``practice_sittings_per_day`` = 1 the draw
   is the one-list draw (UC-07, UC-23, UC-28, UC-29…, all still green): no sitting record,
   no quest with a sitting.
3. **The sitting draw** (3 sittings / 4 min / 3 quests / 60 min gap): the day draws 3
   sittings × 3 quests, once (idempotent); sitting 1 is open, 2 and 3 are locked.
4. The daily decks (tables) get a 1-round quest in **every** sitting; with at least 6
   rotation decks no rotation deck comes twice in the day; no practice-time quest.
5. **Sizing:** each sitting asks for ``round(minutes × 60 / median round seconds)`` rounds,
   within 2..8 — the learner's median finished-round time over the last 21 days, idle
   breaks handled like the practice time; 50 s without history. 50 s rounds → 5 rounds in a
   4-minute sitting; 120 s → 2. The rounds are spread over the sitting's quests (each at
   least one, the tables' quest stays at one).
6. **Only the open sitting moves:** a finished round counts for the open sitting's quests,
   never for a later sitting's (even the same deck's).
7. **Done → paid once → the next one opens after the gap:** when every quest of the open
   sitting is done at the end of a finished round, the sitting is done, every « sitting »
   reward rule in force pays once (5 min « Temps de jeu »; checking again never pays twice)
   and the next sitting becomes available ``gap`` minutes after (locked before, open after).
8. **An abandoned round (✕) never advances a sitting** (UC-32): no quest bump, no completion.
9. **Multi-learner:** sittings, settings and rewards are per learner.
"""
import random
from datetime import timedelta

from odoo import fields
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .common import PracticeCase


class NoExtra(random.Random):
    """A seeded RNG whose ``random()`` never rolls a surprise or a challenge."""

    def random(self):
        return 0.99


class SittingCase(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.deck.write({"subject_id": cls.math.id, "quest_daily": True})
        cls.t7.action_unlock(cls.student)
        cls.Deck.action_load_grammar_fr()
        cls.Deck.action_load_math()
        cls.Deck.action_load_english()
        cls.rotation = cls.Deck.search([("id", "!=", cls.deck.id), ("company_id", "=", cls.student.company_id.id)])
        for deck in cls.rotation:
            deck.unit_ids.sorted("sequence")[:1].action_unlock(cls.student)
        cls.Sitting = cls.env["homeschool.practice.sitting"]
        cls.gaming = cls.env["homeschool.reward.type"].create({"name": "Gaming time", "unit": "min"})

    def sitting_mode(self, student=None, sittings=3, minutes=4, quests=3, gap=60):
        (student or self.student).write({
            "practice_sittings_per_day": sittings, "practice_sitting_minutes": minutes,
            "practice_quests_per_sitting": quests, "practice_sitting_gap_minutes": gap})

    def draw(self, student=None):
        return self.Quest._draw(student or self.student, rng=NoExtra(1))

    def sittings(self, student=None):
        today = self.Quest._today(student or self.student)
        return self.Sitting.search([("student_id", "=", (student or self.student).id), ("day", "=", today)],
                                   order="sequence")

    def finish_run(self, deck, quit_after=None, student=None):
        student = student or self.student
        unit = deck.unit_ids._unlocked_for(student).sorted("sequence")[:1]
        session = self.Session._start(student, deck, kind="unit", unit=unit)
        self.answer_all(session, stop=quit_after)
        if quit_after is None:
            session._finish()
        else:
            session._quit()
        return session

    def add_rounds(self, seconds, count=3, student=None):
        """Finished rounds of ``seconds`` active seconds each (10 answers, evenly spaced)."""
        student = student or self.student
        item = self.deck.item_ids[:1]
        for i in range(count):
            start = fields.Datetime.now() - timedelta(days=1, hours=i)
            session = self.Session.sudo().create({"student_id": student.id, "deck_id": self.deck.id, "kind": "review",
                                                  "started_at": start, "state": "done"})
            step = seconds / 10.0
            self.Attempt.sudo().create([{"session_id": session.id, "item_id": item.id, "given": item.answer,
                                         "received_at": start + timedelta(seconds=step * (k + 1))}
                                        for k in range(10)])


@tagged("post_install", "-at_install")
class TestSittingSettings(SittingCase):

    def test_defaults_keep_one_list(self):
        s = self.student
        self.assertEqual((s.practice_sittings_per_day, s.practice_sitting_minutes, s.practice_quests_per_sitting,
                          s.practice_sitting_gap_minutes), (1, 0, 3, 60))
        self.assertFalse(s._practice_sitting_mode())

    def test_bad_settings_refused(self):
        for vals in ({"practice_sittings_per_day": 0}, {"practice_quests_per_sitting": 0},
                     {"practice_sitting_minutes": -1}, {"practice_sitting_gap_minutes": -5}):
            with self.assertRaises(ValidationError), mute_logger("odoo.sql_db"):
                with self.env.cr.savepoint():
                    self.student.write(vals)

    def test_one_sitting_draws_as_before(self):
        quests = self.draw()
        self.assertEqual(len(quests), 3)
        self.assertFalse(quests.sitting_id)
        self.assertFalse(self.sittings())


@tagged("post_install", "-at_install")
class TestSittingDraw(SittingCase):

    def setUp(self):
        super().setUp()
        self.sitting_mode()

    def test_three_by_three_once(self):
        self.assertGreaterEqual(len(self.rotation), 6)
        quests = self.draw()
        self.assertEqual(len(quests), 9)
        sittings = self.sittings()
        self.assertEqual(sittings.mapped("sequence"), [1, 2, 3])
        for sitting in sittings:
            self.assertEqual(len(sitting.quest_ids), 3)
        self.assertEqual(sittings.mapped("state"), ["open", "locked", "locked"])
        self.assertEqual(self.draw(), quests, "drawn once a day")
        self.assertEqual(len(self.sittings()), 3)

    def test_tables_in_every_sitting_no_deck_twice(self):
        quests = self.draw()
        self.assertNotIn("minutes", quests.mapped("kind"))
        for sitting in self.sittings():
            tables = sitting.quest_ids.filtered(lambda q: q.deck_id == self.deck)
            self.assertEqual(len(tables), 1, sitting.quest_ids.mapped("label"))
            self.assertEqual(tables.target, 1, "a small quest: one round")
        rotation = quests.filtered(lambda q: q.kind == "deck_session" and q.deck_id != self.deck)
        self.assertEqual(len(rotation), 6)
        self.assertEqual(len(rotation.deck_id), 6, "no rotation deck twice in the day")

    def test_rotation_moves_on_across_days(self):
        today = self.Quest._today(self.student)
        first = self.Quest._draw(self.student, today - timedelta(days=1), rng=NoExtra(1))
        second = self.draw()
        old = first.filtered(lambda q: q.deck_id != self.deck).deck_id
        new = second.filtered(lambda q: q.deck_id != self.deck).deck_id
        self.assertTrue(new - old, "least recently quested first: yesterday's decks wait")

    def test_sizing_from_median_round(self):
        self.add_rounds(50)
        self.assertAlmostEqual(self.student._practice_median_run_seconds(), 50, delta=0.5)
        self.draw()
        for sitting in self.sittings():
            self.assertEqual(sitting.runs, 5, "240 s / 50 s ≈ 5 rounds")
            self.assertEqual(sum(sitting.quest_ids.mapped("sessions")), 5)
            self.assertTrue(all(q.target >= 1 for q in sitting.quest_ids))

    def test_sizing_slow_rounds_and_clamp(self):
        self.add_rounds(120)
        self.assertEqual(self.Quest._sitting_runs(self.student, self.Quest._today(self.student), NoExtra(1)), 2)
        self.student.practice_sitting_minutes = 30
        self.assertEqual(self.Quest._sitting_runs(self.student, self.Quest._today(self.student), NoExtra(1)), 8)

    def test_sizing_fallback(self):
        self.assertEqual(self.student._practice_median_run_seconds(), 50)
        self.assertEqual(self.Quest._sitting_runs(self.student, self.Quest._today(self.student), NoExtra(1)), 5)

    def test_idle_break_does_not_slow_the_sizing(self):
        """A round with a 10-minute break counts its typical gap, not the break."""
        self.add_rounds(50)
        start = fields.Datetime.now() - timedelta(days=2)
        item = self.deck.item_ids[:1]
        session = self.Session.sudo().create({"student_id": self.student.id, "deck_id": self.deck.id, "kind": "review",
                                              "started_at": start, "state": "done"})
        moments = [start + timedelta(seconds=5 * (k + 1)) for k in range(9)] + [start + timedelta(minutes=11)]
        self.Attempt.sudo().create([{"session_id": session.id, "item_id": item.id, "given": item.answer,
                                     "received_at": m} for m in moments])
        self.assertAlmostEqual(self.student._practice_median_run_seconds(), 50, delta=0.5)


@tagged("post_install", "-at_install")
class TestSittingProgress(SittingCase):

    def setUp(self):
        super().setUp()
        self.sitting_mode()
        self.env["homeschool.reward.rule"].create({
            "student_id": self.student.id, "goal_period": "sitting", "reward_type_id": self.gaming.id, "amount": 5,
            "date_from": "2026-01-01"})
        self.quests = self.draw()
        self.s1, self.s2, self.s3 = self.sittings()
        self.quests.write({"target": 1})  # one round per quest: a short test

    def finish_sitting(self, sitting):
        events = {}
        for quest in sitting.quest_ids.sorted("sequence"):
            session = self.finish_run(quest.deck_id)
            events.update(session._finish() or {})
        return events

    def test_only_the_open_sitting_moves(self):
        self.finish_run(self.deck)  # tables: in every sitting
        tables = self.quests.filtered(lambda q: q.deck_id == self.deck)
        self.assertEqual(tables.filtered(lambda q: q.sitting_id == self.s1).progress, 1)
        self.assertEqual(tables.filtered(lambda q: q.sitting_id != self.s1).mapped("progress"), [0, 0])
        later = self.s2.quest_ids.filtered(lambda q: q.deck_id != self.deck)[:1]
        self.finish_run(later.deck_id)
        self.assertEqual(later.progress, 0, "a later sitting's quest never moves")

    def test_done_pays_once_and_next_opens_after_gap(self):
        Ledger = self.env["homeschool.reward.ledger"]
        self.finish_sitting(self.s1)
        self.assertEqual(self.s1.state, "done")
        self.assertTrue(self.s1.done_at)
        self.assertEqual(self.student._reward_balance(self.gaming), 5)
        lines = Ledger.search([("source", "=", "homeschool.practice.sitting,%s" % self.s1.id)])
        self.assertEqual(len(lines), 1)
        # checking again (another finished round, a reload) never pays twice
        self.assertFalse(self.s1._complete({}))
        self.student._practice_earn_sitting(self.s1)
        self.finish_run(self.deck)
        self.assertEqual(self.student._reward_balance(self.gaming), 5)
        # the next sitting: locked for the gap, then open
        self.assertEqual(self.s2.available_from, self.s1.done_at + timedelta(minutes=60))
        self.s2.invalidate_recordset(["state"])
        self.assertEqual(self.s2.state, "locked")
        self.assertEqual(self.s3.state, "locked")
        self.s2.available_from = fields.Datetime.now() - timedelta(seconds=1)
        self.assertEqual(self.s2.state, "open")
        self.assertEqual(self.s3.state, "locked", "the third waits for the second")

    def test_events_say_sitting_done_and_reward(self):
        quests = self.s1.quest_ids.sorted("sequence")
        for quest in quests[:-1]:
            self.finish_run(quest.deck_id)
        unit = quests[-1].deck_id.unit_ids._unlocked_for(self.student).sorted("sequence")[:1]
        session = self.Session._start(self.student, quests[-1].deck_id, kind="unit", unit=unit)
        self.answer_all(session)
        events = session._finish()
        self.assertEqual(events.get("sittings_done"), [1])
        self.assertIn({"name": "Gaming time", "unit": "min", "amount": 5.0}, events.get("rewards", []))

    def test_zero_gap_opens_at_once(self):
        self.student.practice_sitting_gap_minutes = 0
        self.finish_sitting(self.s1)
        self.s2.invalidate_recordset(["state"])
        self.assertEqual(self.s2.state, "open")

    def test_abandoned_round_never_advances(self):
        quests = self.s1.quest_ids.sorted("sequence")
        for quest in quests[:-1]:
            self.finish_run(quest.deck_id)
        last = quests[-1]
        self.finish_run(last.deck_id, quit_after=3)
        self.assertEqual(last.progress, 0)
        self.assertFalse(self.s1.done_at)
        self.assertEqual(self.student._reward_balance(self.gaming), 0)
        self.assertEqual(self.s2.state, "locked")

    def test_no_day_rule_double_pay_by_default(self):
        """Only the sitting rule pays here: the learner has no day rule (the family's choice)."""
        self.finish_sitting(self.s1)
        self.assertEqual(self.env["homeschool.reward.ledger"].search_count(
            [("student_id", "=", self.student.id), ("kind", "=", "earned")]), 1)

    def test_lapsed_yesterday(self):
        """A past day's unfinished sittings are never open (they lapse, nothing carried over)."""
        yesterday = self.Quest._today(self.student) - timedelta(days=1)
        self.Quest._draw(self.student, yesterday, rng=NoExtra(1))
        old = self.Sitting.search([("student_id", "=", self.student.id), ("day", "=", yesterday)])
        self.assertEqual(set(old.mapped("state")), {"locked"})


@tagged("post_install", "-at_install")
class TestSittingsPerLearner(SittingCase):

    def test_two_learners(self):
        other = self.env["homeschool.student"].create({
            "partner_id": self.env["res.partner"].create({"name": "Second Learner"}).id,
            "practice_weekdays": "1234567"})
        self.t7.action_unlock(other)
        self.sitting_mode()
        mine = self.draw()
        theirs = self.draw(other)
        self.assertEqual(len(mine.sitting_id), 3)
        self.assertFalse(theirs.sitting_id, "the other learner keeps his one-list day")
        self.assertEqual(self.sittings().student_id, self.student)
