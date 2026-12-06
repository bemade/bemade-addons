# -*- coding: utf-8 -*-
"""UC-37 — Card generators and the French engine (task 135).

Acceptance criteria
-------------------
1. The French engine agrees and conjugates from tables: nouns' plurals (‑al → ‑aux,
   ‑eau → ‑eaux, ‑ou → ‑oux for the seven, ‑ail → ‑ails / ‑aux), adjectives' four forms
   (doux / douce, gentil / gentille, -al → -aux), elision (l', cet, mon before a vowel),
   « de » before a plural adjective, à / de + le / les contracted; verbs by tense and person
   (ç / ge before a and o, è / doubled consonant / y → i before a silent ending, the
   irregular tables, « être » participles agreed).
2. Every shipped card set's patterns draw valid versions: no empty slot, no duplicate
   choice, exactly one right choice and it is among the choices, the card's answer mode,
   the unit's fixed option set (« a » ou « à »); keypad answers are digits.
3. Every non-table card meets the variety target (≥ 30 generated or ≥ 10 authored
   versions) or is listed as an exception with a reason.
4. No generated or authored French content says « prédicat » (owner, 2026-12-06).
5. The sample sheet (``tools/variant_sample.py``) renders every varying card.
"""
import os
import random
import subprocess
import sys

from odoo.tests import TransactionCase, tagged

from ..generators import catalog, core, fr

ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@tagged("post_install", "-at_install")
class TestFrenchEngine(TransactionCase):

    def test_noun_plurals(self):
        expect = {"cheval": "chevaux", "journal": "journaux", "bateau": "bateaux", "chou": "choux",
                  "caillou": "cailloux", "bijou": "bijoux", "genou": "genoux", "jeu": "jeux",
                  "chandail": "chandails", "travail": "travaux", "festival": "festivals", "souris": "souris",
                  "œil": "yeux"}
        for sing, plur in expect.items():
            self.assertEqual(fr.noun(sing).plur, plur)

    def test_adjective_forms(self):
        cases = {"doux": ("douce", "doux", "douces"), "gentil": ("gentille", "gentils", "gentilles"),
                 "amical": ("amicale", "amicaux", "amicales"), "gris": ("grise", "gris", "grises"),
                 "neuf": ("neuve", "neufs", "neuves"), "blanc": ("blanche", "blancs", "blanches"),
                 "inquiet": ("inquiète", "inquiets", "inquiètes"), "drôle": ("drôle", "drôles", "drôles")}
        for ms, (fs, mp, fp) in cases.items():
            a = fr.adjective(ms)
            agree = fr.agree
            self.assertEqual(agree(a, "f", "s"), fs)
            self.assertEqual((agree(a, "m", "p"), agree(a, "f", "p")), (mp, fp))
        self.assertEqual(fr.agree_many(fr.adjective("rouge"), ["m", "f"]), "rouges")
        self.assertEqual(fr.agree_many(fr.adjective("neuf"), ["f", "f"]), "neuves")
        self.assertEqual(fr.agree_many(fr.adjective("neuf"), ["m", "f"]), "neufs")

    def test_noun_groups(self):
        gn = lambda n, num, det, adj=None: str(fr.GN(fr.noun(n), num, det, fr.adjective(adj) if adj else None))
        self.assertEqual(gn("arbre", "s", "def"), "l'arbre")
        self.assertEqual(gn("arbre", "s", "dem"), "cet arbre")
        self.assertEqual(gn("école", "s", "dem"), "cette école")
        self.assertEqual(gn("amie", "s", "poss1"), "mon amie")
        self.assertEqual(gn("hibou", "s", "def"), "le hibou")
        self.assertEqual(gn("arbre", "s", "indef", "beau"), "un bel arbre")
        self.assertEqual(gn("maison", "p", "indef", "petit"), "de petites maisons")
        self.assertEqual(gn("cheval", "p", "def", "blanc"), "les chevaux blancs")
        self.assertEqual(gn("souris", "p", "def", "gris"), "les souris grises")
        self.assertEqual(fr.contract("à", "le parc"), "au parc")
        self.assertEqual(fr.contract("de", "les amis"), "des amis")
        self.assertEqual(fr.contract("à", "l'école"), "à l'école")

    def test_conjugation(self):
        c = lambda inf, tense, p: fr.conjugate(fr.verb(inf), tense, p)
        self.assertEqual([c("manger", "present", p) for p in range(6)],
                         ["mange", "manges", "mange", "mangeons", "mangez", "mangent"])
        self.assertEqual(c("commencer", "present", 3), "commençons")
        self.assertEqual(c("commencer", "imparfait", 2), "commençait")
        self.assertEqual(c("plonger", "imparfait", 5), "plongeaient")
        self.assertEqual((c("acheter", "present", 0), c("acheter", "present", 3)), ("achète", "achetons"))
        self.assertEqual(c("acheter", "futur", 0), "achèterai")
        self.assertEqual((c("appeler", "present", 5), c("appeler", "present", 4)), ("appellent", "appelez"))
        self.assertEqual((c("jeter", "present", 1), c("nettoyer", "present", 2)), ("jettes", "nettoie"))
        self.assertEqual((c("répéter", "present", 0), c("répéter", "present", 3)), ("répète", "répétons"))
        self.assertEqual([c("finir", "present", p) for p in (0, 2, 3, 5)], ["finis", "finit", "finissons", "finissent"])
        self.assertEqual([c("rendre", "present", p) for p in (0, 2, 5)], ["rends", "rend", "rendent"])
        self.assertEqual([c("prendre", "present", p) for p in (2, 3, 5)], ["prend", "prenons", "prennent"])
        self.assertEqual([c("venir", "present", p) for p in (0, 5)], ["viens", "viennent"])
        self.assertEqual(c("comprendre", "present", 5), "comprennent")
        self.assertEqual([c("finir", "subjonctif", p) for p in (0, 3)], ["finisse", "finissions"])
        self.assertEqual([c("être", "subjonctif", p) for p in (1, 2)], ["sois", "soit"])
        self.assertEqual(c("chanter", "subjonctif", 3), "chantions")
        self.assertEqual(c("être", "imparfait", 0), "étais")
        self.assertEqual(c("aller", "futur", 0), "irai")
        self.assertEqual(c("finir", "conditionnel", 4), "finiriez")
        imp = lambda inf, p: fr.imperatif(fr.verb(inf), p)
        self.assertEqual((imp("ranger", 1), imp("finir", 1), imp("prendre", 1), imp("aller", 1)),
                         ("range", "finis", "prends", "va"))
        self.assertEqual((imp("être", 1), imp("avoir", 4), imp("chanter", 3)), ("sois", "ayez", "chantons"))
        self.assertEqual(fr.compound(fr.verb("partir"), "passe_compose", 2, "f"), "est partie")
        self.assertEqual(fr.compound(fr.verb("aller"), "passe_compose", 5, "m"), "sont allés")
        self.assertEqual(fr.compound(fr.verb("finir"), "plus_que_parfait", 0), "avais fini")
        self.assertEqual(fr.compound(fr.verb("arriver"), "futur_anterieur", 3, "f"), "serons arrivées")
        self.assertEqual(fr.with_subject("je", "aime"), "j'aime")
        self.assertEqual(fr.que("elle"), "qu'elle")


