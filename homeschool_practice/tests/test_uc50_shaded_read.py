# -*- coding: utf-8 -*-
"""UC-50 (task 142) — « Quelle fraction est coloriée ? » (reverse cards).

Acceptance criteria
-------------------
1. The card is an ordinary ``choices`` card with a static figure: a strip (``bar n=b
   shade=a``), a disc cut in sectors (``circle parts=b shade=a``) or a grid (``grid r c
   shade=a``), drawn by ``figures.render`` as a safe SVG with exactly ``b`` parts, ``a`` of
   them coloured.
2. The right choice is a/b; the wrong choices always include the fraction upside down (b/a),
   the numerator/denominator mix-up; the others are the white parts ((b−a)/b) and coloured
   over white (a/(b−a)). No choice appears twice, there are 3 or 4 of them, exactly one right.
3. The shipped card (lf-19) follows the same rules.
"""
import random
import re

from odoo.tests import TransactionCase, tagged

from odoo.addons.homeschool_practice.generators import catalog, core
from odoo.addons.homeschool_practice.models import figures


def shown_fraction(spec):
    """(coloured, parts) of a fraction figure, counted in the drawing itself."""
    svg = figures.render(spec)
    parts = re.findall(r"<(?:rect|path) [^>]*stroke-width=\"4\"[^>]*/>", svg)
    coloured = [p for p in parts if "fill-opacity" in p]
    return len(coloured), len(parts)


@tagged("post_install", "-at_install")
class TestShadedRead(TransactionCase):

    def test_figures(self):
        self.assertEqual(shown_fraction("bar n=8 shade=3"), (3, 8))
        self.assertEqual(shown_fraction("circle parts=6 shade=2"), (2, 6))
        self.assertEqual(shown_fraction("grid r=2 c=4 shade=5"), (5, 8))
        for spec in ("bar n=8 shade=3", "circle parts=6 shade=2", "grid r=3 c=3 shade=4"):
            self.assertTrue(figures.is_safe(figures.render(spec)), spec)
        for bad in ("bar n=1 shade=1", "bar n=8 shade=9", "grid r=0 c=4 shade=1", "circle parts=30 shade=2"):
            with self.subTest(spec=bad), self.assertRaises(ValueError):
                figures.render(bad)
        self.assertIn("<circle", figures.render("circle mark=diameter"), "the geometry circle is unchanged")

    def test_generated_versions(self):
        rng = random.Random("uc50")
        kinds = set()
        for _i in range(300):
            v = core.realize("math_fractions.shaded_read", "", rng)
            self.assertEqual(v["mode"], "choices")
            labels = [lb for lb, _ok in v["options"]]
            self.assertEqual(len(set(labels)), len(labels), labels)
            self.assertTrue(3 <= len(labels) <= 4, labels)
            self.assertEqual(sum(ok for _lb, ok in v["options"]), 1)
            a, b = map(int, v["answer"].split("/"))
            self.assertIn("%d/%d" % (b, a), labels, "the swapped fraction is always offered")
            self.assertEqual(shown_fraction(v["figure"]), (a, b), v["figure"])
            kinds.add(v["figure"].split()[0])
        self.assertEqual(kinds, {"bar", "circle", "grid"})

    def test_shipped_card(self):
        card = next(c for c in catalog.cards("math_fractions") if c["key"] == "lf-19")
        self.assertEqual(card["mode"], "choices")
        labels = [lb for lb, _ok in card["options"]]
        self.assertEqual(card["answer"], "2/6")
        self.assertIn("6/2", labels)
        self.assertEqual(len(set(labels)), len(labels))
        self.assertEqual(shown_fraction(card["figure"]), (2, 6))
