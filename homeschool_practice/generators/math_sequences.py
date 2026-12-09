# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of « Les suites de nombres » (task 138): square, triangular and prime numbers
and their sequences.

Ranges (owner decision): the squares up to 144 (1² to 12²), the triangular numbers up to 78
(T1 to T12), the primes up to 50. In those ranges three numbers belong to two families:
1 and 36 (square and triangular) and 3 (prime and triangular).

Every card names its family with ``fam``: ``sq`` (squares), ``tri`` (triangular), ``pr``
(primes) or ``mix`` (all three, the « Tout mélangé » unit). Four kinds:

* ``math_sequences.suite`` (A, choices) — « Cette suite, c'est… » 4 or 5 consecutive
  terms; les nombres carrés / triangulaires / premiers / aucune de ces suites. The « aucune »
  sequences are near-misses (one wrong term, odd numbers, a constant step…), checked
  against the real sequences.
* ``math_sequences.next`` (B, keypad) — 4 terms, then the next one, inside the ranges.
* ``math_sequences.pick`` (A in units 1–2, choices) — « Quel nombre vient ensuite ? » 4
  terms, then the next among 4 numbers. In the squares and triangular units he picks the next
  number; he is not asked to name a family he may not know yet (owner, 2026-12-09). Those
  units have no D card either. The hint is a thread toward the family (« 16 = 4 × 4,
  25 = 5 × 5… et après ? », « On ajoute +4, puis +5… »), on the keypad card too.
* ``math_sequences.which`` (C, choices) — « Lequel est un nombre carré ? »: one member and
  three plausible non-members (near-squares, odd composites…).
* ``math_sequences.nature`` (D, choices) — « Le nombre 25 est… »: carré, triangulaire,
  premier, aucun des trois, carré et triangulaire, premier et triangulaire. The overlaps take
  the combined option; about 3 cards in 10 of the others carry a combined option as a
  distractor, so the combined option is not a tell.