@tagged("post_install", "-at_install")
class TestShippedVariety(TransactionCase):

    def test_every_set_is_valid_and_varied(self):
        lines = []
        for set_name in catalog.SETS:
            report = catalog.check_set(set_name, draws=250)
            for r in report:
                for p in r["problems"]:
                    lines.append("%s %s: %s" % (set_name, r["key"], p))
                if not r["meets"] and not r["exception"]:
                    lines.append("%s %s: %d versions, no exception listed" % (set_name, r["key"], r["count"]))
        self.assertFalse(lines, "\n".join(lines[:40]))

    def test_no_predicat(self):
        rng = random.Random("predicat")
        for set_name in catalog.SETS:
            for key, (gen, params) in catalog.patterns(set_name).items():
                for _i in range(40):
                    v = core.realize(gen, params, rng)
                    text = " ".join([v["prompt"], v["hint"]] + [lb for lb, _ok in v["options"]])
                    self.assertNotIn("rédicat", text, key)
            for key, versions in catalog.variants(set_name).items():
                for v in versions:
                    self.assertNotIn("rédicat", v["prompt"] + v["hint"] + str(v["options"]), key)
            for c in catalog.cards(set_name):
                self.assertNotIn("rédicat", c["prompt"] + c["hint"] + str(c["options"]) + c["unit"], c["key"])

    def test_sample_sheet(self):
        out = subprocess.run([sys.executable, "-B", os.path.join(ADDON, "tools", "variant_sample.py"), "-n", "3",
                              "grammar_fr"], capture_output=True, text=True, check=True).stdout
        self.assertIn("## grammar_fr", out)
        self.assertIn("### « a » ou « à »", out)
