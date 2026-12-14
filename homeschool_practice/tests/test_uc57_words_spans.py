# -*- coding: utf-8 -*-
"""UC-57 (task 143) — The groups to tap are the right ones.

Acceptance criteria
-------------------
1. **Sujet, groupe verbe, complément de phrase** (``fr_syntaxe.words``): for one sentence,
   the three groups are contiguous, do not overlap and cover every word: the sujet, the
   groupe verbe (the conjugated verb and its complements) and the complément de phrase. The
   groupe verbe never holds the complément de phrase.
2. **A moved complément de phrase** is found where it is: at the start (first words, closed
   by a comma), in the middle (between two commas, after the subject) and at the end; a
   « quand il pleut » or « Si tu veux » complement whole.
3. **A long subject** (« Le petit chien de Léa », « L'ami d'Olivier ») is complete: it starts
   the sentence, holds its « de / d' » complement, and the next word is the verb.
4. **Two verbs**: in « Léa aime patiner » only « aime » is to tap: one tile, a conjugated
   form of aimer / vouloir / pouvoir / devoir / préférer, the infinitive right after it.
5. The shipped cards (version #1) follow the same rules.
"""
import random
import re

from odoo.tests import TransactionCase, tagged

from odoo.addons.homeschool_practice.generators import catalog, core, fr, fr_grammaire

DRAWS = 150
ROLES = ("sujet", "gv", "cp")


def draw(key, params, seed):
    return core.parse_words(core.realize(key, params, random.Random(seed))["answer"])


def contiguous(idx):
    return bool(idx) and idx == list(range(idx[0], idx[-1] + 1))


@tagged("post_install", "-at_install")
class TestWordsSpans(TransactionCase):

    def test_three_groups_partition(self):
        for pos in ("debut", "milieu", "fin"):
            for what in ("time", "place", "sub", "si"):
                if what in ("sub", "si") and pos != "fin":
                    continue
                for i in range(DRAWS // 3):
                    seed = "uc57/%s/%s/%s" % (pos, what, i)
                    got = {ask: draw("fr_syntaxe.words", "ask=%s cp=%s what=%s" % (ask, pos, what), seed)
                           for ask in ROLES}
                    tiles = got["sujet"]["tiles"]
                    self.assertTrue(all(g["tiles"] == tiles for g in got.values()), "the same sentence")
                    sets = [set(got[a]["want"]) for a in ROLES]
                    for a in ROLES:
                        self.assertTrue(contiguous(got[a]["want"]), (a, tiles, got[a]["want"]))
                    self.assertFalse(sets[0] & sets[1] or sets[0] & sets[2] or sets[1] & sets[2], tiles)
                    self.assertEqual(sets[0] | sets[1] | sets[2], set(range(len(tiles))), tiles)
                    cp, gv, subj = got["cp"]["want"], got["gv"]["want"], got["sujet"]["want"]
                    words = got["cp"]["words"]
                    if what == "si":
                        self.assertEqual(cp[0], 0)
                        self.assertTrue(words[0] in ("Si", "S'"), tiles)
                        self.assertTrue(tiles[cp[-1]].endswith(","), tiles)
                    elif what == "sub":
                        self.assertEqual(cp[-1], len(tiles) - 1)
                        self.assertIn(words[cp[0]], ("quand", "lorsque", "lorsqu'", "dès", "parce"), tiles)
                    elif pos == "debut":
                        self.assertEqual(cp[0], 0, tiles)
                        self.assertTrue(tiles[cp[-1]].endswith(","), tiles)
                        self.assertLess(cp[-1], subj[0])
                    elif pos == "milieu":
                        self.assertEqual(subj[0], 0, tiles)
                        self.assertTrue(tiles[subj[-1]].endswith(","), tiles)
                        self.assertEqual(cp[0], subj[-1] + 1)
                        self.assertTrue(tiles[cp[-1]].endswith(","), tiles)
                        self.assertEqual(gv[0], cp[-1] + 1)
                    else:
                        self.assertEqual(cp[-1], len(tiles) - 1)
                        self.assertEqual(gv[-1] + 1, cp[0], "the groupe verbe stops before the complément de phrase")

    def test_gv_holds_the_object(self):
        """In « Samuel lance le ballon ce matin », the groupe verbe is « lance le ballon »."""
        for i in range(DRAWS):
            got = draw("fr_syntaxe.words", "ask=gv cp=fin trans=1 what=time", "uc57/gv/%s" % i)
            self.assertGreaterEqual(len(got["want"]), 3, ("verb + determiner + noun", got["tiles"]))
            cp = draw("fr_syntaxe.words", "ask=cp cp=fin trans=1 what=time", "uc57/gv/%s" % i)
            self.assertFalse(set(got["want"]) & set(cp["want"]))

    def test_long_subject_complete(self):
        for key, params in (("fr_grammaire.subject_words", "kind=long"), ("fr_syntaxe.words", "ask=sujet subj=gnexp")):
            for i in range(DRAWS):
                got = draw(key, params, "uc57/long/%s/%s" % (key, i))
                subj, words = got["want"], got["words"]
                self.assertEqual(subj[0], 0)
                self.assertTrue(contiguous(subj))
                inside = [w.lower() for w in words[:subj[-1] + 1]]
                self.assertTrue({"de", "d'", "du", "des"} & set(inside), words)
                self.assertNotIn(words[subj[-1]].lower(), ("de", "d'", "du", "des"), "never cut after « de »")
                self.assertGreater(len(words), subj[-1] + 1, "the verb follows")

    def test_two_verbs_only_the_conjugated(self):
        forms = {fr.conjugate(fr.verb(v), "present", p) for v in fr_grammaire.TWO_VERBS for p in range(6)}
        infinitives = set(fr_grammaire.INTRANS)
        for i in range(DRAWS):
            got = draw("fr_grammaire.verb_words", "kind=two", "uc57/two/%s" % i)
            self.assertEqual(len(got["want"]), 1, got["tiles"])
            at = got["want"][0]
            self.assertIn(got["words"][at], forms, got["tiles"])
            self.assertIn(got["words"][at + 1], infinitives, "the infinitive right after it, not tapped")

    def test_conjugated_verb_one_word(self):
        for i in range(DRAWS):
            got = draw("fr_grammaire.verb_words", "kind=plain,cp,futur,pronoun", "uc57/verb/%s" % i)
            self.assertEqual(len(got["want"]), 1, got["tiles"])
            self.assertGreater(got["want"][0], 0, "the subject comes first")

    def test_shipped_cards(self):
        cards = {c["key"]: c for s in ("grammar_fr", "grammar_fr_56") for c in catalog.cards(s)}
        expect = {
            "vb-16": ["aime"], "sj-18": ["Le", "petit", "chien", "de", "Léa"],
            "sj-16": ["le", "facteur"], "sj-17": ["Les", "enfants", "et", "leur", "chien"],
            "spc-17": ["lance", "le", "ballon"], "cp-17": ["ce", "matin"],
            "cp-18": ["S'", "il", "neige"], "spc-18": ["Le", "frère", "de", "Jasmine"],
            "cm-17": ["chat", "oiseau", "arbre"], "cm-18": ["Ma", "ses", "l'"], "cm-19": ["petit", "noir", "rouge"],
        }
        for key, words in expect.items():
            w = core.parse_words(cards[key]["answer"])
            self.assertEqual([w["words"][i] for i in w["want"]], words, key)
            self.assertEqual(cards[key]["mode"], "words", key)
            self.assertFalse(core.check(cards[key]), key)
        self.assertTrue(re.match(r"Touche", cards["vb-15"]["prompt"]))
