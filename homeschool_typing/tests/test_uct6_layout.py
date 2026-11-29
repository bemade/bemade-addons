# -*- coding: utf-8 -*-
"""UC-T6 — The keyboard check (first run).

Acceptance criteria
-------------------
1. A new profile's layout is « unknown »: the screen asks for é, è, à, ç, ù once and
   sends the physical keys (``KeyboardEvent.code``) pressed for each.
2. è, à, ç, ù on keys of their own → « Canadien français – CSA » (``ca_csa``); as
   dead-key accents (two keys each) → « Canadien français » (``ca_fr``); a mix where
   fewer than 3 of the 4 agree, or nothing → « unknown » (the screen goes on with the
   « Canadien français » drawing — ``/start`` with ``checked`` — and asks again on the
   next visit).
3. The codes seen are kept on the profile, so the drawing can put each accent where
   this keyboard has it. Grading never depends on the layout.
4. A parent resets the check from the student form (« Redo the keyboard check »):
   layout back to unknown, codes cleared, nothing else touched (keys, stats, builds).
"""
from ..models.keys import classify_layout
from .common import TypingCase, presses

CSA = {"é": ["Slash"], "è": ["Quote"], "à": ["Backslash"], "ç": ["BracketRight"], "ù": ["IntlBackslash"]}
CA_FR = {"é": ["Slash"], "è": ["Quote", "KeyE"], "à": ["Quote", "KeyA"], "ç": ["BracketRight", "KeyC"],
         "ù": ["Quote", "KeyU"]}


class TestLayout(TypingCase):

    def test_classify(self):
        self.assertEqual(classify_layout(CSA), "ca_csa")
        self.assertEqual(classify_layout(dict(CSA, ù=["Backquote"])), "ca_csa", "Mac ISO quirk: still one key")
        self.assertEqual(classify_layout(CA_FR), "ca_fr")
        self.assertEqual(classify_layout({"è": ["Quote"], "à": ["Quote", "KeyA"]}), "unknown")
        self.assertEqual(classify_layout({}), "unknown")
        self.assertEqual(classify_layout(None), "unknown")

    def test_profile_stores_and_resets(self):
        prof = self.profile()
        self.assertEqual(prof.layout, "unknown")
        self.assertTrue(prof._needs_layout_check())
        prof._set_layout(CSA)
        self.assertEqual(prof.layout, "ca_csa")
        self.assertFalse(prof._needs_layout_check())
        self.assertEqual(prof._layout_codes()["à"], ["Backslash"])
        prof._record(presses("f", 3))
        self.student.action_typing_reset_layout()
        self.assertEqual(prof.layout, "unknown")
        self.assertEqual(prof._layout_codes(), {})
        self.assertEqual(prof._stat("f").presses, 3)

    def test_junk_codes(self):
        prof = self.profile()
        prof._set_layout({"è": ["Quote" * 50], "<script>": ["x"], "à": "Backslash"})
        self.assertEqual(prof.layout, "unknown")
        self.assertNotIn("<script>", prof._layout_codes())
        self.assertTrue(all(len(c) <= 24 for codes in prof._layout_codes().values() for c in codes))

    def test_grading_ignores_layout(self):
        a, b = self.profile(), self.profile(self.student_b)
        a._set_layout(CSA)
        b._set_layout(CA_FR)
        for prof in (a, b):
            prof._record([{"e": "f", "t": "f", "c": "KeyF", "ms": 300}, {"e": "j", "t": "j", "c": "", "ms": 300}])
        self.assertEqual((a._stat("f").correct, a._stat("j").correct), (1, 1))
        self.assertEqual((b._stat("f").correct, b._stat("j").correct), (1, 1))
