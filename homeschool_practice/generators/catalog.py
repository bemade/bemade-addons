# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""What makes each shipped card vary (task 135), read from ``data/variety/``:

* ``<set>.csv`` (or parts ``<set>.<part>.csv``) — ``key;generator;params``: the card's pattern is drawn by a generator;
* ``<set>_variants.csv`` — ``key;prompt;options;hint;answer;figure``: authored versions of
  a card (same syntax as the card files: options ``a|*à``, ``answer`` for a keypad card);
* ``<set>_exceptions.csv`` — ``key;reason``: cards left with fewer versions, and why.

``<set>`` is a card file's name without ``_cards.csv`` (``grammar_fr_56``). Used by the
module's loader, by ``tools/variety_check.py`` and by ``tools/variant_sample.py``. Plain
Python, no Odoo.
"""
import csv
import os
import random
import re
import statistics

from . import core

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
VARIETY = os.path.join(DATA, "variety")
SETS = ("grammar_fr", "grammar_fr_56", "english_grammar", "math_conversions", "math_fractions", "math_geometry",
        "math_sequences")
DRAWS = 400
TARGET_GENERATED = 30
TARGET_AUTHORED = 10
# ordering / matching cards (task 137): at least 4 × a round's size (10) of distinct versions
TARGET_TILES = 40
# number line and shading cards (task 142): at least 10 distinct versions (a line has few ticks)
TARGET_DRAW = 10
# « tap the words » cards (task 143): at least 10 distinct sentences
TARGET_WORDS = 10


def _rows(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=";"))


def parse_options(text):
    return [(o.lstrip("*"), o.startswith("*")) for o in text.split("|")] if text else []


def _version(row):
    answer = (row.get("answer") or "").strip()
    opts = parse_options(row.get("options") or "")
    return {
        "prompt": row["prompt"], "options": opts,
        "answer": next((lb for lb, ok in opts if ok), "") if opts else answer,
        "hint": row.get("hint") or "", "figure": (row.get("figure") or "").strip(),
    }


def cards(set_name):
    """The shipped cards of a set, in file order, each a version dict plus ``unit``, ``key``
    and ``mode`` (keypad / choices / order / match)."""
    out = []
    for row in _rows(os.path.join(DATA, "%s_cards.csv" % set_name)):
        v = _version(row)
        v.update(unit=row["unit"], key=row["key"], mode=core.mode_of(v))
        out.append(v)
    return out


def _files(set_name, kind=""):
    """``<set>.csv`` and its parts ``<set>.<part>.csv`` (``kind``: ``""``, ``_variants`` or
    ``_exceptions``), sorted: a set's content may be split by unit group."""
    if not os.path.isdir(VARIETY):
        return []
    pat = re.compile(r"^%s(?:\.[a-z0-9]+)?%s\.csv$" % (re.escape(set_name), kind))
    return [os.path.join(VARIETY, f) for f in sorted(os.listdir(VARIETY)) if pat.match(f)]


def _all_rows(set_name, kind=""):
    return [r for path in _files(set_name, kind) for r in _rows(path)]


def patterns(set_name):
    return {r["key"]: (r["generator"], r.get("params") or "")
            for r in _all_rows(set_name) if r.get("generator")}


def variants(set_name):
    out = {}
    for row in _all_rows(set_name, "_variants"):
        out.setdefault(row["key"], []).append(_version(row))
    return out


def exceptions(set_name):
    return {r["key"]: r["reason"] for r in _all_rows(set_name, "_exceptions")}


def same_set_units(card_list):
    """Units whose cards all offer the same options (« a » ou « à »): their versions must
    offer that set too (the screen keeps its written order)."""
    sets = {}
    for c in card_list:
        if c["options"]:  # a board card (tiles, drawing, words) has no options: it does not count
            sets.setdefault(c["unit"], set()).add(frozenset(lb for lb, _ok in c["options"]))
    return {u: next(iter(s)) for u, s in sets.items() if len(s) == 1 and next(iter(s))}


