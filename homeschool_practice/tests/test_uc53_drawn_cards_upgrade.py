# -*- coding: utf-8 -*-
"""UC-53 (task 142) — The 19.0.3.6.0 upgrade.

Acceptance criteria
-------------------
1. On a database that already has « Les fractions » in two families, without the new unit
   and cards (as in 19.0.3.5.0), the upgrade creates « Les décimaux sur la droite » in both
   decks and adds the 13 new cards by key, with their generators and version #1.
2. It unlocks nothing: no new access row; the new unit stays locked for every learner.
3. A learner who has one of the existing units unlocked (« Ordonner des fractions ») meets
   its new cards (a mastery row each: the unit is taught); no learner meets the cards of
   the new unit.
4. Running it twice changes nothing.
"""
import importlib.util
import os

from odoo.tests import tagged

from .common import PracticeCase

ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNIT = "Les décimaux sur la droite"
KEYS = ["lf-17", "lf-18", "lf-19", "lf-20", "eq-18", "eq-19", "or-19", "or-20", "or-21",
        "dl-01", "dl-02", "dl-03", "dl-04"]


@tagged("post_install", "-at_install")
class TestDrawnUpgrade(PracticeCase):

    def migrate(self):
        path = os.path.join(ADDON, "migrations", "19.0.3.6.0", "post-migrate.py")
        spec = importlib.util.spec_from_file_location("hp_post_migrate_19_0_3_6_0", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, "19.0.3.5.0")
        self.env.invalidate_all()

    def test_upgrade(self):
        Deck, Access = self.Deck, self.env["homeschool.practice.unit.access"].sudo()
        Deck.action_load_math()
        Deck.with_company(self.company_b).action_load_math()
        decks = Deck.sudo().search([("name", "=", "Les fractions")])
        self.assertEqual(set(decks.company_id.ids), {self.company.id, self.company_b.id})
        # back to 19.0.3.5.0: no new cards, no new unit
        decks.with_context(active_test=False).item_ids.filtered(lambda i: i.key in KEYS).unlink()
        decks.unit_ids.filtered(lambda u: u.name == UNIT).unlink()
        mine = decks.filtered(lambda d: d.company_id == self.company)
        theirs = decks - mine
        order = mine.unit_ids.filtered(lambda u: u.name == "Ordonner des fractions")
        order.action_unlock(self.student)
        theirs.unit_ids.filtered(lambda u: u.name == "Lire une fraction").sudo().action_unlock(self.student_b)
        self.env.flush_all()
        access_before = Access.search_read([], ["student_id", "unit_id", "state"], order="id")
        mastery_before = self.Mastery.search_count([("student_id", "=", self.student.id)])

        self.migrate()

        for deck in decks:
            deck.invalidate_recordset()
            unit = deck.unit_ids.filtered(lambda u: u.name == UNIT)
            self.assertEqual(len(unit), 1, deck.company_id.name)
            self.assertEqual(unit.sequence, 8)
            items = deck.item_ids.filtered(lambda i: i.key in KEYS)
            self.assertEqual(sorted(items.mapped("key")), sorted(KEYS), deck.company_id.name)
            self.assertTrue(all(items.mapped("generator")))
            self.assertTrue(all(items.mapped("variant_ids")), "version #1")
            self.assertEqual(sorted(unit.item_ids.mapped("key")), ["dl-01", "dl-02", "dl-03", "dl-04"])
        self.assertEqual(Access.search_read([], ["student_id", "unit_id", "state"], order="id"), access_before,
                         "nothing unlocked")
        for deck, student in ((mine, self.student), (theirs, self.student_b)):
            unit = deck.unit_ids.filtered(lambda u: u.name == UNIT)
            self.assertFalse(unit.sudo()._unlocked_for(student))
        met = self.Mastery.search([("student_id", "=", self.student.id), ("item_id.key", "in", KEYS)])
        self.assertEqual(sorted(met.item_id.mapped("key")), ["or-19", "or-20", "or-21"])
        self.assertEqual(self.Mastery.search_count([("student_id", "=", self.student.id)]) - mastery_before, 3)
        met_b = self.Mastery.sudo().search([("student_id", "=", self.student_b.id), ("item_id.key", "in", KEYS)])
        self.assertEqual(sorted(met_b.item_id.mapped("key")), ["lf-17", "lf-18", "lf-19", "lf-20"])

        counts = (len(decks.item_ids), len(decks.unit_ids), self.Mastery.sudo().search_count([]), Access.search_count([]))
        self.migrate()
        decks.invalidate_recordset()
        self.assertEqual((len(decks.item_ids), len(decks.unit_ids), self.Mastery.sudo().search_count([]),
                          Access.search_count([])), counts, "idempotent")
