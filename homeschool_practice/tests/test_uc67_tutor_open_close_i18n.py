# -*- coding: utf-8 -*-
"""UC-67 — Open / Close speaks French (task 147).

Acceptance criteria
-------------------
1. The setting reads « Tuteurs qui gèrent la pratique » in the backend.
2. A French tutor's progress page: « Ouvrir » / « Fermer », and the confirmation
   « Ouvrir « Huge sums » pour <learner> ? » with « Oui » / « Annuler »
   (website-aware: the ``frontend_lang`` cookie when ``website`` is installed).
"""
from lxml import html as lhtml

from odoo import Command
from odoo.tests import tagged

from .common import TutorManageHttpCase


@tagged("post_install", "-at_install")
class TestTutorOpenCloseFrench(TutorManageHttpCase):

    def form_for(self, root, url):
        """The form posting to ``url``; with ``website`` installed the page writes its
        actions with the language prefix (``/fr/my/…``)."""
        forms = [f for f in root.xpath("//form[@action]") if f.get("action").endswith(url)]
        self.assertEqual(len(forms), 1, url)
        return forms[0]

    def test_field_label(self):
        field = self.env["homeschool.student"].with_context(lang="fr_CA").fields_get(["practice_manager_user_ids"])
        self.assertEqual(field["practice_manager_user_ids"]["string"], "Tuteurs qui gèrent la pratique")

    def test_tutor_page(self):
        self.teacher.lang = "fr_CA"
        self.authenticate("hs_teacher", "hs_teacher")
        if self.env["ir.module.module"]._get("website").state == "installed":
            lang = self.env["res.lang"]._lang_get("fr_CA")
            for website in self.env["website"].sudo().search([]):
                if lang not in website.language_ids:
                    website.language_ids = [Command.link(lang.id)]
            self.opener.cookies.set("frontend_lang", "fr_CA")
        body = self.url_open(self.progress_url()).text
        root = lhtml.fromstring(body)
        form = self.form_for(root, self.unit_url(self.huge, "open"))
        self.assertEqual(form.get("data-hs-confirm-title"), "Ouvrir « Huge sums » pour %s ?" % self.student.name)
        self.assertEqual((form.get("data-hs-confirm-yes"), form.get("data-hs-confirm-cancel")), ("Oui", "Annuler"))
        self.assertIn("Ouvrir", form.text_content())
        close = self.form_for(root, self.unit_url(self.small, "close"))
        self.assertEqual(close.get("data-hs-confirm-title"), "Fermer « Small sums » pour %s ?" % self.student.name)
        self.assertIn("Fermer", close.text_content())
        self.assertIn("Pas encore ouvertes", body)
