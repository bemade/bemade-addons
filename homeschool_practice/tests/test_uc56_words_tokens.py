# -*- coding: utf-8 -*-
"""UC-56 (task 143) — Cutting the sentence in tiles.

Acceptance criteria
-------------------
1. **An elided word is its own tile:** « l'école » gives « l' » + « école »; « qu'il », « d'Emma »,
   « J'aime » likewise. « aujourd'hui » stays one word.
2. **Punctuation is never a tile:** it sticks to the word before it (« matin, », « divan. »,
   « vas-tu ? » with its non-breaking space). A sentence never starts with a mark.
3. **The stored answer is canonical:** one bracket around each run of words to tap, single
   spaces, no space after an elided word; re-reading it gives the same tiles and indexes.
4. **The server refuses** a tile the sentence does not have, a tile twice or anything that is
   not indexes: nothing is recorded, the API answers ``error: invalid`` with the same card.
   Nothing tapped is an answer (a wrong one).
5. **A malformed card is refused:** unpaired brackets, nothing to tap, everything to tap,
   fewer than 3 or more than 24 words.
"""
from odoo.exceptions import ValidationError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from odoo.addons.homeschool_practice.generators import core
from odoo.addons.homeschool_practice.models.session import InvalidAnswer

from .common import WORDS_CP, PracticeCase, PracticeHttpCase, words_deck
from .test_uc48_number_line import serve


@tagged("post_install", "-at_install")
class TestWordsTokens(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.wdeck, cls.wunit = words_deck(cls.env)

    def test_elision(self):
        w = core.parse_words("words Léa va à [l'école].")
        self.assertEqual(w["tiles"], ["Léa", "va", "à", "l'", "école."])
        self.assertEqual(w["want"], [3, 4])
        w = core.parse_words("words [J']aime le chocolat [aujourd'hui].")
        self.assertEqual(w["tiles"], ["J'", "aime", "le", "chocolat", "aujourd'hui."])
        self.assertEqual(w["want"], [0, 4])
        w = core.parse_words("words Le chat [d'Emma] dort [parce qu'il pleut].")
        self.assertEqual(w["tiles"], ["Le", "chat", "d'", "Emma", "dort", "parce", "qu'", "il", "pleut."])
        self.assertEqual(w["want"], [2, 3, 5, 6, 7, 8])
        self.assertEqual(core.parse_words(WORDS_CP)["tiles"], ["Le", "soir,", "Noah", "lit", "l'", "album."])
        self.assertEqual(core.parse_words(WORDS_CP)["want"], [2, 4], "an elided word alone can be asked")

    def test_punctuation_sticks(self):
        w = core.parse_words("words [Ce matin], Léa, [sa sœur] et Noah partent .")
        self.assertEqual(w["tiles"], ["Ce", "matin,", "Léa,", "sa", "sœur", "et", "Noah", "partent."])
        self.assertEqual(w["want"], [0, 1, 3, 4])
        w = core.parse_words("words Où [vas-tu] ?")
        self.assertEqual(w["tiles"], ["Où", "vas-tu ?"])
        self.assertIsNone(core.parse_words("words , [Léa] dort."), "a sentence never starts with a mark")

    def test_canonical(self):
        raw = "words  Le soir,   [Noah]  lit [l'] album ."
        canon = core.canonical("words", raw)
        self.assertEqual(canon, "words Le soir, [Noah] lit [l']album.")
        self.assertEqual(core.canonical("words", canon), canon)
        self.assertEqual(core.parse_words(canon), core.parse_words(raw))
        self.assertEqual(core.canonical("words", "words [Le] [petit] chien dort."), "words [Le petit] chien dort.")
        self.assertEqual(core.canonical("words", "words [Le soir,] Léa dort."), "words [Le soir], Léa dort.")
        gen = core.segments_answer([("Ce matin,", True), ("Léa", False), ("mange une pomme.", False)])
        self.assertEqual(core.canonical("words", gen), "words [Ce matin], Léa mange une pomme.")

    def test_valid_given(self):
        a = WORDS_CP  # 6 tiles
        for good in ("2,4", "0", "", "5,0"):
            self.assertTrue(core.valid_given("words", a, good), good)
        for bad in ("6", "2,2", "-1", "a", "2|4", "2;4", "1.5"):
            self.assertFalse(core.valid_given("words", a, bad), bad)

    def test_server_rejects_out_of_range(self):
        self.wunit.action_unlock(self.student)
        s = self.Session._start(self.student, self.wdeck, kind="unit", unit=self.wunit)
        item = serve(s, "w2")
        for bad in ("6", "9", "2,2", "x"):
            with self.subTest(given=bad), self.assertRaises(InvalidAnswer):
                s._answer(item, bad)
        self.assertFalse(s.attempt_ids, "nothing recorded")
        attempt, _ev = s._answer(item, "")
        self.assertFalse(attempt.correct, "nothing tapped: a wrong answer")

    @mute_logger("odoo.sql_db")
    def test_bad_cards_refused(self):
        base = {"unit_id": self.wunit.id, "prompt": "x", "answer_mode": "words"}
        for key, answer in [("b1", "words [Le chien dort."), ("b2", "words Le chien] dort."),
                            ("b3", "words Le chien dort."), ("b4", "words [Le chien dort.]"),
                            ("b5", "words [Le] chien."), ("b6", "words " + " ".join("[mot]" if i == 0 else "mot" for i in range(25))),
                            ("b7", "Le [chien] dort."), ("b8", "line n=8 at=3 0=0 8=1")]:
            with self.subTest(answer=answer), self.assertRaises(ValidationError):
                self.PItem.create(dict(base, key=key, answer=answer))
        w1 = self.wdeck.item_ids.filtered(lambda i: i.key == "w1")
        with self.assertRaises(ValidationError):
            self.env["homeschool.practice.item.variant"].create({"item_id": w1.id, "prompt": "y", "answer": "words a b c"})
        self.env["homeschool.practice.item.variant"].create(
            {"item_id": w1.id, "prompt": "Touche tous les mots du sujet.", "answer": "words [Le chat de Zoé] dort."})


@tagged("post_install", "-at_install")
class TestWordsApiInvalid(PracticeHttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.wdeck, cls.wunit = words_deck(cls.env)
        cls.wunit.action_unlock(cls.student)

    def test_invalid_index(self):
        self.authenticate("hs_learner", "hs_learner")
        res = self.call("/session/start", deck_id=self.wdeck.id, unit_ids=[self.wunit.id])
        session = self.env["homeschool.practice.session"].browse(res["session_id"])
        item = res["item"]
        bad = self.call("/session/answer", session_id=res["session_id"], item_id=item["item_id"],
                        given=str(len(item["words"])))
        self.assertEqual(bad["error"], "invalid")
        self.assertEqual(bad["item"]["item_id"], item["item_id"], "the same card again")
        session.invalidate_recordset()
        self.assertFalse(session.attempt_ids, "nothing recorded")
