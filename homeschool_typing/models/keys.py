# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""The typing curriculum: which keys, in which order, and when a key is « sure ».

Pure Python (no ORM) so the rules read in one place. Our own design (home row
first, then French letter frequency, two keys at a time, accuracy-only gate);
no code from other typing tutors."""

# The learner starts with these (the home-row index fingers and the space bar).
INITIAL_KEYS = ("f", "j", " ")
# Then two at a time, in this order (home row, then French frequency with é early,
# the apostrophe once « qu » is there, the accented letters, the comma).
UNLOCK_STEPS = (
    ("d", "k"), ("s", "l"), ("a", "e"), ("i", "r"), ("n", "t"), ("u", "o"), ("c", "m"),
    ("p", "é"), ("g", "h"), ("v", "b"), ("q", "'"), ("x", "y"), ("z", "w"),
    ("è", "à"), ("ç", "ù"), (",",),
)
KEY_ORDER = INITIAL_KEYS + tuple(k for step in UNLOCK_STEPS for k in step)
ALL_KEYS = frozenset(KEY_ORDER)
# « Alphabet + basic accents mastered ».
MILESTONE_KEYS = frozenset("abcdefghijklmnopqrstuvwxyz") | frozenset("éèàçù")

# The unlock gate: every unlocked key at least UNLOCK_ACCURACY over its last
# UNLOCK_WINDOW presses (and at least UNLOCK_WINDOW presses). Speed: never.
UNLOCK_WINDOW = 25
UNLOCK_ACCURACY = 0.95
# A key's label fades on the on-screen keyboard once it is this sure.
FADE_WINDOW = 40
FADE_ACCURACY = 0.95
# Outcomes kept per key (the longest window) and latencies kept for the median.
KEEP_OUTCOMES = max(UNLOCK_WINDOW, FADE_WINDOW)
KEEP_LATENCIES = 40
# A latency over this is a pause, not typing speed (kept out of the median).
LATENCY_OUTLIER_MS = 10000

# Active time: each key event counts the gap since the previous one, capped
# (like practice time: an idle screen does not count).
GAP_CAP_SECONDS = 60

# The accented keys of the layout check, and what each layout does with them.
LAYOUT_CHECK_CHARS = ("é", "è", "à", "ç", "ù")
LAYOUT_CA_FR = "ca_fr"
LAYOUT_CSA = "ca_csa"
LAYOUT_UNKNOWN = "unknown"


def sure(outcomes, window, accuracy):
    """Is a key sure: at least ``window`` presses and the last ``window`` at least
    ``accuracy`` correct? ``outcomes``: a string of « 1 » (right) / « 0 » (miss),
    oldest first."""
    if len(outcomes) < window:
        return False
    last = outcomes[-window:]
    return last.count("1") >= accuracy * window - 1e-9


def next_step(unlocked):
    """The next keys to unlock after ``unlocked`` (a string), () when all are."""
    for step in UNLOCK_STEPS:
        if any(k not in unlocked for k in step):
            return tuple(k for k in step if k not in unlocked)
    return ()


def classify_layout(codes):
    """Which French Canadian layout produced the accented letters.

    ``codes``: ``{char: [KeyboardEvent.code, ...]}`` — the physical keys pressed to
    get each of é è à ç ù (two codes for a dead-key accent: the accent key, then the
    letter). On the CSA layout è, à, ç and ù each have a key of their own; on the
    « Canadien français » layout they are dead-key accents (two keys). é has its own
    key on both. Returns ``ca_csa``, ``ca_fr`` or ``unknown`` (fewer than 3 of the 4
    tell the same story)."""
    direct = composed = 0
    for char in ("è", "à", "ç", "ù"):
        seq = [c for c in (codes or {}).get(char) or [] if c]
        if len(seq) == 1:
            direct += 1
        elif len(seq) >= 2:
            composed += 1
    if direct >= 3:
        return LAYOUT_CSA
    if composed >= 3:
        return LAYOUT_CA_FR
    return LAYOUT_UNKNOWN


def median(values):
    vals = sorted(values)
    if not vals:
        return 0
    mid = len(vals) // 2
    return vals[mid] if len(vals) % 2 else (vals[mid - 1] + vals[mid]) // 2
