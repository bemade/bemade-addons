# -*- coding: utf-8 -*-
"""UC-47 — « Revoir ensemble » speaks French (task 144).

Acceptance criteria
-------------------
1. The learner's labels (``learner_labels``: Python strings, loaded only with their
   ``#. odoo-python`` entry) come in French for a French learner: the button, the two
   questions, the two answers and the closing message.
2. The parent's words are French in the backend: the « parked » state, « Il l’a choisi » /
   « Proposé par l’appli », the menu « À revoir ensemble », the « Réactiver » button.
3. The tutor's progress page shows « À revoir ensemble » and « Remettre dans la pratique »
   in French (website-aware: the ``frontend_lang`` cookie when ``website`` is installed).
"""
from odoo import Command
from odoo.tests import tagged

from .common import ParkHttpCase

LEARNER = {
    "park": "Revoir ensemble",
    "park_ask": "Tu veux revoir « {unit} » avec un adulte avant de t’exercer ?",
    "park_offer": "Celui-là est difficile. On le revoit ensemble avant de continuer ?",
    "park_yes": "Oui, on le revoit ensemble",
    "park_no": "Non, je continue",
    "parked": "C’est noté ! On le reverra ensemble.",
}


@tagged("post_install", "-at_install")
class TestParkFrench(ParkHttpCase):

    def test_learner_labels(self):
        self.authenticate("hs_learner", "hs_learner")
        labels = self.call("/home")["labels"]
        for key, text in LEARNER.items():
            self.assertEqual(labels[key], text, key)

    def test_backend_words(self):
        env = self.env(context=dict(self.env.context, lang="fr_CA"))
        Access = env["homeschool.practice.unit.access"]
        states = dict(Access._fields["state"]._description_selection(env))
        self.assertEqual(states["parked"], "À revoir ensemble")
        how = dict(Access._fields["parked_how"]._description_selection(env))
        self.assertEqual(how, {"button": "Il l’a choisi", "offer": "Proposé par l’appli"})
        self.assertEqual(env.ref("homeschool_practice.menu_practice_parked").name, "À revoir ensemble")
        self.assertEqual(env.ref("homeschool_practice.action_unit_access_parked").name, "À revoir ensemble")
        arch = env.ref("homeschool_practice.view_unit_access_parked_list").arch
        self.assertIn('string="Réactiver"', arch)

    def test_tutor_page(self):
        self.access(self.small).write({"state": "parked", "parked_how": "offer"})
        self.teacher.lang = "fr_CA"
        self.authenticate("hs_teacher", "hs_teacher")
        if self.env["ir.module.module"]._get("website").state == "installed":
            lang = self.env["res.lang"]._lang_get("fr_CA")
            for website in self.env["website"].sudo().search([]):
                if lang not in website.language_ids:
                    website.language_ids = [Command.link(lang.id)]
            self.opener.cookies.set("frontend_lang", "fr_CA")
        body = self.url_open("/my/homeschool/%d/practice/progress" % self.student.id).text
        self.assertIn("À revoir ensemble", body)
        self.assertIn("Remettre dans la pratique", body)
        self.assertIn("Proposé par l’appli", body)
