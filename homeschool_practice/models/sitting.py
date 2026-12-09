# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Sittings: the day's practice split into short sittings (UI « Séance n »), each a few
quests, spaced by a minimum gap.

A learner with ``practice_sittings_per_day`` > 1 gets, every practice day, that many
sittings of ``practice_quests_per_sitting`` quests each (``_draw_sittings``). Only the
**open** sitting's quests move (``PracticeSession._todays_quests``); when every quest of
it is done at the end of a finished run, it is ``done``, pays the learner's « sitting »
reward rules once, and the next sitting opens ``practice_sitting_gap_minutes`` later
(computed on read: no cron). Sittings not done by the end of the day lapse: no carry-over,
nothing shown. The learner is never shown when the next one opens (« Plus tard »): no
clock, no countdown (owner rule)."""
import math
from datetime import timedelta

from odoo import api, fields, models

SITTING_STATES = [("locked", "Locked"), ("open", "Open"), ("done", "Done")]


class PracticeSitting(models.Model):
    _name = "homeschool.practice.sitting"
    _description = "Practice sitting (a short session of a few quests)"
    _inherit = ["homeschool.company.mixin"]
    _order = "day desc, sequence, id"

    student_id = fields.Many2one("homeschool.student", required=True, ondelete="cascade", index=True, check_company=True)
    day = fields.Date(required=True, index=True)
    sequence = fields.Integer(required=True, default=1, help="1 to the learner's sittings per day.")
    state = fields.Selection(SITTING_STATES, compute="_compute_state",
                             help="Computed on read: a sitting opens once the previous one is done and its gap "
                                  "has passed, on its own day.")
    available_from = fields.Datetime(help="Set when the previous sitting is done: its end + the learner's gap.")
    done_at = fields.Datetime()
    runs = fields.Integer("Rounds asked", help="How many rounds (finished runs) the sitting's quests ask for.")
    quest_ids = fields.One2many("homeschool.practice.quest", "sitting_id", string="Quests")

    _one_per_sequence = models.Constraint(
        "unique(student_id, day, sequence)", "A learner has one sitting of each number a day.")

    @api.depends("done_at", "available_from", "day", "sequence")
    def _compute_state(self):
        now = fields.Datetime.now()
        for s in self:
            if s.done_at:
                s.state = "done"
                continue
            prev = s._previous()
            ready = s.sequence <= 1 or (prev.done_at and (not s.available_from or s.available_from <= now))
            today = s.student_id._practice_today() if s.student_id else s.day
            s.state = "open" if ready and s.day == today else "locked"

    def _seconds_until_open(self):
        """Seconds until this sitting opens when it waits only on its gap: ``available_from``
        - now, floored at 0. ``None`` when it is done, the first one, its previous one is not
        done, it has no ``available_from`` or it is not today's. For the screen's next fetch
        only: never shown to the learner (no clock, no countdown)."""
        self.ensure_one()
        if self.done_at or self.sequence <= 1 or not self.available_from:
            return None
        if self.day != self.student_id._practice_today() or not self._previous().done_at:
            return None
        return max(0, math.ceil((self.available_from - fields.Datetime.now()).total_seconds()))

    def _next_open_in(self):
        """The smallest ``_seconds_until_open`` over the locked sittings of the set (an open
        one never counts), ``None`` when none waits on a time."""
        self.invalidate_recordset(["state"])  # time-dependent: read it fresh
        waits = [s._seconds_until_open() for s in self if s.state == "locked"]
        waits = [w for w in waits if w is not None]
        return min(waits) if waits else None

    def _previous(self):
        self.ensure_one()
        if self.sequence <= 1:
            return self.browse()
        return self.sudo().search([("student_id", "=", self.student_id.id), ("day", "=", self.day),
                                   ("sequence", "=", self.sequence - 1)], limit=1)

    def _next(self):
        self.ensure_one()
        return self.sudo().search([("student_id", "=", self.student_id.id), ("day", "=", self.day),
                                   ("sequence", "=", self.sequence + 1)], limit=1)

    def _complete(self, events=None):
        """Mark the sitting done when every one of its quests is (idempotent): the next one
        opens after the learner's gap, the sitting rules pay once, the long-term goals are
        checked. Returns True when it has just been completed."""
        self.ensure_one()
        if self.done_at or not self.quest_ids or not all(self.quest_ids.mapped("done")):
            return False
        now = fields.Datetime.now()
        self.done_at = now
        nxt = self._next()
        if nxt and not nxt.done_at:
            gap = max(self.student_id.sudo().practice_sitting_gap_minutes, 0)
            nxt.available_from = now + timedelta(minutes=gap)
        if events is not None:
            events.setdefault("sittings_done", []).append(self.sequence)
        lines = self.student_id._practice_earn_sitting(self)
        if events is not None:
            for line in lines:
                events.setdefault("rewards", []).append(
                    {"name": line.reward_type_id.name, "unit": line.reward_type_id.unit, "amount": line.amount})
        self.student_id._practice_check_long_goals(self.day, events)
        return True


class PracticeQuest(models.Model):
    _inherit = "homeschool.practice.quest"

    sitting_id = fields.Many2one("homeschool.practice.sitting", ondelete="cascade", index=True,
                                 help="Sitting mode: the sitting the quest belongs to (empty otherwise).")


class PracticeSession(models.Model):
    _inherit = "homeschool.practice.session"

    def _todays_quests(self):
        """Sitting mode: only the open sitting's quests move (never a future one's)."""
        quests = super()._todays_quests()
        quests.sitting_id.invalidate_recordset(["state"])  # time-dependent: read it fresh
        return quests.filtered(lambda q: not q.sitting_id or q.sitting_id.state == "open")

    def _after_finish(self, events):
        """A finished run (never an abandoned one) completes the open sitting when all its
        quests are done."""
        res = super()._after_finish(events)
        if not self.item_count:
            return res
        Sitting = self.env["homeschool.practice.sitting"].sudo()
        day = self.env["homeschool.practice.quest"]._today(self.student_id)
        pending = Sitting.search([("student_id", "=", self.student_id.id), ("day", "=", day), ("done_at", "=", False)])
        pending.invalidate_recordset(["state"])
        for sitting in pending:
            if sitting.state == "open":
                sitting._complete(events)
        return res
