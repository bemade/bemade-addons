# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Generators of the « Les conversions » cards (task 135): keypad cards, the same rule as
each shipped card with fresh numbers, and the card's hint written for the numbers shown
(« 1 m = 100 cm : 7 × 100. »).

Params: ``big`` / ``small`` (units, e.g. ``big=m small=cm``), ``lo`` / ``hi`` (the number
drawn), ``slo`` / ``shi`` / ``step`` (the small part of a mixed measure).
"""
from .core import register


def group(n):
    """3000 → « 3 000 »: the cards group thousands from 4 digits on (« 1 000 », « 2 000 m »)."""
    s = str(n)
    out = []
    while len(s) > 3:
        out.insert(0, s[-3:])
        s = s[:-3]
    return " ".join([s] + out)


FACTORS = {
    ("km", "m"): 1000, ("m", "cm"): 100, ("cm", "mm"): 10, ("m", "mm"): 1000, ("m", "dm"): 10,
    ("dm", "cm"): 10, ("dm", "mm"): 100, ("kg", "g"): 1000, ("L", "mL"): 1000, ("h", "min"): 60,
    ("min", "s"): 60, ("jour", "h"): 24, ("semaine", "jour"): 7,
}
PLURALS = {"jour": "jours", "semaine": "semaines"}
# fractions of one unit a learner meets: halves, quarters, fifths, eighths, tenths (of 1 000),
# and for an hour (60 min) the ones that give whole minutes
FRACTIONS_1000 = [(1, 2), (1, 4), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5), (1, 8), (3, 8), (5, 8), (7, 8),
                  (1, 10), (3, 10), (7, 10), (9, 10)]
FRACTIONS_60 = [(1, 2), (1, 3), (2, 3), (1, 4), (3, 4), (1, 5), (2, 5), (3, 5), (4, 5), (1, 6), (5, 6),
                (1, 10), (3, 10), (7, 10), (9, 10), (1, 12), (5, 12), (1, 15), (1, 20), (1, 30)]


def _unit(name, n=1):
    """« 1 jour », « 3 jours »: only the day and the week take a plural."""
    return PLURALS.get(name, name) if n != 1 else name


def _blank_unit(name):
    """The unit after « ___ »: plural for the day and the week (« ___ jours »)."""
    return PLURALS.get(name, name)


def _factor(p):
    return FACTORS[(p["big"], p["small"])]


def _draw(rng, p, lo=1, hi=40):
    return rng.randint(int(p.get("lo", lo)), int(p.get("hi", hi)))


@register("math_conversions.down")
def down(rng, p):
    """« 3 m = ___ cm »: to a smaller unit, multiply."""
    big, small, f = p["big"], p["small"], _factor(p)
    n = _draw(rng, p)
    return {
        "prompt": "%s %s = ___ %s" % (group(n), _unit(big, n), _blank_unit(small)),
        "answer": str(n * f),
        "hint": "1 %s = %s %s : %s × %s." % (big, group(f), _unit(small, f), group(n), group(f)),
    }


@register("math_conversions.up")
def up(rng, p):
    """« 300 cm = ___ m »: to a bigger unit, divide."""
    big, small, f = p["big"], p["small"], _factor(p)
    n = _draw(rng, p, 2, 40)
    return {
        "prompt": "%s %s = ___ %s" % (group(n * f), _unit(small, n * f), _blank_unit(big)),
        "answer": str(n),
        "hint": "1 %s = %s %s : %s ÷ %s." % (big, group(f), _unit(small, f), group(n * f), group(f)),
    }


@register("math_conversions.mixed")
def mixed(rng, p):
    """« 2 m 50 cm = ___ cm »: the big part converted, plus the small part."""
    big, small, f = p["big"], p["small"], _factor(p)
    n = _draw(rng, p, 1, 9)
    step = int(p.get("step", 1))
    lo, hi = int(p.get("slo", 1)), int(p.get("shi", f - 1))
    s = rng.randrange(lo + (-lo) % step, hi + 1, step)
    return {
        "prompt": "%s %s %s %s = ___ %s" % (group(n), _unit(big, n), group(s), _unit(small, s), _blank_unit(small)),
        "answer": str(n * f + s),
        "hint": "%s %s = %s %s, plus %s %s." % (group(n), _unit(big, n), group(n * f), _unit(small, n * f),
                                               group(s), _unit(small, s)),
    }


@register("math_conversions.fraction")
def fraction(rng, p):
    """« 3/4 kg = ___ g »: a fraction of one unit."""
    big, small, f = p["big"], p["small"], _factor(p)
    pool = FRACTIONS_60 if f == 60 else FRACTIONS_1000
    num, den = pool[rng.randrange(len(pool))]
    hint = "1 %s = %s %s : %s ÷ %s" % (big, group(f), small, group(f), den)
    hint += ", puis × %s." % num if num > 1 else "."
    return {"prompt": "%s/%s %s = ___ %s" % (num, den, big, small), "answer": str(f // den * num), "hint": hint}
