# -*- coding: utf-8 -*-
"""UC-52 (task 142) — Where the drawn cards live, and « Les décimaux sur la droite ».

Acceptance criteria
-------------------
1. A fresh load of « Les fractions » has the new cards: shading cards and « Quelle fraction
   est coloriée ? » in « Lire une fraction » (lf-17…lf-20), a two-strip shading card and a
   number line in « Les fractions équivalentes » (eq-18, eq-19), number lines in « Ordonner
   des fractions » (or-19…or-21), each with its generator and hint.
2. The deck has an 8th unit, « Les décimaux sur la droite » (sequence 8, after « Fraction,
   nombre décimal, pourcentage »), with an intro on tenths (10 equal steps between 0 and 1;
   0,3 is 3 steps) and four number line cards (dl-01…dl-04: tenths, quarters, hundredths
   on a line of 100 small steps).
3. The unit is LOCKED for every learner, in every family, until a parent unlocks it.
4. Its cards use the decimal comma: « Place 0,3 sur la droite. », labels « 0,5 », and the
   right tick is right (0,25 is tick 25 of 100).
5. It is linked to the decimals curriculum codes found in ``homeschool.item`` (SEN-C,
   « Situer des nombres décimaux sur un axe »…); a code the database does not have is
   skipped.
"""
from odoo.tests import tagged

from odoo.addons.homeschool_practice.generators import core

from .common import PracticeCase

UNIT = "Les décimaux sur la droite"
NEW = {"Lire une fraction": {"lf-17": "shade", "lf-18": "shade", "lf-19": "choices", "lf-20": "shade"},
       "Les fractions équivalentes": {"eq-18": "shade", "eq-19": "line"},
       "Ordonner des fractions": {"or-19": "line", "or-20": "line", "or-21": "line"},
       UNIT: {"dl-01": "line", "dl-02": "line", "dl-03": "line", "dl-04": "line"}}


@tagged("post_install", "-at_install")
class TestDrawnUnits(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # synthetic curriculum rows carrying two of the unit's codes (the third is absent: skipped)
        cls.c7 = cls.Item.create({"code": "MATH-SEN-C.7.a", "name": "Place decimals on a line (test)",
                                  "subject_id": cls.math.id, "priorite": "core"})
        cls.c1 = cls.Item.create({"code": "MATH-SEN-C.1", "name": "Represent decimals (test)",
                                  "subject_id": cls.math.id, "priorite": "core"})

    def fractions(self, company=None):
        Deck = self.Deck.with_company(company) if company else self.Deck
        Deck.action_load_math()
        return self.Deck.sudo().search([("name", "=", "Les fractions"),
                                        ("company_id", "=", (company or self.env.company).id)])

    def test_cards_in_their_units(self):
        deck = self.fractions()
        for unit_name, keys in NEW.items():
            unit = deck.unit_ids.filtered(lambda u, n=unit_name: u.name == n)
            self.assertEqual(len(unit), 1, unit_name)
            items = {i.key: i for i in unit.item_ids}
            for key, mode in keys.items():
                self.assertIn(key, items, (unit_name, key))
                self.assertEqual(items[key].answer_mode, mode, key)
                self.assertTrue(items[key].generator, key)
                self.assertTrue(items[key].hint, key)
        self.assertTrue(deck.item_ids.filtered(lambda i: i.key == "lf-19").figure, "the reverse card has its drawing")

    def test_decimals_unit(self):
        deck = self.fractions()
        unit = deck.unit_ids.filtered(lambda u: u.name == UNIT)
        self.assertEqual(unit.sequence, 8)
        self.assertEqual(deck.unit_ids.sorted("sequence")[-1], unit)
        self.assertIn("0,3", unit.intro)
        self.assertIn("10", unit.intro)
        self.assertEqual(sorted(unit.item_ids.mapped("key")), ["dl-01", "dl-02", "dl-03", "dl-04"])
        self.assertEqual(unit.curriculum_item_ids, self.c7 | self.c1)

    def test_locked_for_every_learner(self):
        mine, theirs = self.fractions(), self.fractions(self.company_b)
        for deck, student in ((mine, self.student), (theirs, self.student_b)):
            unit = deck.unit_ids.filtered(lambda u: u.name == UNIT)
            self.assertFalse(unit._unlocked_for(student), student.name)
            self.assertFalse(self.env["homeschool.practice.unit.access"].sudo().search_count(
                [("unit_id", "=", unit.id), ("state", "=", "unlocked")]))
        # the rest of the deck unlocked does not open it either
        other = mine.unit_ids.filtered(lambda u: u.name == "Ordonner des fractions")
        other.action_unlock(self.student)
        self.assertFalse(mine.unit_ids.filtered(lambda u: u.name == UNIT)._unlocked_for(self.student))

    def test_decimal_comma_and_right_ticks(self):
        unit = self.fractions().unit_ids.filtered(lambda u: u.name == UNIT)
        items = {i.key: i for i in unit.item_ids}
        self.assertEqual(items["dl-01"].prompt, "Place 0,3 sur la droite.")
        self.assertTrue(items["dl-01"]._is_correct("3"))
        self.assertTrue(items["dl-02"]._is_correct("3"), "0,75 on quarters")
        self.assertTrue(items["dl-03"]._is_correct("25"), "0,25 on 100 small steps")
        self.assertTrue(items["dl-03"]._is_correct("24"), "within 2 % of the line (owner UAT, 2026-12-19)")
        self.assertFalse(items["dl-03"]._is_correct("22"))
        self.assertTrue(items["dl-04"]._is_correct("70"))
        self.assertEqual(core.parse_line(items["dl-03"].answer)["labels"], {0: "0", 50: "0,5", 100: "1"})
        for item in unit.item_ids:
            self.assertNotRegex(item.prompt, r"\d\.\d", item.key)
            self.assertNotRegex(item.hint, r"\d\.\d", item.key)