Membership is computed with plain arithmetic (``is_square``…), never read from the lists
it checks. Plain Python, no Odoo.
"""
from math import isqrt

from .core import register

# ----------------------------------------------------------------------------- arithmetic


def is_square(n):
    return n >= 1 and isqrt(n) ** 2 == n


def is_triangular(n):
    """n = k(k + 1)/2 for some k ≥ 1, i.e. 8n + 1 is a perfect square."""
    return n >= 1 and is_square(8 * n + 1)


def is_prime(n):
    return n >= 2 and all(n % d for d in range(2, isqrt(n) + 1))


SQ_MAX, TRI_MAX, PR_MAX = 144, 78, 50
SQUARES = [n for n in range(1, SQ_MAX + 1) if is_square(n)]
TRIANGULAR = [n for n in range(1, TRI_MAX + 1) if is_triangular(n)]
PRIMES = [n for n in range(1, PR_MAX + 1) if is_prime(n)]
MEMBERS = {"sq": SQUARES, "tri": TRIANGULAR, "pr": PRIMES}
TESTS = {"sq": is_square, "tri": is_triangular, "pr": is_prime}
FAMILIES = ("sq", "tri", "pr")
# the numbers in two families inside the ranges: {1: sq+tri, 3: pr+tri, 36: sq+tri}
OVERLAPS = sorted(n for n in set(SQUARES) | set(TRIANGULAR) | set(PRIMES)
                  if sum(n in MEMBERS[f] for f in FAMILIES) > 1)
# « aucun des trois »: up to 144, neither square nor triangular nor prime — at any size, so
# 91 (the 13th triangular number) or 53 (a prime) are never called « aucun »
NONE_NUMBERS = [n for n in range(2, SQ_MAX + 1) if not any(TESTS[f](n) for f in FAMILIES)]

SEQ_LABEL = {"sq": "les nombres carrés", "tri": "les nombres triangulaires", "pr": "les nombres premiers",
             "none": "aucune de ces suites"}
SEQ_OPTIONS = [SEQ_LABEL[k] for k in ("sq", "tri", "pr", "none")]
NAT_LABEL = {"sq": "carré", "tri": "triangulaire", "pr": "premier", "none": "aucun des trois",
             "sq+tri": "carré et triangulaire", "pr+tri": "premier et triangulaire"}
COMBINED = ("sq+tri", "pr+tri")
HINT = {
    "sq": "Carré : n × n.",
    "tri": "Triangulaire : on ajoute 1, 2, 3, 4…",
    "pr": "Premier : essaie de le diviser par 2, 3, 5, 7.",
}
WHICH_NOUN = {"sq": "carré", "tri": "triangulaire", "pr": "premier"}
COMBINED_SHARE = 0.3  # non-overlap « Le nombre … est » cards that carry a combined distractor
OVERLAP_SHARE = 0.15  # « Tout mélangé »: cards about 1, 3 or 36


def nature(n):
    """The answer key of « Le nombre n est… »: ``sq``, ``tri``, ``pr``, ``none``, ``sq+tri`` or
    ``pr+tri`` (from arithmetic, for any n ≥ 1)."""
    fams = [f for f in FAMILIES if TESTS[f](n)]
    if not fams:
        return "none"
    if len(fams) == 1:
        return fams[0]
    return "+".join(sorted(fams, key=lambda f: (f == "tri", f)))  # sq+tri, pr+tri


# the real sequences, far past the ranges, to check a run of terms against
_LONG = {f: [n for n in range(1, 2000) if TESTS[f](n)] for f in FAMILIES}


def runs_of(terms):
    """The families of which ``terms`` are consecutive terms (an empty set: none)."""
    out = set()
    for f in FAMILIES:
        seq = _LONG[f]
        if terms[0] in seq:
            i = seq.index(terms[0])
            if seq[i:i + len(terms)] == list(terms):
                out.add(f)
    return out


def _pick(rng, seq):
    return seq[rng.randrange(len(seq))]


def _fam(rng, p):
    fam = p.get("fam", "mix")
    return _pick(rng, FAMILIES) if fam == "mix" else fam


def _run(rng, fam, length):
    """``length`` consecutive terms of the family inside its range, from any valid start."""
    seq = MEMBERS[fam]
    i = rng.randrange(len(seq) - length + 1)
    return seq[i:i + length]


def _show(terms):
    return ", ".join(str(t) for t in terms)


# ----------------------------------------------------------------------------- near-misses
def _one_wrong(rng, fam, length):
    """A run of the family with one term (not the first) moved by 1 or 2."""
    terms = list(_run(rng, fam, length))
    i = rng.randrange(1, length)
    terms[i] += _pick(rng, (-2, -1, 1, 2))
    return terms


def _odd(rng, length):
    start = _pick(rng, (1, 3, 5, 7, 9, 11, 13))
    return [start + 2 * k for k in range(length)]


def _constant_step(rng, fam, length):
    """Starts like the family, then keeps the same step (6, 10, 14, 18)."""
    a, b = _run(rng, fam, 2)
    return [a + (b - a) * k for k in range(length)]


def _multiples(rng, length):
    step = _pick(rng, (2, 3, 4, 5))
    start = step * rng.randint(1, 4)
    return [start + step * k for k in range(length)]


def _square_shift(rng, length):
    """n × n − 1 or n × n + 1: 3, 8, 15, 24 or 2, 5, 10, 17."""
    d = _pick(rng, (-1, 1))
    seq = SQUARES[1:] if d < 0 else SQUARES  # never 1 − 1 = 0
    i = rng.randrange(len(seq) - length + 1)
    return [t + d for t in seq[i:i + length]]


def _growing_by_two(rng, length):
    """Add 2, then 4, then 6 (1, 3, 7, 13): almost triangular."""
    start = rng.randint(1, 6)
    out = [start]
    for k in range(1, length):
        out.append(out[-1] + 2 * k)
    return out


def _one_before_primes(rng, length):
    """1, 2, 3, 5: 1 is not prime."""
    return [1] + PRIMES[:length - 1]


def _odd_composite_in_primes(rng, length):
    """A run of primes with one term replaced by an odd composite between its neighbours
    (11, 13, 15, 17)."""
    for _try in range(50):
        terms = list(_run(rng, "pr", length))
        i = rng.randrange(1, length)
        lo, hi = terms[i - 1], terms[i + 1] if i + 1 < length else terms[i] + 6
        bad = [n for n in range(lo + 1, hi) if n % 2 and not is_prime(n)]
        if bad:
            terms[i] = _pick(rng, bad)
            return terms
    return [9, 11, 13, 15][:length]


NEAR = {
    "sq": (lambda r, n: _one_wrong(r, "sq", n), _square_shift, _odd,
           lambda r, n: _constant_step(r, "sq", n)),
    "tri": (lambda r, n: _one_wrong(r, "tri", n), lambda r, n: _constant_step(r, "tri", n), _growing_by_two,
            _multiples),
    "pr": (_odd_composite_in_primes, _odd, _one_before_primes, _multiples),
}


def near_miss(rng, fam, length):
    """A sequence that looks like the family's but is none of the three (checked)."""
    for _try in range(100):
        terms = _pick(rng, NEAR[fam])(rng, length)
        if (len(terms) == length and all(0 < t <= SQ_MAX for t in terms)
                and all(a < b for a, b in zip(terms, terms[1:])) and not runs_of(terms)):
            return terms
    raise ValueError("no near-miss for %s" % fam)


