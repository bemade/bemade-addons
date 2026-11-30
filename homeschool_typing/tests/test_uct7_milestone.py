# -*- coding: utf-8 -*-
"""UC-T7 — « Alphabet and basic accents mastered ».

Acceptance criteria
-------------------
1. The milestone is reached when every letter a–z and é è à ç ù is unlocked and sure
   (95 % over its last 25 presses, 25 presses at least). Its date (the learner's day)
   is set once and never moves, even if a key slips later.
2. The batch that reaches it says so (``milestone``: the screen celebrates with a
   special build, never with a figure). The parent sees the date on the student form.
3. Not reached while one of those keys is locked or not sure (the comma and the
   apostrophe do not count).
"""
from ..models.keys import KEY_ORDER, MILESTONE_KEYS
from .common import TypingCase, T0, presses


class TestMilestone(TypingCase):

    def all_but(self, missing=None):
        prof = self.profile()
        prof.unlocked_keys = "".join(k for k in KEY_ORDER if k != missing)
        events = []
        for k in prof.unlocked_keys:
            if k not in (missing,):
                events += presses(k, 25)
        return prof, events

    def test_reached_once(self):
        prof, events = self.all_but()
        out = prof._record(events, now=T0)
        self.assertTrue(out["milestone"])
        day = self.student._practice_local_date(T0)
        self.assertEqual(prof.milestone_on, day)
        out = prof._record(presses("a", 25, right=False))
        self.assertFalse(out["milestone"])
        self.assertEqual(prof.milestone_on, day)

    def test_not_with_a_key_locked_or_unsure(self):
        prof, events = self.all_but("ù")
        self.assertFalse(prof._record(events)["milestone"])
        self.assertFalse(prof.milestone_on)
        prof2 = self.profile(self.student_b)
        prof2.unlocked_keys = "".join(KEY_ORDER)
        events = []
        for k in KEY_ORDER:
            events += presses(k, 25 if k != "w" else 20)
        self.assertFalse(prof2._record(events)["milestone"])

    def test_comma_and_apostrophe_do_not_count(self):
        self.assertNotIn(",", MILESTONE_KEYS)
        self.assertNotIn("'", MILESTONE_KEYS)
        prof = self.profile()
        prof.unlocked_keys = "".join(k for k in KEY_ORDER if k != ",")
        events = []
        for k in MILESTONE_KEYS | {" "}:
            events += presses(k, 25)
        self.assertTrue(prof._record(events)["milestone"])
