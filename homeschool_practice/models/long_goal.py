# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Long-term goals: what a week, a month or a mastered unit pays into the weekend bank.

Per learner, each goal is a kind with a threshold and an amount (in its reward type, by
default the family's « Temps de jeu — fin de semaine », created on demand):

* ``perfect_week``: every sitting of every practice day (``practice_weekdays``) of the
  ISO week is done;
* ``strong_week``: at least ``threshold`` sittings done in the ISO week;
* ``month_sittings``: at least ``threshold`` sittings done in the calendar month;
* ``mastery``: a unit becomes mastered (every item automatic for the learner), once per unit.

Counted, never streak-styled: an achievement is written when the count is reached, and
nothing is ever said when it is not (no « broken » week). Each achievement pays once."""
from datetime import timedelta

from odoo import api, fields, models

from .goal import period_end, period_start

LONG_GOAL_KINDS = [
    ("perfect_week", "Perfect week (every session of every practice day)"),
    ("strong_week", "Strong week (sessions in the week)"),
    ("month_sittings", "Month milestone (sessions in the month)"),
    ("mastery", "Mastery bonus (a unit newly mastered)"),
]
# the plan's defaults (owner, 2026-12-06): perfect week 15, strong week 12 sessions → 10,
# mastery 5 per unit, month 40 sessions → 30 (weekend minutes)
LONG_GOAL_DEFAULTS = {
    "perfect_week": (0, 15), "strong_week": (12, 10), "mastery": (0, 5), "month_sittings": (40, 30),
}
WEEKEND_NAME = {"en": "Gaming time — weekend", "fr": "Temps de jeu — fin de semaine"}


class RewardType(models.Model):
    _inherit = "homeschool.reward.type"

    weekend_bank = fields.Boolean(
        "Weekend bank", help="The long-term goals (perfect week, strong week, month, mastery bonus) pay into "
                             "this type by default.")

    @api.model
    def _weekend_type(self, company):
        """The family's weekend bank (« Temps de jeu — fin de semaine », min), created on demand."""
        RType = self.sudo().with_context(active_test=False)
        rtype = RType.search([("company_id", "=", company.id), ("weekend_bank", "=", True)], limit=1)
        if rtype:
            return rtype
        rtype = RType.with_context(lang="en_US").create({
            "name": WEEKEND_NAME["en"], "unit": "min", "weekend_bank": True, "company_id": company.id,
            "sequence": 20})
        langs = [code for code, _name in self.env["res.lang"].get_installed() if code.startswith("fr")]
        if langs:
            rtype.update_field_translations("name", {code: WEEKEND_NAME["fr"] for code in langs})
        return rtype


class PracticeLongGoal(models.Model):
    _name = "homeschool.practice.long.goal"
    _description = "Long-term practice goal"
    _inherit = ["homeschool.company.mixin"]
    _order = "student_id, kind, date_from desc, id desc"

    student_id = fields.Many2one("homeschool.student", required=True, ondelete="cascade", index=True, check_company=True)
    kind = fields.Selection(LONG_GOAL_KINDS, required=True)
    threshold = fields.Integer(help="Strong week and month milestone: how many sessions (sittings). Ignored by the "
                                    "perfect week and the mastery bonus.")
    amount = fields.Float(required=True)
    reward_type_id = fields.Many2one("homeschool.reward.type", ondelete="restrict", check_company=True,
                                     help="Empty: the family's weekend bank (« Temps de jeu — fin de semaine »).")
    date_from = fields.Date(required=True, default=lambda self: fields.Date.to_date("2000-01-01"))
    active = fields.Boolean(default=True)

    _amount_positive = models.Constraint("check(amount > 0)", "A long-term goal pays a positive amount.")
    _threshold_positive = models.Constraint("check(threshold >= 0)", "A threshold is not negative.")

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("reward_type_id") and vals.get("student_id"):
                student = self.env["homeschool.student"].browse(vals["student_id"]).sudo()
                vals["reward_type_id"] = self.env["homeschool.reward.type"]._weekend_type(student.company_id).id
        return super().create(vals_list)

    @api.model
    def _in_force(self, student, kind, day):
        return self.sudo().search([("student_id", "=", student.id), ("kind", "=", kind), ("date_from", "<=", day)],
                                  order="date_from desc, id desc", limit=1)


class PracticeLongGoalAchievement(models.Model):
    _name = "homeschool.practice.long.goal.achievement"
    _description = "Long-term goal reached"
    _inherit = ["homeschool.company.mixin"]
    _order = "achieved_at desc, id desc"

    student_id = fields.Many2one("homeschool.student", required=True, ondelete="cascade", index=True, check_company=True)
    goal_id = fields.Many2one("homeschool.practice.long.goal", required=True, ondelete="restrict")
    kind = fields.Selection(LONG_GOAL_KINDS, required=True)
    period_start = fields.Date(help="Week / month goals: the period's first day. Empty for the mastery bonus.")
    unit_id = fields.Many2one("homeschool.practice.unit", ondelete="cascade", help="Mastery bonus: the unit.")
    achieved_at = fields.Datetime(default=fields.Datetime.now, required=True)

    _once = models.Constraint(
        "unique NULLS NOT DISTINCT (student_id, kind, period_start, unit_id)",
        "A long-term goal is reached once per period (once per unit for the mastery bonus).")


class PracticeUnit(models.Model):
    _inherit = "homeschool.practice.unit"

    def _mastered_by(self, student):
        """Like ``deck._mastered_by``: every item of the unit is ``automatic`` for the
        learner. Backend only, never shown to the learner."""
        self.ensure_one()
        items = self.item_ids
        if not items:
            return False
        automatic = self.env["homeschool.practice.mastery"].sudo().search_count([
            ("student_id", "=", student.id), ("item_id", "in", items.ids), ("state", "=", "automatic")])
        return automatic == len(items)


class Student(models.Model):
    _inherit = "homeschool.student"

    practice_long_goal_ids = fields.One2many("homeschool.practice.long.goal", "student_id", string="Long-term goals")

    def _practice_sittings_done(self, start, end):
        return self.env["homeschool.practice.sitting"].sudo().search_count([
            ("student_id", "=", self.id), ("day", ">=", start), ("day", "<=", end), ("done_at", "!=", False)])

    def _practice_week_days(self, day):
        """The practice days (``practice_weekdays``) of the ISO week of ``day``."""
        start = period_start("week", day)
        return [start + timedelta(days=i) for i in range(7) if self._practice_is_practice_day(start + timedelta(days=i))]

    def _practice_perfect_week(self, day):
        """Every sitting of every practice day of the week is done."""
        per_day = max(self.sudo().practice_sittings_per_day, 1)
        days = self._practice_week_days(day)
        if not days:
            return False
        Sitting = self.env["homeschool.practice.sitting"].sudo()
        for d in days:
            if Sitting.search_count([("student_id", "=", self.id), ("day", "=", d), ("done_at", "!=", False)]) < per_day:
                return False
        return True

    def _practice_long_goal_progress(self, day):
        """For the learner's strip (counts only): sessions done this week out of the week's
        sessions, and this month's against the month milestone (0 when there is none)."""
        self.ensure_one()
        per_day = max(self.sudo().practice_sittings_per_day, 1)
        week = self._practice_sittings_done(period_start("week", day), period_end("week", day))
        month = self._practice_sittings_done(period_start("month", day), period_end("month", day))
        Goal = self.env["homeschool.practice.long.goal"]
        strong = Goal._in_force(self, "strong_week", day)
        milestone = Goal._in_force(self, "month_sittings", day)
        return {
            "week": week, "week_total": per_day * len(self._practice_week_days(day)),
            "week_goal": strong.threshold if strong and strong.active else 0,
            "month": month, "month_goal": milestone.threshold if milestone and milestone.active else 0,
        }

    def _practice_reach_long_goal(self, kind, day, period=None, unit=None):
        """Write the achievement and pay it, once. Returns the new achievement (or empty)."""
        Ach = self.env["homeschool.practice.long.goal.achievement"].sudo()
        goal = self.env["homeschool.practice.long.goal"]._in_force(self, kind, day)
        if not goal or not goal.active:
            return Ach
        domain = [("student_id", "=", self.id), ("kind", "=", kind),
                  ("period_start", "=", period or False), ("unit_id", "=", unit.id if unit else False)]
        if Ach.search_count(domain):
            return Ach
        ach = Ach.create({"student_id": self.id, "goal_id": goal.id, "kind": kind, "period_start": period or False,
                          "unit_id": unit.id if unit else False})
        self._practice_earn_long_goal(ach)
        return ach

    def _practice_check_long_goals(self, day, events=None):
        """After a sitting is done: the week and month goals of ``day``; idempotent."""
        self.ensure_one()
        new = self.env["homeschool.practice.long.goal.achievement"].sudo()
        week, month = period_start("week", day), period_start("month", day)
        Goal = self.env["homeschool.practice.long.goal"]
        if self._practice_perfect_week(day):
            new |= self._practice_reach_long_goal("perfect_week", day, week)
        strong = Goal._in_force(self, "strong_week", day)
        if strong and strong.threshold and self._practice_sittings_done(week, period_end("week", day)) >= strong.threshold:
            new |= self._practice_reach_long_goal("strong_week", day, week)
        milestone = Goal._in_force(self, "month_sittings", day)
        if milestone and milestone.threshold and \
                self._practice_sittings_done(month, period_end("month", day)) >= milestone.threshold:
            new |= self._practice_reach_long_goal("month_sittings", day, month)
        self._practice_long_goal_events(new, events)
        return new

    def _practice_check_mastery_bonus(self, units, events=None):
        """After an answer made items automatic: a unit newly mastered pays once."""
        self.ensure_one()
        new = self.env["homeschool.practice.long.goal.achievement"].sudo()
        day = self._practice_today()
        if not self.env["homeschool.practice.long.goal"]._in_force(self, "mastery", day):
            return new
        for unit in units:
            if unit._mastered_by(self):
                new |= self._practice_reach_long_goal("mastery", day, unit=unit)
        self._practice_long_goal_events(new, events)
        return new

    def _practice_long_goal_events(self, achievements, events):
        if events is None or not achievements:
            return
        Ledger = self.env["homeschool.reward.ledger"].sudo()
        for ach in achievements:
            events.setdefault("long_goals", []).append(ach.kind)
            for line in Ledger.search([("source", "=", "%s,%s" % (ach._name, ach.id))]):
                events.setdefault("rewards", []).append(
                    {"name": line.reward_type_id.name, "unit": line.reward_type_id.unit, "amount": line.amount})

    def _practice_earn_long_goal(self, achievement):
        Ledger = self.env["homeschool.reward.ledger"].sudo()
        ref = "%s,%s" % (achievement._name, achievement.id)
        if Ledger.search_count([("source", "=", ref)]):
            return Ledger
        goal = achievement.goal_id
        rtype = goal.reward_type_id or self.env["homeschool.reward.type"]._weekend_type(self.company_id)
        return Ledger.create({
            "student_id": self.id, "reward_type_id": rtype.id, "kind": "earned", "amount": goal.amount,
            "source": ref, "recorded_by": self.env.ref("base.user_root").id})


class PracticeSession(models.Model):
    _inherit = "homeschool.practice.session"

    def _after_answer(self, attempt, events):
        res = super()._after_answer(attempt, events)
        if events.get("became_automatic"):
            self.student_id._practice_check_mastery_bonus(attempt.item_id.unit_id, events)
        return res