# ----------------------------------------------------------------------------- generators
@register("math_sequences.suite")
def suite(rng, p):
    """A: « Cette suite, c'est… » In a family's unit the answer is that family (6 cards in 10)
    or « aucune » (a near-miss of it); in « Tout mélangé », any of the four."""
    length = rng.choice((4, 5))
    if p.get("fam", "mix") == "mix":
        answer = _pick(rng, ("sq", "tri", "pr", "none"))
        near = _pick(rng, FAMILIES)
    else:
        near = p["fam"]
        answer = near if rng.random() < 0.6 else "none"
    terms = _run(rng, answer, length) if answer != "none" else near_miss(rng, near, length)
    return {
        "prompt": "Cette suite, c'est… %s" % _show(terms),
        "options": [(lb, lb == SEQ_LABEL[answer]) for lb in SEQ_OPTIONS],
        "hint": HINT[answer if answer != "none" else near],
    }


def thread(fam, shown):
    """The hint of a « what comes next » card: a thread toward the family, read off the terms
    shown (squares: the last two as n × n; triangular: what is added each time)."""
    if fam == "sq":
        a, b = shown[-2:]
        return "%d = %d × %d, %d = %d × %d… et après ?" % (a, isqrt(a), isqrt(a), b, isqrt(b), isqrt(b))
    if fam == "tri":
        steps = [b - a for a, b in zip(shown, shown[1:])]
        return "On ajoute %s… et ensuite ?" % ", puis ".join("+%d" % d for d in steps)
    return HINT[fam]


def _next_fam(rng, p):
    fam = p.get("fam", "mix")
    if fam == "mix":  # every sequence equally likely
        fam = _pick(rng, [f for f in FAMILIES for _i in range(len(MEMBERS[f]) - 4)])
    return fam


@register("math_sequences.next")
def next_term(rng, p):
    """B: 4 terms, then the next (always inside the range: it may be the last of it)."""
    fam = _next_fam(rng, p)
    terms = _run(rng, fam, 5)
    return {"prompt": "Quel est le prochain terme ? %s, ___" % _show(terms[:4]), "answer": str(terms[4]),
            "hint": thread(fam, terms[:4])}


@register("math_sequences.pick")
def pick_next(rng, p):
    """A in units 1–2: 4 terms, then the next among 4 numbers. The wrong ones are what a
    slip gives: the last step again (16, 25, 36 → 47), or one or two off the right number."""
    fam = _next_fam(rng, p)
    terms = _run(rng, fam, 5)
    shown, right = terms[:4], terms[4]
    same_step = shown[-1] + (shown[-1] - shown[-2])
    near = [right + d for d in (-2, -1, 1, 2)]
    pool = [n for n in near if n > shown[-1] and n != same_step]
    wrongs = [same_step] + rng.sample(pool, 2)
    labels = [str(n) for n in wrongs]
    labels.insert(rng.randrange(4), str(right))
    return {"prompt": "Quel nombre vient ensuite ? %s, ___" % _show(shown),
            "options": [(lb, lb == str(right)) for lb in labels], "hint": thread(fam, shown)}


