# -*- coding: utf-8 -*-
"""UC-62 — the « Load … » buttons of the decks list (task 146).

Acceptance criteria
-------------------
1. The header buttons of Practice › Decks (« Load French grammar decks », « Load math
   practice decks », « Load English practice set », « Load additions and subtractions »,
   « Load number sequences », « Load times tables ») work the way the web client calls them:
   ``call_kw(model, method, [ids], {})`` with an empty selection or with selected decks. No
   TypeError; the selection is ignored; the decks land in the manager's current company.
2. A manager whose current company is a second family loads into that family only; the
   first family is untouched.
3. « Load times tables » creates, in the current company, one deck « Times tables »
   (« Tables de multiplication » in French): tables 2 to 12 (11 units), 13 facts each (× 0 to
   × 12), a quest every day, auto-unlock at 80 %, subject Mathematics. Nothing is unlocked:
   the parent opens the first tables. Idempotent: the deck is found by its cards' keys
   (« 7x8 »), even renamed; a second click creates nothing. An existing tables deck is only
   completed with its missing facts, never reconfigured (its auto-unlock is kept).
4. Anyone but a homeschool manager gets an AccessError, and nothing is created.
Everything is synthetic.
"""
import re

from odoo.exceptions import AccessError
from odoo.service.model import call_kw
from odoo.tests import new_test_user, tagged
from odoo.tools.misc import mute_logger

from .common import PracticeCase

LOADERS = ["action_load_grammar_fr", "action_load_math", "action_load_english", "action_load_add_sub",
           "action_load_sequences", "action_load_tables"]
TABLE_KEY = re.compile(r"\d+x\d+")


@tagged("post_install", "-at_install")
class TestLoadButtons(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager_b = cls.manager_user(cls, company=cls.company_b, login="uc62_manager_b")
        cls.Deck_b = cls.Deck.with_user(cls.manager_b).with_company(cls.company_b)

    def decks_of(self, company):
        return self.Deck.sudo().with_context(active_test=False).search([("company_id", "=", company.id)])

    def tables_decks(self, company):
        return self.decks_of(company).filtered(lambda d: any(
            TABLE_KEY.fullmatch(k or "") for k in d.with_context(active_test=False).item_ids.mapped("key")))

    def test_buttons_with_an_empty_selection(self):
        before_a = self.decks_of(self.company)
        for method in LOADERS:
            with self.subTest(method=method):
                self.assertTrue(call_kw(self.Deck_b, method, [[]], {}))
        loaded = self.decks_of(self.company_b)
        self.assertGreaterEqual(len(loaded), 7, "grammar, math, English, add/sub, sequences and tables decks")
        self.assertEqual(self.decks_of(self.company), before_a, "the first family is untouched")

    def test_buttons_with_selected_decks(self):
        mine = self.Deck.sudo().create({"name": "Synthetic selected deck", "company_id": self.company_b.id})
        for method in LOADERS:
            with self.subTest(method=method):
                self.assertTrue(call_kw(self.Deck_b, method, [[mine.id]], {}))
        self.assertEqual(mine.name, "Synthetic selected deck", "the selection is ignored")
        self.assertFalse(mine.unit_ids)
        self.assertTrue(self.tables_decks(self.company_b))
        self.assertEqual(self.decks_of(self.company_b).company_id, self.company_b)

    def test_tables_deck(self):
        call_kw(self.Deck_b, "action_load_tables", [[]], {})
        deck = self.tables_decks(self.company_b)
        self.assertEqual(len(deck), 1)
        self.assertEqual(self.decks_of(self.company_b), deck, "loads this deck and nothing else")
        self.assertEqual(deck.name, "Times tables")
        self.assertTrue(deck.quest_daily)
        self.assertEqual(deck.auto_unlock_at, 80)
        self.assertEqual(deck.subject_id, self.math)
        units = deck.unit_ids.sorted("sequence")
        self.assertEqual(units.mapped("sequence"), list(range(2, 13)))
        for unit in units:
            self.assertEqual(len(unit.item_ids), 13, unit.name)
            self.assertEqual(sorted(unit.item_ids.mapped("step")), list(range(13)))
        self.assertFalse(self.env["homeschool.practice.unit.access"].sudo().search([("unit_id", "in", units.ids)]),
                         "nothing is unlocked")

    def test_tables_in_french(self):
        if not self.env["res.lang"]._lang_get("fr_CA"):
            self.env["res.lang"]._activate_lang("fr_CA")
        self.env["ir.module.module"]._load_module_terms(["homeschool_practice"], ["fr_CA"], overwrite=True)
        call_kw(self.Deck_b, "action_load_tables", [[]], {})
        deck = self.tables_decks(self.company_b)
        self.assertEqual(deck.with_context(lang="fr_CA").name, "Tables de multiplication")
        self.assertEqual(deck.with_context(lang="en_US").name, "Times tables")

    def test_tables_idempotent(self):
        call_kw(self.Deck_b, "action_load_tables", [[]], {})
        deck = self.tables_decks(self.company_b)
        deck.name = "Renamed by a parent (synthetic)"
        units, items = deck.unit_ids, deck.item_ids
        call_kw(self.Deck_b, "action_load_tables", [[deck.id]], {})
        self.assertEqual(self.tables_decks(self.company_b), deck)
        self.assertEqual(deck.unit_ids, units)
        self.assertEqual(deck.item_ids, items)

    def test_existing_tables_deck_only_completed(self):
        # the main family already has a tables deck (tables 2–9, auto-unlock off): completed, not reconfigured
        self.assertEqual(self.deck.auto_unlock_at, 0)
        self.deck.quest_daily = False
        manager = self.manager_user(login="uc62_manager_a")
        before = self.decks_of(self.company)
        call_kw(self.Deck.with_user(manager), "action_load_tables", [[]], {})
        self.assertEqual(self.decks_of(self.company), before, "no second tables deck")
        self.assertEqual(self.deck.auto_unlock_at, 0)
        self.assertFalse(self.deck.quest_daily)
        self.assertEqual(self.deck.name, "Times tables")
        self.assertEqual(sorted(self.deck.unit_ids.mapped("sequence")), list(range(2, 13)))
        self.assertEqual(len(self.deck.item_ids), 11 * 13)
        self.assertFalse(self.decks_of(self.company_b))

    def test_managers_only(self):
        portal = new_test_user(self.env, login="uc62_portal", groups="base.group_portal")
        user = new_test_user(self.env, login="uc62_user", groups="base.group_user")
        before = self.Deck.sudo().with_context(active_test=False).search([])
        for who in (portal, user):
            for method in LOADERS:
                with self.subTest(user=who.login, method=method), self.assertRaises(AccessError), \
                        mute_logger("odoo.models"):
                    call_kw(self.Deck.with_user(who), method, [[]], {})
        self.assertEqual(self.Deck.sudo().with_context(active_test=False).search([]), before)
