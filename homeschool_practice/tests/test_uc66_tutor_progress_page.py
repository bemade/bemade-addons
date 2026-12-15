# -*- coding: utf-8 -*-
"""UC-66 — The progress page of a managing tutor (task 147).

Acceptance criteria
-------------------
1. A managing tutor sees every active deck of the family with all its units: each open unit
   with its numbers and « Close »; the units not open yet, listed under their deck, with
   « Open ». Units set aside stay in « To go over together » only (no Open / Close there).
   Another family's decks never show.
2. Each button is a plain POST form (CSRF) to its route, so it works without a script, and
   carries the confirmation the page asks in its own sheet: « Open “Unit” for <learner>? » /
   « Close “Unit” for <learner>? » with Yes / Cancel (never the browser's confirm()).
3. A tutor who does not manage the learner's practice reads exactly the page as before:
   no Open / Close, no locked units.
4. The confirmation script is in the portal app's bundle.
"""
from lxml import html as lhtml

from odoo import fields
from odoo.tests import tagged

from .common import TutorManageHttpCase


@tagged("post_install", "-at_install")
class TestTutorProgressPage(TutorManageHttpCase):

    @staticmethod
    def path(form):
        """A form's action without the language prefix ``website`` adds (``/fr/my/…``)."""
        action = form.get("action")
        return action[action.index("/my/"):] if "/my/" in action else action

    def page(self, login):
        self.authenticate(login, login)
        res = self.url_open(self.progress_url())
        self.assertEqual(res.status_code, 200)
        return lhtml.fromstring(res.text)

    def test_managing_tutor_page(self):
        self.access(self.big).write({"state": "parked", "parked_on": fields.Datetime.now(), "parked_how": "offer"})
        root = self.page("hs_teacher")
        deck = root.xpath('//*[@data-hs-deck="%d"]' % self.sums.id)[0]
        self.assertEqual(deck.get("id"), "hs-deck-%d" % self.sums.id)
        close = deck.xpath('.//form[@data-hs-unit-action="close"]')
        self.assertEqual([self.path(f) for f in close], [self.unit_url(self.small, "close")])
        opens = deck.xpath('.//form[@data-hs-unit-action="open"]')
        self.assertEqual([self.path(f) for f in opens], [self.unit_url(self.huge, "open")])
        self.assertNotIn(self.unit_url(self.big, "open"), [self.path(f) for f in root.xpath("//form[@action]")],
                         "parked: not here")
        self.assertTrue(root.xpath('//*[@data-hs-parked]'))
        form = opens[0]
        self.assertEqual(form.get("method"), "post")
        self.assertTrue(form.xpath('.//input[@name="csrf_token"]/@value')[0])
        self.assertTrue(form.xpath('.//button[@type="submit"]'))
        self.assertEqual(form.get("data-hs-confirm-title"), "Open “Huge sums” for %s?" % self.student.name)
        self.assertEqual(close[0].get("data-hs-confirm-title"), "Close “Small sums” for %s?" % self.student.name)
        self.assertEqual((form.get("data-hs-confirm-yes"), form.get("data-hs-confirm-cancel")), ("Yes", "Cancel"))
        self.assertTrue(form.get("data-hs-confirm-message"))
        self.assertNotIn("confirm(", lhtml.tostring(root, encoding="unicode").replace("pkConfirm(", ""))
        self.assertNotIn(self.deck_b.name, lhtml.tostring(root, encoding="unicode"))

    def test_deck_with_nothing_open_yet(self):
        deck2 = self.env["homeschool.practice.deck"].create({"name": "Synthetic halves", "sequence": 50})
        unit = self.env["homeschool.practice.unit"].create({"deck_id": deck2.id, "name": "Halves"})
        root = self.page("hs_teacher")
        forms = root.xpath('//*[@data-hs-deck="%d"]//form[@action]' % deck2.id)
        self.assertIn(self.unit_url(unit, "open"), [self.path(f) for f in forms])

    def test_non_managing_tutor_page(self):
        root = self.page("hs_reader")
        self.assertFalse(root.xpath('//form[@data-hs-unit-action]'))
        self.assertFalse(root.xpath('//*[@data-hs-locked-unit]'))
        self.assertTrue(root.xpath('//*[@data-hs-unit="%d"]' % self.small.id))
        self.assertFalse(root.xpath('//*[@data-hs-unit="%d"]' % self.huge.id))
        self.assertNotIn("Huge sums", lhtml.tostring(root, encoding="unicode"))

    def test_other_learner_read_only_for_teacher(self):
        self.authenticate("hs_teacher", "hs_teacher")
        root = lhtml.fromstring(self.url_open(self.progress_url(self.other_student)).text)
        self.assertFalse(root.xpath('//form[@data-hs-unit-action]'))

    def test_script_in_the_app_bundle(self):
        files = self.env["ir.asset"]._get_asset_paths("bemade_portal_kit.assets_shell", {})
        paths = [f[0] for f in files]
        self.assertTrue(any(p.endswith("homeschool_practice/static/src/js/unit_toggle.js") for p in paths), paths[-5:])
        js = self.url_open("/homeschool_practice/static/src/js/unit_toggle.js").text
        self.assertIn("pkConfirm", js)
        self.assertNotIn("window.confirm", js)
