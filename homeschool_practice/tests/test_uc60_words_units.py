# -*- coding: utf-8 -*-
"""UC-60 (task 143) — The new cards in their units, and the 19.0.3.7.0 upgrade.

Acceptance criteria
-------------------
1. Loading the French grammar decks puts the 14 « tap the words » cards in the 5 units named
   by the plan, after the existing cards and mixed with them (each unit keeps its choices
   cards): « Le verbe » (2), « Le sujet » (4), « Nom, déterminant ou adjectif » (3), « Sujet,
   groupe verbe, complément de phrase » (3), « Le complément de phrase » (2). Each has its
   generator and its version #1.
2. The upgrade, on a database that has the grammar decks in two families without the new
   cards (as in 19.0.3.6.0), adds them by key in both families, with their generators.
3. It creates no unit and changes no access row; a learner who has one of these units
   unlocked meets its new cards (a mastery row each), in each family.
4. Running it twice changes nothing.
"""
import importlib.util
import os

from odoo.tests import tagged

from .common import PracticeCase

ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNITS = {
    "Le verbe": ["vb-15", "vb-16"],
    "Le sujet": ["sj-15", "sj-16", "sj-17", "sj-18"],
    "Nom, déterminant ou adjectif": ["cm-17", "cm-18", "cm-19"],
    "Sujet, groupe verbe, complément de phrase": ["spc-16", "spc-17", "spc-18"],
    "Le complément de phrase": ["cp-17", "cp-18"],
}
KEYS = [k for keys in UNITS.values() for k in keys]


@tagged("post_install", "-at_install")
class TestWordsUnits(PracticeCase):

    def migrate(self):
        path = os.path.join(ADDON, "migrations", "19.0.3.7.0", "post-migrate.py")
        spec = importlib.util.spec_from_file_location("hp_post_migrate_19_0_3_7_0", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, "19.0.3.6.0")
        self.env.invalidate_all()

    def units(self, company):
        return self.env["homeschool.practice.unit"].sudo().search(
            [("name", "in", list(UNITS)), ("deck_id.company_id", "=", company.id)])

    def test_fresh_load(self):
        self.Deck.action_load_grammar_fr()
        units = self.units(self.company)
        self.assertEqual(sorted(units.mapped("name")), sorted(UNITS))
        for unit in units:
            new = unit.item_ids.filtered(lambda i: i.key in UNITS[unit.name])
            self.assertEqual(sorted(new.mapped("key")), sorted(UNITS[unit.name]), unit.name)
            self.assertEqual(set(new.mapped("answer_mode")), {"words"})
            self.assertTrue(all(new.mapped("generator")), unit.name)
            self.assertTrue(all(new.mapped("variant_ids")), "version #1")
            old = unit.item_ids - new
            self.assertIn("choices", old.mapped("answer_mode"), "mixed with the existing cards")
            self.assertGreater(min(new.mapped("step")), max(old.mapped("step")), "after the existing cards")

    def test_upgrade(self):
        Deck, Access = self.Deck, self.env["homeschool.practice.unit.access"].sudo()
        Deck.action_load_grammar_fr()
        Deck.with_company(self.company_b).action_load_grammar_fr()
        Item = self.env["homeschool.practice.item"].sudo().with_context(active_test=False)
        Item.search([("key", "in", KEYS)]).unlink()  # back to 19.0.3.6.0
        mine, theirs = self.units(self.company), self.units(self.company_b)
        mine.filtered(lambda u: u.name == "Le sujet").action_unlock(self.student)
        theirs.filtered(lambda u: u.name == "Le complément de phrase").sudo().action_unlock(self.student_b)
        self.env.flush_all()
        units_before = self.env["homeschool.practice.unit"].sudo().search_count([])
        access_before = Access.search_read([], ["student_id", "unit_id", "state"], order="id")
        mastery_before = self.Mastery.sudo().search_count([])

        self.migrate()

        for company in (self.company, self.company_b):
            for unit in self.units(company):
                new = unit.item_ids.filtered(lambda i: i.key in UNITS[unit.name])
                self.assertEqual(sorted(new.mapped("key")), sorted(UNITS[unit.name]), (company.name, unit.name))
                self.assertTrue(all(new.mapped("generator")))
                self.assertEqual(set(new.mapped("answer_mode")), {"words"})
        self.assertEqual(self.env["homeschool.practice.unit"].sudo().search_count([]), units_before, "no new unit")
        self.assertEqual(Access.search_read([], ["student_id", "unit_id", "state"], order="id"), access_before,
                         "nothing unlocked or locked")
        met = self.Mastery.search([("student_id", "=", self.student.id), ("item_id.key", "in", KEYS)])
        self.assertEqual(sorted(met.item_id.mapped("key")), UNITS["Le sujet"])
        met_b = self.Mastery.sudo().search([("student_id", "=", self.student_b.id), ("item_id.key", "in", KEYS)])
        self.assertEqual(sorted(met_b.item_id.mapped("key")), UNITS["Le complément de phrase"])
        self.assertEqual(self.Mastery.sudo().search_count([]) - mastery_before, 6)

        counts = (Item.search_count([]), self.Mastery.sudo().search_count([]), Access.search_count([]))
        self.migrate()
        self.assertEqual((Item.search_count([]), self.Mastery.sudo().search_count([]), Access.search_count([])),
                         counts, "idempotent")