def check_set(set_name, draws=DRAWS):
    """Every card of the set: its versions, their count, the problems found. Returns a list
    of dicts (key, unit, mode, source, count, problems, exception)."""
    pats, vars_, excs = patterns(set_name), variants(set_name), exceptions(set_name)
    card_list = cards(set_name)
    fixed = same_set_units(card_list)
    known = {c["key"] for c in card_list}
    report = []
    for c in card_list:
        problems, keys = [], {core.version_key(_norm(c))}
        source = []
        if vars_.get(c["key"]):
            source.append("authored")
        for v in vars_.get(c["key"], []):
            problems += ["variant %r: %s" % (v["prompt"], p) for p in core.check(v)]
            if core.mode_of(v) != c["mode"]:
                problems.append("variant %r: answer mode differs from the card" % v["prompt"])
            keys.add(core.version_key(_norm(v)))
        authored = len(keys)
        gen = pats.get(c["key"])
        generated = 0
        if gen:
            source.append("generated")
            rng = random.Random("check/%s" % c["key"])
            gkeys = set()
            for _i in range(draws):
                try:
                    v = core.realize(gen[0], gen[1], rng)
                except Exception as e:  # noqa: BLE001 — report every broken draw
                    problems.append("generator %s %s: %s" % (gen[0], gen[1], e))
                    break
                if v["mode"] != c["mode"]:
                    problems.append("generator %s: answer mode differs from the card" % gen[0])
                    break
                if c["unit"] in fixed and c["mode"] == "choices" and frozenset(lb for lb, _ok in v["options"]) != fixed[c["unit"]]:
                    problems.append("generator %s: options %r, the unit's cards all offer %r"
                                    % (gen[0], [lb for lb, _ok in v["options"]], sorted(fixed[c["unit"]])))
                    break
                gkeys.add(core.version_key(v))
            generated = len(gkeys)
            keys |= gkeys
        if c["mode"] in core.DRAW_MODES:
            problems += ["card: %s" % p for p in core.check(c)]
            meets = len(keys) >= TARGET_DRAW
        elif c["mode"] in core.WORD_MODES:
            problems += ["card: %s" % p for p in core.check(c)]
            meets = len(keys) >= TARGET_WORDS
        elif c["mode"] in core.TILE_MODES:
            problems += ["card: %s" % p for p in core.check(c)]
            meets = generated >= TARGET_TILES
        else:
            meets = generated >= TARGET_GENERATED or authored >= TARGET_AUTHORED
        report.append({
            "key": c["key"], "unit": c["unit"], "mode": c["mode"], "source": "+".join(source) or "original",
            "count": len(keys), "authored": authored, "generated": generated, "problems": problems,
            "exception": excs.get(c["key"], ""),
            "meets": meets,
        })
    for key in set(pats) | set(vars_):
        if key not in known:
            report.append({"key": key, "unit": "?", "mode": "?", "source": "?", "count": 0, "authored": 0,
                           "generated": 0, "problems": ["no card has this key"], "exception": "", "meets": False})
    return report


def _norm(v):
    return {"prompt": core.nbsp(v["prompt"]), "answer": core.canonical(core.mode_of(v), v["answer"]),
            "options": [(core.nbsp(lb), ok) for lb, ok in v.get("options") or []], "figure": v.get("figure") or ""}


def unit_summary(report):
    """Per unit: cards, versions (min / median), cards under target (and how many of them
    are listed exceptions)."""
    units = {}
    for r in report:
        units.setdefault(r["unit"], []).append(r)
    out = []
    for unit, rows in units.items():
        counts = [r["count"] for r in rows]
        out.append({
            "unit": unit, "cards": len(rows), "min": min(counts), "median": int(statistics.median(counts)),
            "under": sum(1 for r in rows if not r["meets"]),
            "excused": sum(1 for r in rows if not r["meets"] and r["exception"]),
        })
    return out


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
