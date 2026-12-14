# -*- coding: utf-8 -*-
"""UC-55 (task 143) — « Tap the words »: right is exactly the group.

Acceptance criteria
-------------------
1. **A new answer mode, ``words``.** The answer is the sentence with the words to tap in
   brackets: ``words [Le petit chien de Léa] dort sur le divan.``. The learner sends the
   indexes of the tiles he tapped (``0,1,2,3,4``), in any order.
2. **Exact set.** Tapping exactly the expected tiles is right. A missing word or an extra
   word is a PARTIAL answer: a miss (mastery as for any miss), ``parts_right`` lists the tiles
   tapped that belong to the group, the learner fixes it on the spot (« Montre-moi » allowed,
   never scored) and the card does NOT come back in the round. A card with no right tile
   comes back like any miss.
3. **API.** The payload carries ``words`` (the tiles as shown) and ``want`` (the indexes of
   the group), the « Comment jouer » ``tip`` once per learner; no timing key ever. A miss
   returns ``parts_right``; ``/session/correct`` takes the fixed set.
4. **Screen.** The script has a word board (tap to light, tap again to clear, « Vérifier »,
   « Montre-moi », the silent ``/session/correct``), no timer; tiles are ≥ 44 px.

Fixtures are synthetic.
"""
from odoo.tests import tagged

from odoo.addons.homeschool_practice.controllers.api import FORBIDDEN_KEYS
from odoo.addons.homeschool_practice.generators import core

from .common import WORDS_SUBJ, WORDS_VERB, PracticeCase, PracticeHttpCase, words_deck
from .test_uc48_number_line import serve


def right_given(item):
    """The right answer, as the word board would send it (any mode of a synthetic deck)."""
    if item["answer_mode"] == "words":
        return ",".join(str(i) for i in item["want"])
    return item["answer"]