def _non_members(fam, right):
    """Plausible wrong answers to « Lequel est un nombre … ? », nearest first."""
    if fam == "pr":
        pool = [n for n in range(1, PR_MAX + 1) if n % 2 and not is_prime(n)]  # 1 and the odd composites
    elif fam == "sq":
        root = isqrt(right)
        pool = [right + d for d in (-3, -2, -1, 1, 2, 3)] + [2 * root, root * (root + 1), root * (root - 1)]
    else:
        pool = [right + d for d in (-3, -2, -1, 1, 2, 3)]
    pool = sorted({n for n in pool if 1 <= n <= SQ_MAX and not TESTS[fam](n)}, key=lambda n: (abs(n - right), n))
    return pool


@register("math_sequences.which")
def which(rng, p):
    """C: « Lequel est un nombre carré / triangulaire / premier ? » One member, three
    non-members close to it (1 is never the member: too odd a card)."""
    fam = _fam(rng, p)
    right = _pick(rng, [n for n in MEMBERS[fam] if n > 1])
    near = _non_members(fam, right)[:6]
    wrongs = rng.sample(near, 3)
    labels = [str(n) for n in wrongs]
    labels.insert(rng.randrange(4), str(right))
    return {"prompt": "Lequel est un nombre %s ?" % WHICH_NOUN[fam],
            "options": [(lb, lb == str(right)) for lb in labels], "hint": HINT[fam]}


def _none_near(rng, around, odd=False):
    """An « aucun des trois » number close to ``around`` (``odd``: an odd one, the kind that
    looks prime: 27, 33, 35…)."""
    pool = [n for n in NONE_NUMBERS if n % 2] if odd else NONE_NUMBERS
    near = sorted(pool, key=lambda n: (abs(n - around), n))[:4]
    return _pick(rng, near)


def _number(rng, fam):
    """The number of a « Le nombre … est » card, and its answer key."""
    if fam == "mix":
        r = rng.random()
        if r < OVERLAP_SHARE:
            n = _pick(rng, OVERLAPS)
        elif r < OVERLAP_SHARE + (1 - OVERLAP_SHARE) / 4:
            n = _pick(rng, NONE_NUMBERS)
        else:
            f = _pick(rng, FAMILIES)
            n = _pick(rng, [m for m in MEMBERS[f] if m not in OVERLAPS])
        return n, nature(n)
    # a family's unit: a member (never an overlap: those wait for « Tout mélangé ») or an
    # « aucun » number near one
    members = [m for m in MEMBERS[fam] if m not in OVERLAPS]
    if rng.random() < 0.6:
        n = _pick(rng, members)
    else:
        n = _none_near(rng, _pick(rng, members), odd=fam == "pr")
    return n, nature(n)


def nature_options(rng, answer):
    """Four option keys, the answer among them. When a combined option shows, its two
    families show too (« carré / triangulaire / carré et triangulaire / premier »), whatever
    the answer, and never two combined options: the shape of the list tells nothing."""
    singles = ["sq", "tri", "pr", "none"]
    if answer in COMBINED:
        combo = answer
    elif rng.random() < COMBINED_SHARE:
        combo = _pick(rng, [c for c in COMBINED if answer in c.split("+")] if answer != "none" else COMBINED)
    else:
        return singles
    parts = combo.split("+")
    rest = [s for s in singles if s not in parts]
    if answer in rest:
        fourth = answer
    else:
        fourth = _pick(rng, rest)
    return parts + [combo, fourth]


@register("math_sequences.nature")
def nature_card(rng, p):
    """D: « Le nombre 25 est… »"""
    n, answer = _number(rng, p.get("fam", "mix"))
    keys = nature_options(rng, answer)
    rng.shuffle(keys)
    if answer == "none":
        hint = " ".join(HINT[f] for f in FAMILIES)
    else:
        hint = " ".join(HINT[f] for f in answer.split("+"))
    return {"prompt": "Le nombre %s est…" % n,
            "options": [(NAT_LABEL[k], k == answer) for k in keys], "hint": hint}
