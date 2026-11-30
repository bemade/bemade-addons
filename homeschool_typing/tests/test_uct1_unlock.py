# -*- coding: utf-8 -*-
"""UC-T1 — Keys unlock two at a time, on accuracy only.

Acceptance criteria
-------------------
1. A new learner starts with ``f``, ``j`` and the space bar; the next keys come in the
   order of ``keys.UNLOCK_STEPS`` (``d k``, ``s l``, ``a e``, ``i r``…), two at a time.
2. The next step unlocks when **every** unlocked key is at least 95 % right over its
   last 25 presses, with at least 25 presses each. One key short of that (too few
   presses, or 2 misses in its last 25) keeps the step locked.
3. Speed has no effect: slow but accurate typing unlocks (latency 5 s a key); fast but
   sloppy typing (100 ms a key, 1 in 5 wrong) does not.
4. A miss counts against the expected key (not the key typed); the window slides, so
   a key recovers once its old misses fall out of the last 25.
5. At most one step per recorded batch (the new keys then need their own 25 presses);
   ``_record`` returns the keys it just unlocked. Nothing unlocks after the last step.
"""
from ..models.keys import INITIAL_KEYS, KEY_ORDER, UNLOCK_STEPS
from .common import TypingCase, presses


class TestUnlock(TypingCase):

    def test_starts_on_the_home_row(self):
        prof = self.profile()
        self.assertEqual(prof.unlocked_keys, "".join(INITIAL_KEYS))
        self.assertEqual(UNLOCK_STEPS[0], ("d", "k"))
        self.assertEqual(UNLOCK_STEPS[1], ("s", "l"))
        self.assertEqual(KEY_ORDER[:5], ("f", "j", " ", "d", "k"))

    def test_every_key_sure_unlocks_two(self):
        prof = self.profile()
        out = self.make_sure(prof)
        self.assertEqual(out["new_keys"], ["d", "k"])
        self.assertEqual(prof.unlocked_keys, "fj dk")
        # the new keys need their own 25 presses: nothing more yet
        out = self.make_sure(prof, keys="fj ")
        self.assertEqual(out["new_keys"], [])
        out = self.make_sure(prof, keys="dk")
        self.assertEqual(out["new_keys"], ["s", "l"])

    def test_one_key_short_keeps_it_locked(self):
        prof = self.profile()
        out = prof._record(presses("f", 25) + presses("j", 25) + presses(" ", 24))
        self.assertEqual(out["new_keys"], [], "24 presses on space: not enough")
        prof2 = self.profile(self.student_b)
        events = presses("f", 23) + presses("f", 2, right=False) + presses("j", 25) + presses(" ", 25)
        self.assertEqual(prof2._record(events)["new_keys"], [], "23 / 25 on f is 92 %")
        events = presses("f", 1, right=False) + presses("f", 24)
        self.assertEqual(prof2._record(events)["new_keys"], ["d", "k"], "24 / 25 (96 %) once the old misses slide out")

    def test_slow_and_accurate_unlocks(self):
        prof = self.profile()
        self.assertEqual(self.make_sure(prof, ms=5000)["new_keys"], ["d", "k"])

    def test_fast_and_sloppy_does_not(self):
        prof = self.profile()
        events = []
        for k in "fj ":
            for i in range(50):
                events += presses(k, 1, right=(i % 5 != 0), ms=100)
        self.assertEqual(prof._record(events)["new_keys"], [])
        self.assertEqual(prof.unlocked_keys, "fj ")

    def test_miss_counts_on_expected_key(self):
        prof = self.profile()
        prof._record([{"e": "f", "t": "j", "c": "KeyJ", "ms": 300}])
        f = prof._stat("f")
        self.assertEqual((f.presses, f.correct), (1, 0))
        self.assertFalse(prof._stat("j", create=False))

    def test_one_step_per_batch_and_the_end(self):
        prof = self.profile()
        events = []
        for k in KEY_ORDER[:9]:
            events += presses(k, 25)
        prof.unlocked_keys = "".join(KEY_ORDER[:9])  # « fj dksl a e » … sure already
        out = prof._record(events)
        self.assertEqual(len(out["new_keys"]), 2)
        prof.unlocked_keys = "".join(KEY_ORDER)
        events = []
        for k in KEY_ORDER:
            events += presses(k, 25)
        self.assertEqual(prof._record(events)["new_keys"], [])