@tagged("post_install", "-at_install")
class TestWordsGrading(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.wdeck, cls.wunit = words_deck(cls.env)
        cls.w1 = cls.wdeck.item_ids.filtered(lambda i: i.key == "w1")
        cls.w3 = cls.wdeck.item_ids.filtered(lambda i: i.key == "w3")

    def test_answer_format(self):
        self.assertEqual(core.mode_of({"answer": WORDS_SUBJ}), "words")
        self.assertEqual(self.w1.answer_mode, "words")
        w = core.parse_words(WORDS_SUBJ)
        self.assertEqual(w["tiles"], ["Le", "petit", "chien", "de", "Léa", "dort", "sur", "le", "divan."])
        self.assertEqual(w["want"], [0, 1, 2, 3, 4])

    def test_exact_set_only(self):
        for given in ("0,1,2,3,4", "4,3,2,1,0", " 0,1,2,3,4 "):
            self.assertTrue(self.w1._is_correct(given), given)
        for given in ("0,1,2", "0,1,2,3", "0,1,2,3,4,5", "1,2,3,4", "5", ""):
            self.assertFalse(self.w1._is_correct(given), given)
        self.assertEqual(self.w1._parts_right(WORDS_SUBJ, "0,1,2"), [0, 1, 2], "a word missing")
        self.assertEqual(self.w1._parts_right(WORDS_SUBJ, "0,1,2,3,4,5"), [0, 1, 2, 3, 4], "a word too many")
        self.assertEqual(self.w1._parts_right(WORDS_SUBJ, "5,6"), [])
        self.assertTrue(self.w3._is_correct("1"))
        self.assertFalse(self.w3._is_correct("1,2"), "the infinitive is not the conjugated verb")


@tagged("post_install", "-at_install")
class TestWordsSession(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.wdeck, cls.wunit = words_deck(cls.env)

    def setUp(self):
        super().setUp()
        self.wunit.action_unlock(self.student)
        self.s = self.Session._start(self.student, self.wdeck, kind="unit", unit=self.wunit)

    def test_right_set_counts(self):
        item = serve(self.s, "w1")
        attempt, events = self.s._answer(item, "4,0,1,2,3")
        self.assertTrue(attempt.correct)
        self.assertTrue(events["correct"])

    def check_partial(self, given, right_parts):
        item = serve(self.s, "w1")
        attempt, _ev = self.s._answer(item, given)
        self.assertFalse(attempt.correct)
        self.assertEqual(attempt.parts_right, right_parts)
        self.assertEqual(self.mastery(item).miss_count, 1, "a miss for mastery")
        self.assertNotIn(item.id, self.s._queue()[self.s.position:], "a partial card does not come back")
        right, parts = self.s._correct(attempt, "0,1,2")
        self.assertFalse(right)
        right, parts = self.s._correct(attempt, "0,1,2,3,4", correction_ms=1200, shown=True)
        self.assertTrue(right)
        self.assertEqual(parts, [0, 1, 2, 3, 4])
        self.assertTrue(attempt.corrected)
        self.assertTrue(attempt.correction_shown)
        self.assertNotIn(item.id, self.s._queue()[self.s.position:], "still not back after the fix")

    def test_missing_word_is_partial(self):
        self.check_partial("0,1,2", "0,1,2")

    def test_extra_word_is_partial(self):
        self.check_partial("0,1,2,3,4,5", "0,1,2,3,4")

    def test_nothing_right_comes_back(self):
        item = serve(self.s, "w1")
        attempt, _ev = self.s._answer(item, "5,6")
        self.assertFalse(attempt.correct)
        self.assertFalse(attempt.parts_right)
        self.assertIn(item.id, self.s._queue()[self.s.position:], "no right word: back like any miss")


@tagged("post_install", "-at_install")
class TestWordsApi(PracticeHttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.wdeck, cls.wunit = words_deck(cls.env)
        cls.wunit.action_unlock(cls.student)

    def test_payload_partial_and_correct(self):
        self.authenticate("hs_learner", "hs_learner")
        res = self.call("/session/start", deck_id=self.wdeck.id, unit_ids=[self.wunit.id])
        item = res["item"]
        self.assertEqual(item["answer_mode"], "words")
        self.assertFalse(set(item) & FORBIDDEN_KEYS)
        parsed = core.parse_words(item["answer"])
        self.assertEqual(item["words"], parsed["tiles"])
        self.assertEqual(item["want"], parsed["want"])
        self.assertIs(item["tip"], True, "« Comment jouer » the first time")
        want = item["want"]
        partial = ",".join(str(i) for i in want[:-1]) if len(want) > 1 else \
            ",".join(str(i) for i in want + [next(i for i in range(len(item["words"])) if i not in want)])
        out = self.call("/session/answer", session_id=res["session_id"], item_id=item["item_id"], given=partial)
        self.assertFalse(out["correct"])
        self.assertTrue(out["parts_right"])
        self.assertTrue(set(out["parts_right"]) <= set(want))
        self.assertEqual(out["expected"], item["answer"])
        self.assertFalse(set(out) & FORBIDDEN_KEYS)
        fix = self.call("/session/correct", session_id=res["session_id"], item_id=item["item_id"],
                        given=right_given(item), correction_ms=900, shown=True)
        self.assertTrue(fix["correct"])
        nxt = out["next"]
        self.assertNotEqual(nxt["item_id"], item["item_id"])
        self.assertIs(nxt["tip"], False, "the tip shows once per learner and card type")

    def test_script_and_style(self):
        js = self.url_open("/homeschool_practice/static/src/js/practice.js").text
        board = js[js.index("function wordBoard("):js.index("// --- end of the word board")]
        for word in ('"pointerdown"', "data-word", "aria-pressed", "L.verify", "L.show_me", "L.fix_words",
                     '"/session/correct"', "sameWords("):
            self.assertIn(word, board, word)
        for word in ("setInterval", "countdown", "seconds"):
            self.assertNotIn(word, board, word)
        self.assertIn('item.answer_mode === "words"', js)
        css = self.url_open("/homeschool_practice/static/src/css/practice.css").text
        self.assertRegex(css, r"\.hp-sentence\s*\{[^}]*flex-wrap:\s*wrap")
        self.assertRegex(css, r"\.hp-word\s*\{[^}]*min-height:\s*72px")
        self.assertIn(".hp-word.is-on", css)
        self.assertIn(".hp-word.is-right", css)
        self.assertIn(".hp-word.is-wrong", css)
        self.assertIn('[".hp-word", 48]', js, "fit() never shrinks a word tile under 48 px")
