# -*- coding: utf-8 -*-
"""UC-46 — « Une fraction d'une unité »: the fraction-of-a-unit cards get their own unit (task 144).

Acceptance criteria
-------------------
1. A fresh load of « Les conversions » has the unit « Une fraction d'une unité » (sequence
   7, after « Le temps »), with an intro (halves, quarters, eighths… of 1 000)
   and the curriculum codes MATH-MES-F.3, MATH-MES-E.3, MATH-OPE-B.4 (those present). It
   holds the 8 cards km-14, kg-05, kg-06, kg-09, l-04, l-05, l-08, l-11, still drawn by the
   fraction generator; « km et m », « kg et g » and « L et mL » no longer do. The time
   cards stay in « Le temps ». Like every concept unit it is locked until a parent unlocks it.
2. The 19.0.3.5.0 upgrade, on a database with the old layout (the 8 cards in their old
   units, one of them archived), in every family that loaded the deck: creates the unit,
   moves the 8 cards (archived included) into it, their versions and mastery rows with
   them, and unlocks it for every learner who has « kg et g » or « L et mL » unlocked (so no
   family loses cards); other learners keep it locked.
3. Running the upgrade twice changes nothing.
"""
import importlib.util
import os

from odoo.tests import tagged

from .common import PracticeCase

ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DECK = "Les conversions"
UNIT = "Une fraction d'une unité"
KEYS = ["km-14", "kg-05", "kg-06", "kg-09", "l-04", "l-05", "l-08", "l-11"]
OLD = {"km-14": "km et m", "kg-05": "kg et g", "kg-06": "kg et g", "kg-09": "kg et g",
       "l-04": "L et mL", "l-05": "L et mL", "l-08": "L et mL", "l-11": "L et mL"}


@tagged("post_install", "-at_install")
class TestFractionUnitSplit(PracticeCase):

    def migrate(self):
        path = os.path.join(ADDON, "migrations", "19.0.3.5.0", "post-migrate.py")
        spec = importlib.util.spec_from_file_location("hp_post_migrate_19_0_3_5_0", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, "19.0.3.4.0")
        self.env.invalidate_all()

    def unit(self, deck, name):
        return deck.with_context(active_test=False).unit_ids.filtered(lambda u: u.name == name)

    def items(self, deck):
        return deck.with_context(active_test=False).item_ids.filtered(lambda i: i.key in KEYS)

    def test_fresh_load(self):
        self.Deck.action_load_math()
        deck = self.Deck.search([("name", "=", DECK)])
        unit = self.unit(deck, UNIT)
        self.assertEqual(len(unit), 1)
        self.assertEqual(unit.sequence, 7)
        self.assertEqual(deck.unit_ids.sorted("sequence")[-1], unit)
        self.assertIn("1 000", unit.intro)
        self.assertEqual(sorted(unit.item_ids.mapped("key")), sorted(KEYS))
        self.assertTrue(all(i.generator for i in unit.item_ids))
        for name in ("km et m", "kg et g", "L et mL"):
            self.assertFalse(set(self.unit(deck, name).item_ids.mapped("key")) & set(KEYS), name)
        self.assertTrue({"t-08", "t-09", "t-11"} <= set(self.unit(deck, "Le temps (h, min, s, jours)").item_ids.mapped("key")))
        self.assertFalse(unit._unlocked_for(self.student))

    def old_layout(self, deck):
        """Back to the layout of 19.0.3.4.0: the 8 cards in their old units, one archived, no new unit."""
        for item in self.items(deck):
            item.unit_id = self.unit(deck, OLD[item.key])
        self.items(deck).filtered(lambda i: i.key == "kg-09").active = False
        self.env.flush_all()
        self.unit(deck, UNIT).unlink()

    def test_upgrade(self):
        Deck = self.Deck
        Deck.action_load_math()
        Deck.with_company(self.company_b).action_load_math()
        decks = Deck.with_context(active_test=False).search([("name", "=", DECK)])
        self.assertEqual(set(decks.company_id.ids), {self.company.id, self.company_b.id})
        for deck in decks:
            self.old_layout(deck)
        mine = decks.filtered(lambda d: d.company_id == self.company)
        theirs = decks - mine
        Student = self.env["homeschool.student"]
        with_l = Student.create({"partner_id": self.env["res.partner"].create({"name": "Learner L"}).id})
        without = Student.create({"partner_id": self.env["res.partner"].create({"name": "Learner none"}).id})
        self.unit(mine, "kg et g").action_unlock(self.student)
        self.unit(mine, "L et mL").action_unlock(with_l)
        self.unit(mine, "m, cm et mm").action_unlock(without)
        self.unit(theirs, "kg et g").sudo().action_unlock(self.student_b)
        practised = self.Mastery.search([("student_id", "=", self.student.id), ("item_id.key", "=", "kg-05")])
        self.assertTrue(practised, "kg et g introduces its cards")

        self.migrate()
        for deck in decks:
            unit = self.unit(deck, UNIT)
            self.assertEqual(len(unit), 1, deck.company_id.name)
            self.assertEqual(unit.sequence, 7)
            moved = self.items(deck)
            self.assertEqual(len(moved), 8)
            self.assertEqual(moved.unit_id, unit, "archived card included")
            self.assertEqual(moved.variant_ids.unit_id, unit, "versions follow")
        self.assertEqual(practised.unit_id, self.unit(mine, UNIT), "mastery rows follow")
        unit = self.unit(mine, UNIT)
        self.assertEqual(unit._unlocked_for(self.student), unit)
        self.assertEqual(unit._unlocked_for(with_l), unit)
        self.assertFalse(unit._unlocked_for(without))
        self.assertEqual(self.unit(theirs, UNIT).sudo()._unlocked_for(self.student_b), self.unit(theirs, UNIT))

        count = self.PItem.with_context(active_test=False).search_count([("key", "in", KEYS)])
        rows = self.env["homeschool.practice.unit.access"].search_count([])
        self.migrate()
        self.assertEqual(self.PItem.with_context(active_test=False).search_count([("key", "in", KEYS)]), count)
        self.assertEqual(self.env["homeschool.practice.unit.access"].search_count([]), rows, "idempotent")
        self.assertEqual(len(decks.with_context(active_test=False).unit_ids.filtered(lambda u: u.name == UNIT)), 2)
