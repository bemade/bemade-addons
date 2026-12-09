# -*- coding: utf-8 -*-
"""Task 139 — the progress page's dates in the reader's language (kit 19.0.1.27.0).

Acceptance criteria
-------------------
1. The tutor's progress payload gives a unit's « Unlocked on » and « Last practised »
   in babel's ``medium`` style (``pk_format_date``): « 4 déc. 2026 » for a fr_CA
   reader, « Dec 4, 2026 » in English, never the ISO form (``2026-12-04``) that Odoo's
   fr_CA ``date_format`` gives.
2. The same on the kit's shell and on the stock portal layout.

With ``website`` installed (the shared addons CI) the portal language follows the
website: the reader's language is added to every website and chosen with the
``frontend_lang`` cookie (a no-op without ``website``). Everything is synthetic.
"""
import re
from datetime import date, datetime

from odoo import Command
from odoo.tests import tagged

from .common import PracticeHttpCase

SWITCH = "bemade_portal_kit.enabled"
ISO = r"(?<![\w-])2026-12-0[45](?![\w-])"


@tagged("post_install", "-at_install")
class TestProgressDates(PracticeHttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.t7 = cls.deck.unit_ids.filtered(lambda u: u.sequence == 7)
        access = cls.env["homeschool.practice.unit.access"].sudo().search(
            [("student_id", "=", cls.student.id), ("unit_id", "=", cls.t7.id)])
        access.unlocked_on = date(2026, 12, 4)
        mastery = cls.env["homeschool.practice.mastery"].sudo().search(
            [("student_id", "=", cls.student.id), ("unit_id", "=", cls.t7.id)], limit=1)
        if not mastery:
            mastery = cls.env["homeschool.practice.mastery"].sudo().create({
                "student_id": cls.student.id, "item_id": cls.t7.item_ids[:1].id,
            })
        # noon, Toronto time: the 5th wherever the learner is
        mastery.last_seen = datetime(2026, 12, 5, 17, 0)

    def _reader(self, user, code):
        user.lang = code
        self.authenticate(user.login, user.login)
        if self.env["ir.module.module"]._get("website").state == "installed":
            lang = self.env["res.lang"]._lang_get(code)
            for website in self.env["website"].sudo().search([]):
                if lang not in website.language_ids:
                    website.language_ids = [Command.link(lang.id)]
            self.opener.cookies.set("frontend_lang", code)

    def _row(self, shell, code):
        self.env["ir.config_parameter"].sudo().set_param(SWITCH, "1" if shell else "0")
        self._reader(self.teacher, code)
        res = self.url_open("/my/homeschool/%d/practice/progress" % self.student.id)
        self.assertEqual(res.status_code, 200)
        match = re.search(r'(?s)data-hs-unit="%d">(.*?)</tr>' % self.t7.id, res.text)
        self.assertTrue(match, "the 7 table's row")
        return re.sub(r"<[^>]*>", " ", match.group(1))

    def test_french_medium_dates(self):
        for shell in (True, False):
            row = self._row(shell, "fr_CA")
            self.assertIn("4 déc. 2026", row, "unlocked on, shell=%s" % shell)
            self.assertIn("5 déc. 2026", row, "last practised, shell=%s" % shell)
            self.assertNotRegex(row, ISO, "shell=%s" % shell)

    def test_english_medium_dates(self):
        row = self._row(True, "en_US")
        self.assertIn("Dec 4, 2026", row)
        self.assertIn("Dec 5, 2026", row)
        self.assertNotRegex(row, ISO)
