# -*- coding: utf-8 -*-
"""Task 139 — dates in the reader's language (kit 19.0.1.27.0, ``pk_date``).

Acceptance criteria
-------------------
1. For a ``fr_CA`` reader, the traces list, a trace page (its date and its validation)
   and the reading log's book list show their dates in babel's ``medium`` style
   (« 4 déc. 2026 »), never the ISO form Odoo's fr_CA ``date_format`` gives
   (``2026-12-04``). URL and input values stay ISO, and so does a trace's code
   (``TR-2026-12-04-a``), an identifier.
2. Both ways a page is drawn: the kit's shell (switch on) and the stock portal layout
   (switch off): the templates' ``pk_date`` helper is there on both.
3. The written-out headings keep their own format: a reading entry's heading is still
   « vendredi 4 décembre 2026 ».
4. A reader in English gets the English medium style (« Dec 4, 2026 »).

On a database where ``website`` is installed (the shared addons CI) the portal language
follows the website: fr_CA is added to every website and chosen with the
``frontend_lang`` cookie (a no-op without ``website``). Every record is synthetic.
"""
import re
from datetime import date, datetime

from odoo import Command
from odoo.tests import tagged

from .common import HomeschoolPortalCase

SWITCH = "bemade_portal_kit.enabled"
SHELL = 'data-pk-app-shell="1"'
DEC_4 = date(2026, 12, 4)
# A standalone ISO date; a trace's code (``TR-2026-12-04-a``) is an identifier, not a date.
ISO = r"(?<![\w-])2026-12-04(?![\w-])"


@tagged("post_install", "-at_install")
class TestDatesLocale(HomeschoolPortalCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env["res.lang"]._activate_lang("fr_CA")
        env["ir.module.module"]._load_module_terms(["homeschool", "homeschool_portal"], ["fr_CA"])
        cls.trace_dec = env["homeschool.trace"].create({
            "name": "Winter poster", "student_id": cls.student.id, "date": DEC_4, "diffusion": "institutional",
        })
        # mid-afternoon UTC: the 4th in every North American time zone
        cls.trace_dec.sudo().write({"validated_at": datetime(2026, 12, 4, 15, 32)})
        cls.book_dec = env["homeschool.reading.book"].create({
            "student_id": cls.student.id, "title": "The Snow Fox", "author": "B. Invented",
            "started": DEC_4, "finished": date(2026, 12, 5),
        })
        cls.entry_dec = env["homeschool.reading.entry"].create({
            "book_id": cls.book_dec.id, "date": DEC_4, "word1": "frost", "word2": "den",
        })

    # helpers -------------------------------------------------------------
    def _website_installed(self):
        return self.env["ir.module.module"]._get("website").state == "installed"

    def _reader(self, user, code):
        """``user`` logged in, reading in ``code``: his own language and, with ``website``
        installed, the website's (every website lists it, the cookie selects it)."""
        user.lang = code
        self.login(user)
        if self._website_installed():
            lang = self.env["res.lang"]._lang_get(code)
            for website in self.env["website"].sudo().search([]):
                if lang not in website.language_ids:
                    website.language_ids = [Command.link(lang.id)]
            self.opener.cookies.set("frontend_lang", code)

    def _shell(self, on):
        self.env["ir.config_parameter"].sudo().set_param(SWITCH, "1" if on else "0")

    @staticmethod
    def _visible(body):
        """The page's text without its markup (attribute values such as ``?date=``
        links and ``<input type=date>`` values are ISO on purpose)."""
        body = re.sub(r"(?s)<(script|style)\b.*?</\1>", " ", body)
        return re.sub(r"<[^>]*>", " ", body)

    def _page(self, url, shell):
        res = self.get(url)
        self.assertEqual(res.status_code, 200, url)
        body = self.text(res)
        if shell:
            self.assertIn(SHELL, body, url)
        else:
            self.assertNotIn(SHELL, body, url)
        return self._visible(body)

    # 1 + 2 ---------------------------------------------------------------
    def _assert_french_dates(self, shell):
        self._shell(shell)
        self._reader(self.student_user, "fr_CA")
        tag = "shell" if shell else "stock layout"
        text = self._page(self.base() + "/traces", shell)
        self.assertIn("4 déc. 2026", text, "traces list, %s" % tag)
        self.assertNotRegex(text, ISO, "traces list, %s" % tag)
        text = self._page("%s/traces/%d" % (self.base(), self.trace_dec.id), shell)
        self.assertRegex(text, r"(?s)4 déc\. 2026\s+·", "trace date, %s" % tag)
        self.assertRegex(text, r"(?s)Validée le\s+4 déc\. 2026", "trace validation, %s" % tag)
        self.assertNotRegex(text, ISO, "trace page, %s" % tag)
        text = self._page(self.base() + "/reading", shell)
        self.assertIn("4 déc. 2026", text, "book started, %s" % tag)
        self.assertIn("5 déc. 2026", text, "book finished, %s" % tag)
        self.assertNotRegex(text, ISO, "reading log, %s" % tag)
        # 3: the written-out heading of an entry keeps its own format
        text = self._page("%s/reading/%d" % (self.base(), self.book_dec.id), shell)
        self.assertIn("vendredi 4 décembre 2026", text, "entry heading, %s" % tag)
        self.assertNotRegex(text, ISO, "book page, %s" % tag)

    def test_french_dates_in_the_shell(self):
        self._assert_french_dates(shell=True)

    def test_french_dates_on_the_stock_layout(self):
        self._assert_french_dates(shell=False)

    # 4 -------------------------------------------------------------------
    def test_english_reader(self):
        self._shell(True)
        self._reader(self.teacher, "en_US")
        text = self._page(self.base() + "/traces", True)
        self.assertIn("Dec 4, 2026", text)
        self.assertNotRegex(text, ISO)
        self.assertNotIn("déc.", text)
