# -*- coding: utf-8 -*-
"""UC-61 (task 143) — French for the « tap the words » cards.

Acceptance criteria
-------------------
1. Every new learner string comes in French for a fr_CA learner: the « Comment jouer » tip,
   the « fix it » line after a miss and the sentence's name.
2. The parent's backend shows the new answer mode in French (« Toucher les mots »).
3. The instructions on the cards are French already (« Touche tous les mots du sujet. »).
"""
from odoo.tests import tagged

from .common import PracticeHttpCase


@tagged("post_install", "-at_install")
class TestWordsI18n(PracticeHttpCase):

    def test_learner_labels(self):
        self.authenticate("hs_learner", "hs_learner")
        labels = self.call("/home")["labels"]
        self.assertTrue(labels["tip_words"].startswith("Touche chaque mot"), labels["tip_words"])
        self.assertEqual(labels["fix_words"], "Corrige les mots, puis vérifie encore.")
        self.assertEqual(labels["sentence"], "Phrase")

    def test_backend_mode(self):
        env = self.env(context=dict(self.env.context, lang="fr_CA"))
        modes = dict(env["homeschool.practice.item"]._fields["answer_mode"]._description_selection(env))
        self.assertEqual(modes["words"], "Toucher les mots")
