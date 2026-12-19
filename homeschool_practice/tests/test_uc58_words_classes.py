# -*- coding: utf-8 -*-
"""UC-58 (task 143) — Nouns, determiners, adjectives.

Acceptance criteria
-------------------
1. In « Touche tous les noms / déterminants / adjectifs » cards, every word of the class asked
   is to tap and nothing else: the sentence holds 2 or 3 of them.
2. **An elided determiner counts as a determiner** (« l' » in « l'école »).
3. The sentences have no first name, no subject pronoun and no contracted article (« au »,
   « du »: a preposition and a determiner in one word); the class of each word is known by
   construction.
"""
import random

from odoo.tests import TransactionCase, tagged

from odoo.addons.homeschool_practice.generators import core, fr, fr_grammaire

DRAWS = 250
DETS = {w for forms in fr.DETERMINERS.values() for w in forms if w} | {"chaque"}


def draw(target, seed):
    v = core.realize("fr_grammaire.class_words", "target=%s" % target, random.Random(seed))
    return v, core.parse_words(v["answer"])


@tagged("post_install", "-at_install")
class TestWordsClasses(TransactionCase):

    def test_determiners(self):
        elided = 0
        for i in range(DRAWS):
            v, w = draw("det", "uc58/det/%s" % i)
            self.assertEqual(v["prompt"], "Touche tous les déterminants.")
            words = [x.lower() for x in w["words"]]
            asked = {i for i, x in enumerate(words) if x in DETS}
            self.assertEqual(asked, set(w["want"]), w["tiles"])
            self.assertTrue(2 <= len(w["want"]) <= 3, w["tiles"])
            elided += any(words[i].endswith("'") for i in w["want"])
            self.assertFalse({"au", "aux", "du"} & set(words), w["tiles"])
        self.assertGreater(elided, 0, "« l' » is met, and counted")

    def test_nouns(self):
        places = {pl[1] for _who, pls in fr_grammaire.INTRANS.values() for pl in pls}  # « dans la côte »
        nouns = {f for n in fr.nouns() for f in (n.sing, n.plur)} | places | {"soir", "matin", "après-midi", "école",
                                                                               "récréation"}
        for i in range(DRAWS):
            v, w = draw("noun", "uc58/noun/%s" % i)
            self.assertEqual(v["prompt"], "Touche tous les noms.")
            self.assertTrue(2 <= len(w["want"]) <= 3, w["tiles"])
            for i_ in w["want"]:
                self.assertIn(w["words"][i_].lower(), nouns, w["tiles"])
            # every noun group's noun is asked: the word after each determiner (or its adjective) is tapped
            for d, word in enumerate(w["words"]):
                if word.lower() in DETS:
                    self.assertTrue({d + 1, d + 2} & set(w["want"]), (w["tiles"], word))

    def test_adjectives(self):
        adjs = {f for a in fr.adjectives() for f in (a.ms, a.fs, a.mp, a.fp, a.mv)}
        for i in range(DRAWS):
            v, w = draw("adj", "uc58/adj/%s" % i)
            self.assertEqual(v["prompt"], "Touche tous les adjectifs.")
            self.assertTrue(2 <= len(w["want"]) <= 3, w["tiles"])
            for i_ in w["want"]:
                self.assertIn(w["words"][i_], adjs, w["tiles"])
                self.assertNotIn(w["words"][i_].lower(), DETS)

    def test_no_name_no_pronoun(self):
        from odoo.addons.homeschool_practice.generators.fr_grammaire import NAMES
        names = {n for n, _g in NAMES}
        pronouns = {"je", "j'", "tu", "il", "elle", "nous", "vous", "ils", "elles"}
        for target in ("noun", "det", "adj"):
            for i in range(80):
                _v, w = draw(target, "uc58/none/%s/%s" % (target, i))
                self.assertFalse(names & set(w["words"]), w["tiles"])
                self.assertFalse(pronouns & {x.lower() for x in w["words"]}, w["tiles"])
