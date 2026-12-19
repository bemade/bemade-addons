# -*- coding: utf-8 -*-
"""UC-59 (task 143) — Enough different sentences.

Acceptance criteria
-------------------
1. Every new « tap the words » card has at least 10 distinct versions (``catalog.TARGET_WORDS``)
   or an exception row with its reason, and the variety check finds no problem in either
   grammar set.
2. No two versions of a card are twins (same instruction and same sentence under two keys).
3. The asked group varies between versions where the card says so (« Sujet, groupe verbe,
   complément de phrase »: the sujet, the groupe verbe and the complément de phrase are all
   asked); every version asks one group or one class only.
"""
import random

from odoo.tests import TransactionCase, tagged

from odoo.addons.homeschool_practice.generators import catalog, core

NEW = {"grammar_fr": ["vb-15", "vb-16", "sj-15", "sj-16", "sj-17", "sj-18", "cm-17", "cm-18", "cm-19"],
       "grammar_fr_56": ["spc-16", "spc-17", "spc-18", "cp-17", "cp-18"]}


@tagged("post_install", "-at_install")
class TestWordsVariety(TransactionCase):

    def test_variety(self):
        self.assertGreaterEqual(catalog.TARGET_WORDS, 10)
        for set_name, keys in NEW.items():
            report = {r["key"]: r for r in catalog.check_set(set_name, draws=200)}
            exceptions = catalog.exceptions(set_name)
            self.assertFalse([p for r in report.values() for p in r["problems"]], set_name)
            for key in keys:
                r = report[key]
                self.assertEqual(r["mode"], "words", key)
                self.assertTrue(r["meets"] or exceptions.get(key, "").strip(), (key, r["count"]))

    def test_no_twins(self):
        for set_name, keys in NEW.items():
            pats = catalog.patterns(set_name)
            for key in keys:
                gen, params = pats[key]
                rng = random.Random("uc59/%s" % key)
                by_key = {}
                for _i in range(300):
                    v = core.realize(gen, params, rng)
                    by_key[core.version_key(v)] = (v["prompt"], v["answer"])
                self.assertEqual(len(set(by_key.values())), len(by_key), key)
                self.assertGreaterEqual(len(by_key), 10, key)

    def test_one_group_asked_and_it_varies(self):
        gen, params = catalog.patterns("grammar_fr_56")["spc-16"]
        rng = random.Random("uc59/asked")
        prompts = {core.realize(gen, params, rng)["prompt"] for _i in range(120)}
        self.assertEqual(prompts, {"Touche tous les mots du sujet.", "Touche tous les mots du groupe verbe.",
                                   "Touche tous les mots du complément de phrase."})
        for set_name, keys in NEW.items():
            pats = catalog.patterns(set_name)
            for key in keys:
                rng = random.Random("uc59/one/%s" % key)
                for _i in range(40):
                    v = core.realize(pats[key][0], pats[key][1], rng)
                    self.assertTrue(v["prompt"].startswith("Touche "), v["prompt"])
                    self.assertNotIn(" et ", v["prompt"], "one group or one class per card")
