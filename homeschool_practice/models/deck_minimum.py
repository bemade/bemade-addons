# -*- coding: utf-8 -*-
# Copyright 2027 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Minimum lessons per day per deck (task 181): a parent-set floor, per learner and deck.

The day's draw (``homeschool.practice.quest._draw`` / ``_draw_sittings``) gives a deck with a
minimum at least that many rounds in the day: in sitting mode spread over the sittings
(5 over 3 → 2, 2, 1), in the one-list mode on the deck's quest. 0 (the default, or no row):
the draw as before. Ignored while the learner has no unlocked unit in the deck."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class PracticeDeckMinimum(models.Model):
    _name = "homeschool.practice.deck.minimum"
    _description = "Minimum lessons per day"
    _inherit = ["homeschool.company.mixin"]
    _order = "student_id, deck_id"

    student_id = fields.Many2one("homeschool.student", "Learner", required=True, ondelete="cascade", index=True,
                                 check_company=True)
    deck_id = fields.Many2one("homeschool.practice.deck", "Deck", required=True, ondelete="cascade",
                              check_company=True)
    minimum = fields.Integer(
        "Minimum", default=0,
        help="Lessons (rounds) of this deck the learner does at least every practice day, spread over the day's "
             "sessions. 0: no minimum.")

    _student_deck_unique = models.Constraint("unique(student_id, deck_id)", "One minimum per learner and deck.")

    @api.constrains("minimum")
    def _check_minimum(self):
        for row in self:
            if row.minimum < 0:
                raise ValidationError(self.env._("A minimum of lessons per day cannot be negative."))
