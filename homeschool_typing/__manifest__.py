# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
{
    "name": "Homeschool Typing",
    "version": "19.0.1.0.0",
    "category": "Education",
    "summary": "Accuracy-first touch-typing trainer for homeschool learners (laptop, French Canadian keyboards).",
    "description": """
Touch-typing trainer for homeschool learners
============================================
An accuracy-first keyboarding trainer for children learning to type on a
laptop keyboard, designed for anxious learners and attention difficulties.

* Keys unlock two at a time once every known key is typed accurately —
  speed is recorded for the parent but never shown to the child and never
  gates progress.
* No clock, no countdown, no error counter: a wrong key types nothing and
  the right key glows on an on-screen keyboard that fades as keys are learned.
* Words place blocks in a build; finished builds go to the child's gallery.
* Supports the French Canadian keyboard layouts (detected on first use).
* Parents see per-key accuracy, speed trends and minutes per day.

Progression
-----------
The learner starts on the home row (``f j`` and the space bar), then gets
``d k``, ``s l``, ``a e`` and the other letters by French frequency (``é``
early), the apostrophe, then ``è à ç ù`` and the comma. The next two keys
unlock when every unlocked key is typed correctly at least 95 % of the time
over its last 25 presses (25 presses at least). Speed never gates anything.
Only unlocked characters appear in the text: letter groups at first, then
words and short phrases from a hand-written French list (five themes), with
the newest and least sure keys drawn more often. « Alphabet and basic accents
mastered » (every letter a–z and é è à ç ù unlocked and sure) is dated for
the parent; the learner gets a special build.

The learner's screen
--------------------
A full-screen page of the homeschool portal app (« Clavier »), for a laptop
or desktop keyboard (a touch-only device is told to use the computer). The
first time, a short keyboard check (« appuie sur é, è, à, ç, ù ») picks the
keyboard drawing (« Canadien français » or « Canadien français – CSA »);
grading never depends on it, it uses the typed character (dead-key accents
count as one press). The on-screen keyboard lights the next key and its
finger; a key's label fades once it is sure (95 % over 40 presses) and « ? »
or holding Tab shows every label again for one word. Each word typed places
one block; the session ends when the build is finished or when the learner
presses « J'arrête ». The end screen shows the day's total minutes at the
keyboard, never a time, speed, score or error count inside a session.

For the parent
--------------
A « Typing » tab on the student form: the keyboard drawing (with a reset),
the keys unlocked, per-key accuracy and median latency, words per minute by
week, minutes per day (gaps over 60 s are capped, like practice time), the
milestone date and the builds.

Multi-learner
-------------
Every record belongs to a learner (``homeschool.student``) and to the
learner's family (company). Learners reach their data only through the
typing API (no speed figure ever leaves it); timings are visible to
educators (managers, and resource users attached to the learner) only.
""",
    "author": "Bemade Inc.",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "depends": ["homeschool_practice"],
    "data": [
        "security/ir.model.access.csv",
        "security/typing_rules.xml",
        "data/typing_data.xml",
        "views/typing_views.xml",
        "views/typing_templates.xml",
    ],
    "installable": True,
    "application": False,
}
