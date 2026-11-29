# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Per learner and key: presses, right, a rolling window of outcomes and the
latencies of the last right presses. Educators only (never the learner)."""
import json

from odoo import api, fields, models

from . import keys as K


class TypingKeyStat(models.Model):
    _name = "homeschool.typing.key.stat"
    _description = "Typing statistics of a key"
    _inherit = ["homeschool.company.mixin"]
    _order = "student_id, sequence, id"

    profile_id = fields.Many2one("homeschool.typing.profile", required=True, ondelete="cascade", index=True)
    student_id = fields.Many2one("homeschool.student", required=True, ondelete="cascade", index=True, check_company=True)
    char = fields.Char("Character", required=True, size=2)
    char_display = fields.Char("Key", compute="_compute_char_display")
    sequence = fields.Integer(compute="_compute_sequence", store=True, help="The key's place in the unlock order.")
    presses = fields.Integer(readonly=True)
    correct = fields.Integer("Right", readonly=True)
    outcomes = fields.Char(readonly=True, help="The last presses, oldest first: 1 right, 0 miss.")
    latencies = fields.Text(default="[]", readonly=True, help="Latency (ms) of the last right presses (JSON).")
    confusions = fields.Text(default="{}", readonly=True, help="What was typed instead, on a miss (JSON).")
    accuracy = fields.Float("Accuracy (%)", compute="_compute_figures", store=True, digits=(5, 1))
    accuracy_recent = fields.Float("Last 25 (%)", compute="_compute_figures", store=True, digits=(5, 1))
    median_latency_ms = fields.Integer("Median latency (ms)", compute="_compute_figures", store=True)
    sure = fields.Boolean(compute="_compute_figures", store=True,
                          help="At least 95 % right over the last 25 presses (25 presses at least): unlock gate.")
    faded = fields.Boolean("Label faded", compute="_compute_figures", store=True,
                           help="At least 95 % right over the last 40 presses: its label fades on the drawing.")

    _key_unique = models.Constraint("unique(profile_id, char)", "One line per key.")

    @api.depends("char")
    def _compute_char_display(self):
        for s in self:
            s.char_display = "␣" if s.char == " " else s.char

    @api.depends("char")
    def _compute_sequence(self):
        order = {k: i for i, k in enumerate(K.KEY_ORDER)}
        for s in self:
            s.sequence = order.get(s.char, 999)

    @api.depends("presses", "correct", "outcomes", "latencies")
    def _compute_figures(self):
        for s in self:
            outcomes = s.outcomes or ""
            s.accuracy = round(100.0 * s.correct / s.presses, 1) if s.presses else 0.0
            recent = outcomes[-K.UNLOCK_WINDOW:]
            s.accuracy_recent = round(100.0 * recent.count("1") / len(recent), 1) if recent else 0.0
            s.median_latency_ms = K.median(s._latencies())
            s.sure = K.sure(outcomes, K.UNLOCK_WINDOW, K.UNLOCK_ACCURACY)
            s.faded = K.sure(outcomes, K.FADE_WINDOW, K.FADE_ACCURACY)

    def _latencies(self):
        try:
            data = json.loads(self.latencies or "[]")
        except ValueError:
            return []
        return [int(v) for v in data if isinstance(v, (int, float))]

    def _confusions(self):
        self.ensure_one()
        try:
            data = json.loads(self.confusions or "{}")
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def _add(self, rows):
        """Add presses ``[(right, typed, ms), …]`` (oldest first)."""
        self.ensure_one()
        outcomes = self.outcomes or ""
        lat = self._latencies()
        conf = self._confusions()
        right = 0
        for ok, typed, ms in rows:
            outcomes += "1" if ok else "0"
            if ok:
                right += 1
                if ms <= K.LATENCY_OUTLIER_MS:
                    lat.append(ms)
            else:
                conf[typed] = conf.get(typed, 0) + 1
        self.write({
            "presses": self.presses + len(rows),
            "correct": self.correct + right,
            "outcomes": outcomes[-K.KEEP_OUTCOMES:],
            "latencies": json.dumps(lat[-K.KEEP_LATENCIES:]),
            "confusions": json.dumps(conf, ensure_ascii=False),
        })
