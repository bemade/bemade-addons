#!/usr/bin/env python3
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""The proofreading sheet of the practice-card versions (task 135), without Odoo.

    python3 tools/variant_sample.py [-n 20] [--seed S] [-o sheet.md] [set ...]

For every card that varies (a generator and/or authored versions; the times tables never
do), ``n`` random versions: the prompt, the choices (the right one in bold) or the keypad
answer (ordering cards: the tiles in their right order; matching cards: the pairs). Markdown, one section per set and unit, so a reader skims it for French or English
that reads wrong."""
import argparse
import os
import random
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import generators  # noqa: E402,F401
from generators import catalog, core  # noqa: E402


def fmt(v):
    mode = core.mode_of(v)
    if v["options"]:
        ans = " · ".join("**%s**" % lb if ok else lb for lb, ok in v["options"])
    elif mode == "order":  # task 137: the tiles in their right order
        ans = "→ **%s**" % " · ".join(core.parse_order(v["answer"]))
    elif mode == "match":  # task 137: the pairs
        ans = "→ " + " · ".join("**%s ↔ %s**" % pair for pair in core.parse_pairs(v["answer"]))
    else:
        ans = "→ **%s**" % v["answer"]
    fig = " `[%s]`" % v["figure"] if v.get("figure") else ""
    return "%s — %s%s" % (v["prompt"].replace(" ", " "), ans.replace(" ", " "), fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sets", nargs="*", default=list(catalog.SETS))
    ap.add_argument("-n", type=int, default=20)
    ap.add_argument("--seed", default="sample")
    ap.add_argument("-o", "--output")
    args = ap.parse_args()
    out = ["# Practice cards: sample versions (task 135)", "",
           "%d random versions per varying card; the right choice in **bold**." % args.n, ""]
    for set_name in args.sets:
        pats, vars_ = catalog.patterns(set_name), catalog.variants(set_name)
        out += ["## %s" % set_name, ""]
        unit = None
        for c in catalog.cards(set_name):
            gen, authored = pats.get(c["key"]), vars_.get(c["key"], [])
            if not gen and not authored:
                continue
            if c["unit"] != unit:
                unit = c["unit"]
                out += ["### %s" % unit, ""]
            rng = random.Random("%s/%s" % (args.seed, c["key"]))
            pool = [dict(v, options=list(v["options"])) for v in authored]
            src = "generator `%s %s`" % gen if gen else ""
            if authored:
                src += ("; " if src else "") + "%d authored" % len(authored)
            out += ["**%s** (%s) — original: %s" % (c["key"], src, fmt(c)), ""]
            shown = set()
            for _i in range(args.n * 5):
                if len(shown) >= args.n:
                    break
                if gen and (not pool or rng.random() < 0.7):
                    v = core.realize(gen[0], gen[1], rng)
                else:
                    v = rng.choice(pool)
                line = fmt(v)
                if line not in shown:
                    shown.add(line)
                    out.append("- " + line)
            out.append("")
    text = "\n".join(out) + "\n"
    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
