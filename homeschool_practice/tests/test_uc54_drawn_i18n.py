# -*- coding: utf-8 -*-
"""UC-54 (task 142) — French for the drawn cards.

Acceptance criteria
-------------------
1. Every new learner string of the number line and shading cards comes in French for a
   fr_CA learner: the « Comment jouer » tips, the « fix it » lines after a miss, the arrow
   buttons' names and the drawings' names.
2. The parent's backend shows the new answer modes in French (« Droite numérique »,
   « Coloriage »).
"""
from odoo.tests import tagged

from .common import PracticeHttpCase


@tagged("post_install", "-at_install")
class TestDrawnI18n(PracticeHttpCase):

    def test_learner_labels(self):
        self.authenticate("hs_learner", "hs_learner")
        labels = self.call("/home")["labels"]
        self.assertTrue(labels["tip_line"].startswith("Touche le trait"), labels["tip_line"])
        self.assertTrue(labels["tip_shade"].startswith("Touche les parts"), labels["tip_shade"])
        self.assertEqual(labels["fix_line"], "Déplace le repère, puis vérifie encore.")
        self.assertEqual(labels["fix_shade"], "Corrige les figures en rouge, puis vérifie encore.")
        self.assertEqual((labels["tick_left"], labels["tick_right"]), ("Un trait vers la gauche", "Un trait vers la droite"))
        self.assertEqual((labels["number_line"], labels["shape"]), ("Droite numérique", "Figure à colorier"))

    def test_backend_modes(self):
        env = self.env(context=dict(self.env.context, lang="fr_CA"))
        modes = dict(env["homeschool.practice.item"]._fields["answer_mode"]._description_selection(env))
        self.assertEqual((modes["line"], modes["shade"]), ("Droite numérique", "Coloriage"))
