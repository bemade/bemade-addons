# -*- coding: utf-8 -*-
"""UC-T2 — What he types: only unlocked characters.

Acceptance criteria
-------------------
1. Every line served contains only unlocked characters (letters, apostrophe, comma and
   the space between words), whatever the stage.
2. Early on (fewer than ``MIN_WORDS`` words of the list fit the unlocked keys), the line
   is letter groups of the unlocked letters (« fff jjj fj jf »), with the real words
   that fit mixed in; the newest keys are in most groups.
3. Later the line is words and short phrases from the list (hand-written, French, about
   600 entries in five themes), several themes in a line rather than one, and the words
   with the newest or least sure keys come more often.
4. A word's ``letters`` are its distinct characters (the space excluded); the seeded
   list has at least 500 entries, in every theme, with no dead-key accent (ê â î ô û ë ï)
   and nothing outside the keys of the curriculum.
"""
import random

from ..models.keys import ALL_KEYS, KEY_ORDER
from .common import TypingCase, presses


class TestWordPick(TypingCase):

    def lines(self, prof, n=30, seed=7):
        rng = random.Random(seed)
        return [prof._next_line(rng=rng) for _ in range(n)]

    def assert_only(self, lines, keys):
        for line in lines:
            self.assertTrue(line)
            for item in line:
                self.assertTrue(set(item) <= set(keys), "%r outside %r" % (item, keys))

    def test_only_unlocked_at_every_stage(self):
        prof = self.profile()
        for stop in (2, 4, 8, 12, 20, 26, len(KEY_ORDER) - 1):
            prof.unlocked_keys = "".join(KEY_ORDER[:stop + 1])
            self.assert_only(self.lines(prof, n=10), prof.unlocked_keys)

    def test_early_letter_groups(self):
        prof = self.profile()
        lines = self.lines(prof)
        self.assert_only(lines, "fj")
        items = [i for line in lines for i in line]
        self.assertIn("ff", " ".join(items))
        self.assertTrue(any("f" in i and "j" in i for i in items), "mixed groups too (fj, jf)")
        prof.unlocked_keys = "fj dk"
        items = [i for line in self.lines(prof) for i in line]
        newest = [i for i in items if "d" in i or "k" in i]
        self.assertGreater(len(newest), len(items) / 2, "the newest keys in most groups")

    def test_words_later_with_theme_mix(self):
        prof = self.unlock_all_until("é")
        lines = self.lines(prof)
        words = set(self.Word.search([]).mapped("text"))
        served = [i for line in lines for i in line]
        self.assertGreater(sum(1 for i in served if i in words), len(served) * 0.8)
        mixed = 0
        for line in lines:
            themes = set(self.Word.search([("text", "in", line)]).mapped("theme"))
            mixed += len(themes) > 1
        self.assertGreater(mixed, len(lines) * 0.6)

    def test_weak_and_new_keys_come_more_often(self):
        prof = self.unlock_all_until("é")
        sure = [k for k in prof.unlocked_keys if k != "p"]
        events = []
        for k in sure:
            events += presses(k, 25)
        events += presses("p", 10) + presses("p", 5, right=False)
        self.assertEqual(prof._record(events)["new_keys"], [])
        rng = random.Random(3)
        served = [i for _ in range(60) for i in prof._next_line(rng=rng)]
        with_p = sum(1 for i in served if "p" in i)
        candidates = self.Word.search([])._fitting(prof.unlocked_keys)
        base = sum(1 for w in candidates if "p" in w.text) / len(candidates)
        self.assertGreater(with_p / len(served), base * 1.5, "« p » (weak) is drawn more than its share")

    def test_letters_and_seed(self):
        w = self.Word.create({"text": "l'eau douce", "theme": "everyday"})
        self.assertEqual(w.letters, "'acdelou")
        seeded = self.Word.search([])
        self.assertGreaterEqual(len(seeded), 500)
        self.assertEqual(set(seeded.mapped("theme")), {"blocks", "bricks", "printing", "dragons", "everyday"})
        for word in seeded:
            self.assertTrue(set(word.text) <= ALL_KEYS, word.text)
