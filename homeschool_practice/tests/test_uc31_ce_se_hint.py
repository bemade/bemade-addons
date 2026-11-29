# -*- coding: utf-8 -*-
"""UC-31 — « ce » ou « se » teaches the ce → cette / ces trick.

Acceptance criteria
-------------------
1. Loading the French grammar decks on a fresh company gives the « ce » ou « se » unit the
   trick: its intro says « ce » can be changed for « cette » or « ces » (« essaie « ces » »),
   and every card's hint (the unit's) tells to try « cette » or « ces » in front of a noun and
   « me » or « te » in front of a verb.
2. The 19.0.1.10.1 migration rewrites a unit loaded with the old texts, in every company
   and every installed language (fr_CA tested): the intro, and the cards carrying the old
   unit hint. A card with its own hint keeps it. Other units are untouched. Running it again
   changes nothing.
"""
import importlib.util
import os

from odoo.tests import tagged

from .common import PracticeCase

UNIT = "« ce » ou « se »"
OLD_HINT = "Devant un verbe, c'est « se » (je me…, tu te…). Devant un nom, c'est « ce »."
OLD_INTRO = ("« se » va devant un verbe : on peut le changer pour « me » ou « te » en changeant la personne "
             "(il se lave → je me lave). « ce » va devant un nom (ce chien, ce matin).")
NEW_HINT = ("Devant un nom, essaie « cette » ou « ces » : si ça marche, c'est « ce » (ce chien → ces chiens). "
            "Devant un verbe, essaie « me » ou « te » : c'est « se » (il se lave → je me lave).")
NEW_INTRO = ("« ce » va devant un nom : on peut le changer pour « cette » ou « ces » (ce chien → ces chiens ; "
             "ce matin → cette journée… ou ces matins). « se » va devant un verbe : on peut le changer pour "
             "« me » ou « te » en changeant la personne (il se lave → je me lave). Le truc : essaie « ces » ; "
             "si la phrase marche, écris « ce ».")


@tagged("post_install", "-at_install")
class TestCeSeHint(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.env["res.lang"]._lang_get("fr_CA"):
            cls.env["res.lang"]._activate_lang("fr_CA")

    def ce_se(self, company=None):
        return self.Unit.with_context(active_test=False).search(
            [("name", "=", UNIT), ("company_id", "=", (company or self.env.company).id)])

    def migrate(self):
        path = os.path.join(os.path.dirname(__file__), "..", "migrations", "19.0.1.10.1", "post-migrate.py")
        spec = importlib.util.spec_from_file_location("hs_practice_mig_1_10_1", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.migrate(self.env.cr, "19.0.1.10.0")
        self.env.invalidate_all()

    def test_fresh_load_teaches_the_trick(self):
        self.Deck.action_load_grammar_fr()
        unit = self.ce_se()
        self.assertEqual(len(unit), 1)
        self.assertEqual(unit.intro, NEW_INTRO)  # whole: a « ; » must not cut it (CSV field quoted)
        self.assertEqual(set(unit.item_ids.mapped("hint")), {NEW_HINT})

    def test_migration_rewrites_old_texts(self):
        other_company = self.env["res.company"].create({"name": "Synthetic family B"})
        self.Deck.action_load_grammar_fr()
        self.Deck.with_company(other_company).action_load_grammar_fr()
        units = self.ce_se() | self.ce_se(other_company)
        self.assertEqual(len(units), 2)
        # Put the decks back to what 19.0.1.10.0 loaded, in both languages.
        for lang in ("en_US", "fr_CA"):
            units.with_context(lang=lang).intro = OLD_INTRO
            units.item_ids.with_context(lang=lang).hint = OLD_HINT
        own = self.ce_se().item_ids.sorted("step")[0]
        for lang in ("en_US", "fr_CA"):
            own.with_context(lang=lang).hint = "Synthetic hint a parent wrote."
        a_unit = self.Unit.search([("name", "=", "« a » ou « à »"), ("company_id", "=", self.env.company.id)])
        a_intro, a_hints = a_unit.intro, a_unit.item_ids.mapped("hint")

        self.migrate()
        for _round in range(2):  # idempotent
            for lang in ("en_US", "fr_CA"):
                for unit in units.with_context(lang=lang):
                    self.assertEqual(unit.intro, NEW_INTRO, (lang, unit.company_id.name))
                    hints = set((unit.item_ids - own).mapped("hint"))
                    self.assertEqual(hints, {NEW_HINT}, (lang, unit.company_id.name))
                self.assertEqual(own.with_context(lang=lang).hint, "Synthetic hint a parent wrote.")
            self.assertEqual(a_unit.intro, a_intro)
            self.assertEqual(a_unit.item_ids.mapped("hint"), a_hints)
            self.migrate()
