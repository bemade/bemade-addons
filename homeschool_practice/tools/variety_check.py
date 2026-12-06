#!/usr/bin/env python3
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Check the variety of the shipped practice cards (task 135), without Odoo.

    python3 tools/variety_check.py [set ...] [--cards] [--draws N]

For every card of each set (``grammar_fr_56``…; all sets by default): its versions are
drawn and validated (no empty slot, no duplicate choice, the right answer among the
choices, the card's answer mode, the unit's fixed option set) and counted. Prints one line
per unit (cards, min / median versions, cards under target, excused) and every problem;
``--cards`` also prints every card's count. Exit 1 on any problem."""
import argparse
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import generators  # noqa: E402
from generators import catalog  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sets", nargs="*", default=list(catalog.SETS))
    ap.add_argument("--cards", action="store_true")
    ap.add_argument("--draws", type=int, default=catalog.DRAWS)
    args = ap.parse_args()
    bad = 0
    for set_name in args.sets:
        report = catalog.check_set(set_name, draws=args.draws)
        print("== %s" % set_name)
        for u in catalog.unit_summary(report):
            print("  %-45s cards %3d  versions min %4d median %4d  under target %2d (excused %d)"
                  % (u["unit"][:45], u["cards"], u["min"], u["median"], u["under"], u["excused"]))
        for r in report:
            if args.cards:
                print("    %-10s %-20s %4d %s" % (r["key"], r["source"], r["count"], r["exception"]))
            for p in r["problems"]:
                bad += 1
                print("  PROBLEM %s: %s" % (r["key"], p))
            if not r["meets"] and not r["exception"]:
                print("  UNDER TARGET (no exception listed) %s: %d versions" % (r["key"], r["count"]))
    print("problems: %d" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
