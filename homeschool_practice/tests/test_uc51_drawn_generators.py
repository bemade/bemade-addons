# -*- coding: utf-8 -*-
"""UC-51 (task 142) — The generators of the number line and shading cards.

Acceptance criteria
-------------------
1. Every new card is generated: at least 10 distinct versions (``catalog.TARGET_DRAW``), or
   a row in ``math_fractions_exceptions.csv`` saying why; the variety check finds no problem.
2. No version repeats another: two distinct versions never share both the prompt and the
   answer (with the figure, they make the version). The same prompt may come with another
   drawing (« Place 1/2 » on quarters or on eighths): that is another version.
3. The math is right: on a number line the right tick is where the number in the prompt
   sits between the labelled ends (fractions and decimals, decimal comma); on a shading card
   the parts to shade over the parts of each shape equal the fraction asked, and the two
   strips of an equivalence card show the same fraction; the right tick is never labelled.
"""
import random
import re
from fractions import Fraction

from odoo.tests import TransactionCase, tagged

from odoo.addons.homeschool_practice.generators import catalog, core

NEW_KEYS = ["lf-17", "lf-18", "lf-19", "lf-20", "eq-18", "eq-19", "or-19", "or-20", "or-21",
            "dl-01", "dl-02", "dl-03", "dl-04"]


def number(text):
    """« 3/8 » → 3/8, « 0,25 » → 1/4, « 1 » → 1."""
    text = text.replace(" ", " ").strip()
    if "/" in text:
        a, b = text.split("/")
        return Fraction(int(a), int(b))
    return Fraction(text.replace(",", "."))


@tagged("post_install", "-at_install")
class TestDrawnGenerators(TransactionCase):

    def test_variety(self):
        report = {r["key"]: r for r in catalog.check_set("math_fractions", draws=300)}
        exceptions = catalog.exceptions("math_fractions")
        for key in NEW_KEYS:
            r = report[key]
            self.assertFalse(r["problems"], (key, r["problems"][:3]))
            self.assertTrue(r["meets"] or exceptions.get(key), (key, r["count"]))
            if not r["meets"]:
                self.assertTrue(exceptions[key].strip(), key)
        self.assertGreaterEqual(catalog.TARGET_DRAW, 10)

    def test_no_version_repeats(self):
        pats = catalog.patterns("math_fractions")
        for key in NEW_KEYS:
            gen, params = pats[key]
            rng = random.Random("uc51/%s" % key)
            by_key = {}
            for _i in range(300):
                v = core.realize(gen, params, rng)
                by_key[core.version_key(v)] = (v["prompt"], v["answer"], v["figure"])
            self.assertEqual(len(set(by_key.values())), len(by_key), key)
            self.assertGreater(len(by_key), 1, key)

    def test_math_is_right(self):
        pats = catalog.patterns("math_fractions")
        for key in NEW_KEYS:
            gen, params = pats[key]
            rng = random.Random("uc51/math/%s" % key)
            for _i in range(200):
                v = core.realize(gen, params, rng)
                asked = re.findall(r"\d+(?:/\d+|,\d+)?", v["prompt"].replace(" ", " "))
                if v["mode"] == "line":
                    line = core.parse_line(v["answer"])
                    labels = {t: number(lb) for t, lb in line["labels"].items()}
                    start, end = labels[0], labels[line["n"]]
                    for t, value in labels.items():  # the labels sit where they say
                        self.assertEqual(start + (end - start) * Fraction(t, line["n"]), value, v["answer"])
                    want = number(asked[0])
                    self.assertEqual(start + (end - start) * Fraction(line["at"], line["n"]), want, (key, v))
                    self.assertNotIn(line["at"], line["labels"])
                    self.assertNotIn(".", v["prompt"].rstrip("."), "decimal comma")
                elif v["mode"] == "shade":
                    shapes = core.parse_shade(v["answer"])
                    fractions_asked = [number(x) for x in asked]
                    self.assertEqual(len(fractions_asked), len(shapes), v["prompt"])
                    for shape, value in zip(shapes, fractions_asked):
                        self.assertEqual(Fraction(shape["want"], shape["parts"]), value, (key, v))
                        self.assertLess(shape["want"], shape["parts"])
                    if len(shapes) == 2:
                        self.assertEqual(fractions_asked[0], fractions_asked[1], "equivalent strips")
                        self.assertNotEqual(shapes[0]["parts"], shapes[1]["parts"])
                self.assertTrue(v["hint"], key)
