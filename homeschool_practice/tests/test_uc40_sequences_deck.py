# -*- coding: utf-8 -*-
"""UC-40 — « Les suites de nombres » (task 138): square, triangular and prime numbers and
their sequences.

Acceptance criteria
-------------------
1. Ranges (owner decision): squares up to 144 (1² to 12²), triangular numbers up to 78 (T1
   to T12), primes up to 50. 1 is not prime. In range, exactly 1, 3 and 36 belong to two
   families (1 and 36: square and triangular; 3: prime and triangular).
2. A parent (homeschool manager) loads the deck with « Load number sequences »
   (``deck.action_load_sequences()``), in the current company only, and nothing else; never
   into every family. Anyone else gets an AccessError and nothing is created. Loading again
   creates nothing: the deck is found by its cards' keys (« seq: »), even renamed.
3. The deck: « Les suites de nombres », subject math, rounds of 10 cards, 4 units in
   order — Les nombres carrés, Les nombres triangulaires, Les nombres premiers, Tout
   mélangé — each locked until the lesson, each with an intro and a drawn figure (dots in
   squares, in triangles, in rectangles, 36 as a square and a triangle), linked to the
   curriculum items MATH-SEN-A.9, A.11.b, A.12, MATH-OPE-A.13.c, A.14 (absent codes skipped).
4. Every card is generated fresh each showing. Units 1–2 (squares, triangular), 3 kinds: A'
   « Quel nombre vient ensuite ? » (choices), B « Quel est le prochain terme ? » (keypad),
   C « Lequel est un nombre … ? »; he never names a family not taught yet, and the « next »
   hints are a thread toward the family (« 16 = 4 × 4, 25 = 5 × 5… », « On ajoute +4, puis
   +5… ») (owner, 2026-12-09). Units 3–4, 4 kinds: A « Cette suite, c'est… », B, C, D « Le
   nombre … est… ». Units 1–3 practise their family; « Tout mélangé » all three.
5. Mathematical correctness, checked here against independent arithmetic on 300 seeded draws
   per card (and the shipped original cards): the right answer is among 4 distinct options;
   A's terms are consecutive terms of the family named (inside its range) or of none
   (« aucune »); B's answer is the next term and stays in range; C has exactly one member;
   D's answer is the number's real nature; the combined option is right for 1, 3 and 36
   and never for another number.
6. The combined option is not a tell: about 3 non-overlap cards in 10 carry one as a
   distractor, with both of its families shown (the same shape as on an overlap card),
   never two combined options on one card.
7. The variety check passes (the « next term » cards are excused: the ranges allow 8 to 27
   sequences). No visible timing. Synthetic content only.
"""
import base64
import os
import random
import re

from odoo.exceptions import AccessError
from odoo.tests import BaseCase, new_test_user, tagged
from odoo.tools.misc import mute_logger

from ..generators import catalog, core
from ..generators import math_sequences as ms
from ..models import figures
from .common import PracticeCase, PracticeHttpCase

ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRAWS = 300
NBSP = " "
CODES = ["MATH-SEN-A.9", "MATH-SEN-A.11.b", "MATH-SEN-A.12", "MATH-OPE-A.13.c", "MATH-OPE-A.14"]
UNITS = ["Les nombres carrés", "Les nombres triangulaires", "Les nombres premiers", "Tout mélangé"]


# --------------------------------------------------------------- independent arithmetic
def sieve(limit):
    flags = [False, False] + [True] * (limit - 1)
    for i in range(2, int(limit ** 0.5) + 1):
        if flags[i]:
            for j in range(i * i, limit + 1, i):
                flags[j] = False
    return [i for i, ok in enumerate(flags) if ok]


LONG = {  # the real sequences, far past the ranges
    "sq": [n * n for n in range(1, 50)],
    "tri": [n * (n + 1) // 2 for n in range(1, 70)],
    "pr": sieve(2000),
}
RANGE = {"sq": [n * n for n in range(1, 13)], "tri": [n * (n + 1) // 2 for n in range(1, 13)],
         "pr": [p for p in sieve(50)]}
SEQ_LABEL = {"sq": "les nombres carrés", "tri": "les nombres triangulaires", "pr": "les nombres premiers",
             "none": "aucune de ces suites"}
NAT_LABEL = {"sq": "carré", "tri": "triangulaire", "pr": "premier", "none": "aucun des trois",
             "sq+tri": "carré et triangulaire", "pr+tri": "premier et triangulaire"}
WHICH = {"carré": "sq", "triangulaire": "tri", "premier": "pr"}


def member(fam, n):
    return n in LONG[fam]


def kind_of(n):
    fams = [f for f in ("sq", "tri", "pr") if member(f, n)]
    if not fams:
        return "none"
    if len(fams) == 1:
        return fams[0]
    assert len(fams) == 2 and "tri" in fams, n
    return "%s+tri" % next(f for f in fams if f != "tri")


def consecutive_in(fam, terms):
    seq = LONG[fam]
    if terms[0] not in seq:
        return False
    i = seq.index(terms[0])
    return seq[i:i + len(terms)] == terms


def numbers(text):
    return [int(x) for x in re.findall(r"\d+", text)]


def plain(text):
    return text.replace(NBSP, " ").replace(" ", " ")


def right_label(v):
    return next(lb for lb, ok in v["options"] if ok)


def draws(key, fam, n=DRAWS):
    rng = random.Random("uc40/%s/%s" % (key, fam))
    return [core.realize("math_sequences.%s" % key, "fam=%s" % fam, rng) for _i in range(n)]


class TestMembership(BaseCase):

    def test_ranges(self):
        self.assertEqual(ms.SQUARES, [1, 4, 9, 16, 25, 36, 49, 64, 81, 100, 121, 144])
        self.assertEqual(ms.TRIANGULAR, [1, 3, 6, 10, 15, 21, 28, 36, 45, 55, 66, 78])
        self.assertEqual(ms.PRIMES, [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47])
        for fam in ("sq", "tri", "pr"):
            self.assertEqual(ms.MEMBERS[fam], RANGE[fam], fam)
        self.assertEqual((ms.SQUARES[-1], ms.TRIANGULAR[-1], ms.PRIMES[-1]), (144, 78, 47))

    def test_one_is_not_prime(self):
        self.assertFalse(ms.is_prime(1))
        self.assertNotIn(1, ms.PRIMES)
        self.assertTrue(ms.is_prime(2))
        self.assertEqual([p for p in ms.PRIMES if p % 2 == 0], [2], "2 is the only even prime")

    def test_overlaps(self):
        self.assertEqual(ms.OVERLAPS, [1, 3, 36])
        self.assertEqual({n: ms.nature(n) for n in ms.OVERLAPS}, {1: "sq+tri", 3: "pr+tri", 36: "sq+tri"})
        in_range = set(RANGE["sq"]) | set(RANGE["tri"]) | set(RANGE["pr"])
        both = {n for n in in_range if sum(n in RANGE[f] for f in ("sq", "tri", "pr")) > 1}
        self.assertEqual(both, {1, 3, 36})

    def test_nature_matches_arithmetic(self):
        for n in range(1, 145):
            self.assertEqual(ms.nature(n), kind_of(n), n)

    def test_none_numbers_are_none(self):
        self.assertEqual(ms.NONE_NUMBERS, [n for n in range(1, 145) if kind_of(n) == "none"])
        for n in (91, 105, 120, 136):  # triangular past the range: never « aucun »
            self.assertNotIn(n, ms.NONE_NUMBERS)
        for n in (53, 59, 97, 101):  # prime past the range: never « aucun »
            self.assertNotIn(n, ms.NONE_NUMBERS)
        self.assertIn(8, ms.NONE_NUMBERS)
        self.assertIn(27, ms.NONE_NUMBERS)


class TestGenerators(BaseCase):
    """300 seeded draws of every card (every family and the mix)."""

    def check_choices(self, v):
        self.assertFalse(core.check(v), v)
        labels = [lb for lb, _ok in v["options"]]
        self.assertEqual(len(labels), 4, v["prompt"])
        self.assertEqual(len(set(labels)), 4, v["prompt"])
        self.assertEqual(sum(ok for _lb, ok in v["options"]), 1, v["prompt"])
        self.assertEqual(v["answer"], right_label(v))

    def check_suite(self, v, fam):
        self.check_choices(v)
        self.assertEqual(sorted(lb for lb, _ok in v["options"]), sorted(SEQ_LABEL.values()))
        terms = numbers(v["prompt"])
        self.assertIn(len(terms), (4, 5), v["prompt"])
        self.assertEqual(terms, sorted(set(terms)), "increasing: %s" % v["prompt"])
        matches = {f for f in ("sq", "tri", "pr") if consecutive_in(f, terms)}
        answer = {lb: k for k, lb in SEQ_LABEL.items()}[v["answer"]]
        if answer == "none":
            self.assertFalse(matches, "« aucune » but %s: %s" % (matches, v["prompt"]))
            self.assertTrue(all(0 < t <= 144 for t in terms), v["prompt"])
        else:
            self.assertEqual(matches, {answer}, v["prompt"])
            self.assertTrue(set(terms) <= set(RANGE[answer]), "in range: %s" % v["prompt"])
        if fam != "mix":
            self.assertIn(answer, (fam, "none"), v["prompt"])
        return answer

    def test_suite(self):
        for fam in ("sq", "tri", "pr", "mix"):
            answers = [self.check_suite(v, fam) for v in draws("suite", fam)]
            self.assertTrue(set(answers) >= ({fam, "none"} if fam != "mix" else {"sq", "tri", "pr", "none"}), fam)
            starts = {numbers(v["prompt"])[0] for v in draws("suite", fam)}
            self.assertGreater(len(starts), 5, "not always from the first term (%s)" % fam)

    def test_next(self):
        for fam in ("sq", "tri", "pr", "mix"):
            seen = set()
            for v in draws("next", fam):
                self.assertFalse(core.check(v), v)
                self.assertEqual(core.mode_of(v), "keypad")
                terms = numbers(v["prompt"])
                self.assertEqual(len(terms), 4, v["prompt"])
                full = terms + [int(v["answer"])]
                matches = {f for f in ("sq", "tri", "pr") if consecutive_in(f, full)}
                self.assertEqual(len(matches), 1, v["prompt"])
                f = matches.pop()
                self.assertTrue(set(full) <= set(RANGE[f]), "the next term stays in range: %s" % v["prompt"])
                if fam != "mix":
                    self.assertEqual(f, fam, v["prompt"])
                seen.add(int(v["answer"]))
            if fam != "mix":
                self.assertIn(RANGE[fam][-1], seen, "the next term may be the last in range (%s)" % fam)

    def test_pick(self):
        for fam in ("sq", "tri"):
            seen = set()
            for v in draws("pick", fam):
                self.check_choices(v)
                terms = numbers(v["prompt"])
                self.assertEqual(len(terms), 4, v["prompt"])
                full = terms + [int(v["answer"])]
                self.assertTrue(consecutive_in(fam, full) and set(full) <= set(RANGE[fam]), v["prompt"])
                for lb, ok in v["options"]:
                    self.assertGreater(int(lb), terms[-1], v)
                    if not ok:
                        self.assertFalse(consecutive_in(fam, terms + [int(lb)]), v)
                same_step = terms[-1] + terms[-1] - terms[-2]
                self.assertIn(str(same_step), [lb for lb, _ok in v["options"]], "the last step again is a choice")
                self.assertNotIn("aucun", v["prompt"] + "".join(lb for lb, _ok in v["options"]))
                if fam == "sq":
                    a, b = terms[-2:]
                    self.assertEqual(plain(v["hint"]), "%d = %d × %d, %d = %d × %d… et après ?" % (
                        a, round(a ** .5), round(a ** .5), b, round(b ** .5), round(b ** .5)))
                else:
                    steps = [y - x for x, y in zip(terms, terms[1:])]
                    self.assertEqual(numbers(v["hint"]), steps, v["hint"])
                    self.assertTrue(v["hint"].startswith("On ajoute +"), v["hint"])
                seen.add(v["answer"])
            self.assertEqual(len(seen), 8, "every sequence of the range comes up (%s)" % fam)

    def test_which(self):
        for fam in ("sq", "tri", "pr", "mix"):
            for v in draws("which", fam):
                self.check_choices(v)
                asked = WHICH[re.search(r"nombre (\w+)", plain(v["prompt"])).group(1)]
                if fam != "mix":
                    self.assertEqual(asked, fam)
                nums = [int(lb) for lb, _ok in v["options"]]
                members = [n for n in nums if member(asked, n)]
                self.assertEqual(members, [int(v["answer"])], v)
                self.assertIn(int(v["answer"]), RANGE[asked])
                self.assertNotEqual(v["answer"], "1")
                self.assertTrue(all(1 <= n <= 144 for n in nums), v)

    def check_nature(self, v, fam):
        self.check_choices(v)
        n = numbers(v["prompt"])[0]
        expected = kind_of(n)
        self.assertEqual(v["answer"], NAT_LABEL[expected], v["prompt"])
        labels = [lb for lb, _ok in v["options"]]
        self.assertTrue(set(labels) <= set(NAT_LABEL.values()), labels)
        combined = [lb for lb in labels if " et " in lb]
        self.assertLessEqual(len(combined), 1, "never two combined options: %s" % labels)
        if n in (1, 3, 36):
            self.assertIn(" et ", v["answer"], "an overlap takes its combined option: %s" % v["prompt"])
        else:
            self.assertNotIn(" et ", v["answer"], "no combined answer for %s" % n)
        if combined:  # its two families show too, whatever the answer: the shape tells nothing
            for part in combined[0].split(" et "):
                self.assertIn(part, labels, labels)
        if fam != "mix":
            self.assertIn(expected, (fam, "none"), v["prompt"])
            if expected == "none" and fam == "pr":
                self.assertEqual(n % 2, 1, "an odd look-alike: %s" % n)
        return n, expected, bool(combined)

    def test_nature(self):
        for fam in ("sq", "tri", "pr", "mix"):
            for v in draws("nature", fam):
                self.check_nature(v, fam)

    def test_combined_option_is_not_a_tell(self):
        rows = [self.check_nature(v, "mix") for v in draws("nature", "mix", 3000)]
        others = [r for r in rows if r[0] not in (1, 3, 36)]
        overlaps = [r for r in rows if r[0] in (1, 3, 36)]
        self.assertEqual({r[0] for r in overlaps}, {1, 3, 36})
        share = sum(r[2] for r in others) / len(others)
        self.assertTrue(0.22 <= share <= 0.38, "combined distractor on %.2f of the other cards" % share)
        shown = [r for r in rows if r[2]]
        right = sum(1 for r in shown if "+" in r[1]) / len(shown)
        self.assertTrue(0.2 <= right <= 0.6, "a combined option shown is right %.2f of the time" % right)
        # in the family units, the combined option shows too (always as a distractor)
        for fam in ("sq", "tri", "pr"):
            rows = [self.check_nature(v, fam) for v in draws("nature", fam, 1000)]
            share = sum(r[2] for r in rows) / len(rows)
            self.assertTrue(0.22 <= share <= 0.38, (fam, share))

    def test_shipped_original_cards(self):
        cards = catalog.cards("math_sequences")
        self.assertEqual(len(cards), 14)
        kinds = {c["key"] for c in cards}
        self.assertEqual({k for k in kinds if k.startswith(("seq:sq-", "seq:tri-"))},
                         {"seq:sq-pick", "seq:sq-next", "seq:sq-which", "seq:tri-pick", "seq:tri-next", "seq:tri-which"},
                         "units 1–2: no card names a family (no « suite », no « nature »)")
        for c in cards:
            v = dict(c, prompt=plain(c["prompt"]))
            fam, kind = c["key"][4:].split("-")
            if kind == "pick":
                self.check_choices(v)
                full = numbers(v["prompt"]) + [int(v["answer"])]
                self.assertTrue(consecutive_in(fam, full), c["key"])
            elif kind == "suite":
                self.check_suite(v, fam)
            elif kind == "next":
                full = numbers(v["prompt"]) + [int(v["answer"])]
                self.assertTrue(any(consecutive_in(f, full) and set(full) <= set(RANGE[f])
                                    for f in ("sq", "tri", "pr")), c["key"])
            elif kind == "which":
                self.check_choices(v)
                asked = WHICH[re.search(r"nombre (\w+)", v["prompt"]).group(1)]
                self.assertEqual([int(lb) for lb, _ok in v["options"] if member(asked, int(lb))], [int(v["answer"])])
            else:
                self.check_nature(v, fam)

    def test_variety_check(self):
        report = catalog.check_set("math_sequences")
        self.assertEqual([p for r in report for p in r["problems"]], [])
        under = [r["key"] for r in report if not r["meets"]]
        self.assertTrue(all(catalog.exceptions("math_sequences").get(k) for k in under), under)
        self.assertTrue(set(under) <= {"seq:mix-next", "seq:pr-next", "seq:sq-next", "seq:tri-next",
                                       "seq:sq-pick", "seq:tri-pick"}, under)

    def test_intro_figures(self):
        expected = {"dots kind=squares n=4": [1, 4, 9, 16], "dots kind=triangles n=4": [1, 3, 6, 10],
                    "dots kind=rects g=2x3/1x7": [6, 7], "dots kind=both n=6": [36, 36]}
        for spec, counts in expected.items():
            svg = figures.render(spec)
            self.assertTrue(figures.is_safe(svg), spec)
            self.assertEqual(figures.facts(spec)["dots"], counts, spec)
            self.assertEqual(svg.count("<circle"), sum(counts), spec)
        groups = figures.dot_groups(figures.parse("dots kind=triangles n=4")[1])
        for k, (_label, _count, pts) in enumerate(groups, start=1):
            rows = {}
            for _x, y in pts:
                rows[y] = rows.get(y, 0) + 1
            self.assertEqual(sorted(rows.values()), list(range(1, k + 1)), "rows of 1, 2… %s" % k)
        labels = [lb for lb, _c, _p in figures.dot_groups(figures.parse("dots kind=both n=6")[1])]
        self.assertEqual(labels, ["36 = 6 × 6", "36 = 1 + 2 + … + 8"])
        with self.assertRaises(ValueError):
            figures.render("dots kind=both n=5")  # 25 is not triangular: no such figure

    def test_intro_texts(self):
        import csv
        with open(os.path.join(ADDON, "data", "math_sequences_units.csv"), encoding="utf-8") as f:
            rows = {r["unit"]: r for r in csv.DictReader(f, delimiter=";")}
        self.assertEqual(list(rows), UNITS)
        sq, tri, pr, mix = (rows[u]["intro"] for u in UNITS)
        self.assertEqual(numbers(sq.split("nombres carrés :")[1].split(".")[0]), RANGE["sq"])
        self.assertEqual(numbers(tri.split("nombres triangulaires :")[1].split(".")[0]), RANGE["tri"])
        self.assertEqual(numbers(pr.split("jusqu'à 50 :")[1]), RANGE["pr"])
        self.assertIn("36 = 6 × 6", mix)
        self.assertEqual(sum(numbers(mix.split("36 = 1 + ")[1].split(".")[0])) + 1, 36)
        self.assertIn("1 n'est pas premier", pr)
        for row in rows.values():
            self.assertTrue(figures.is_safe(figures.render(row["intro_figure"])), row["unit"])


@tagged("post_install", "-at_install")
class TestSequencesDeck(PracticeCase):

    def load(self, company=None):
        Deck = self.Deck.with_company(company) if company else self.Deck
        Deck.action_load_sequences()
        return Deck.search([("item_ids.key", "=like", "seq:%"),
                            ("company_id", "=", (company or self.env.company).id)])

    def test_deck_units_and_cards(self):
        before = self.Deck.search([])
        deck = self.load()
        self.assertEqual(len(deck), 1)
        self.assertEqual(self.Deck.search([]) - before, deck, "loads this deck and nothing else")
        self.assertEqual(deck.name, "Les suites de nombres")
        self.assertEqual(deck.subject_id, self.math)
        self.assertEqual(deck.session_size, 10)
        self.assertEqual(deck.company_id, self.env.company)
        units = deck.unit_ids.sorted("sequence")
        self.assertEqual(units.mapped("name"), UNITS)
        for unit in units:
            self.assertTrue(unit.intro, unit.name)
            self.assertTrue(unit.intro_figure_spec, unit.name)
            uri = unit._intro_figure_uri()
            self.assertTrue(uri.startswith("data:image/svg+xml;base64,"), unit.name)
            self.assertTrue(figures.is_safe(base64.b64decode(uri.split(",", 1)[1]).decode()), unit.name)
            self.assertEqual(len(unit.item_ids), 3 if unit.sequence <= 2 else 4, unit.name)
            self.assertTrue(all(unit.item_ids.mapped("generator")), unit.name)
            self.assertTrue(all(unit.item_ids.mapped("hint")), unit.name)
        modes = {i.key.split("-")[1]: i.answer_mode for i in deck.item_ids}
        self.assertEqual(modes, {"pick": "choices", "suite": "choices", "next": "keypad", "which": "choices",
                                 "nature": "choices"})
        self.assertFalse(deck.quest_daily)

    def test_idempotent_and_per_company(self):
        deck = self.load()
        keys = sorted(deck.item_ids.mapped("key"))
        deck.name = "Suites (renamed by a parent)"
        self.assertEqual(self.load(), deck, "found again by its cards' keys")
        self.assertEqual(sorted(deck.item_ids.mapped("key")), keys)
        self.assertEqual(len(deck.unit_ids), 4)
        self.assertEqual(self.Deck.search_count([("item_ids.key", "=like", "seq:%")]), 1)
        # only the current company: the second family has nothing until it loads it
        self.assertFalse(self.Deck.sudo().search([("company_id", "=", self.company_b.id),
                                                  ("item_ids.key", "=like", "seq:%")]))
        self.env.user.company_ids |= self.company_b
        theirs = self.load(self.company_b)
        self.assertEqual(len(theirs), 1)
        self.assertNotEqual(theirs, deck)
        self.assertEqual(sorted(theirs.item_ids.mapped("key")), keys)
        self.assertEqual(self.Deck.search([("item_ids.key", "=like", "seq:%"),
                                           ("company_id", "=", self.env.company.id)]), deck)

    def test_managers_only(self):
        portal = new_test_user(self.env, login="uc40_portal", groups="base.group_portal")
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.Deck.with_user(portal).action_load_sequences()
        user = new_test_user(self.env, login="uc40_user", groups="base.group_user")
        with self.assertRaises(AccessError), mute_logger("odoo.models"):
            self.Deck.with_user(user).action_load_sequences()
        self.assertFalse(self.Deck.search([("item_ids.key", "=like", "seq:%")]))
        manager = self.manager_user(login="uc40_manager")
        self.Deck.with_user(manager).action_load_sequences()
        self.assertEqual(len(self.Deck.search([("item_ids.key", "=like", "seq:%")])), 1)

    def test_locked_until_the_lesson(self):
        units = self.load().unit_ids
        self.assertFalse(units._unlocked_for(self.student))
        first = units.filtered(lambda u: u.sequence == 1)
        first.action_unlock(self.student)
        self.assertEqual(units._unlocked_for(self.student), first)
        self.assertFalse(units._unlocked_for(self.student_b))

    def test_fresh_cards_each_session(self):
        deck = self.load()
        unit = deck.unit_ids.filtered(lambda u: u.sequence == 1)
        unit.action_unlock(self.student)
        shown = []
        for _round in range(3):
            session = self.Session._start(self.student, deck, kind="unit", unit=unit, input_type="touch")
            self.assertEqual(session._current_item().unit_id, unit)
            n = 0
            while session._current_item() and n < 12:
                item = session._current_item()
                version = session._shown_version()
                # a version is its prompt and its right answer: « Lequel est un nombre carré ? »
                # keeps its prompt and varies by its numbers
                shown.append((version["prompt"], version["answer"]))
                session._answer(item, version["answer"], hint_used=False, first_touch_ms=900, submit_ms=1300)
                n += 1
            session._finish()
        self.assertGreater(len(set(shown)), len(shown) // 2, "fresh versions, not the same cards again")

    def test_same_prompt_cards_still_vary(self):
        """« Lequel est un nombre carré ? » has the same prompt in every version: it must not
        fall back to the original card at every showing (found in review, 2026-12-09)."""
        deck = self.load()
        unit = deck.unit_ids.filtered(lambda u: u.sequence == 1)
        unit.action_unlock(self.student)
        which = unit.item_ids.filtered(lambda i: i.key == "seq:sq-which")
        answers = []
        for _round in range(3):
            session = self.Session._start(self.student, deck, kind="unit", unit=unit, input_type="touch")
            n = 0
            while session._current_item() and n < 12:
                item = session._current_item()
                version = session._shown_version()
                if item == which:
                    answers.append(version["answer"])
                session._answer(item, version["answer"], hint_used=False, first_touch_ms=900, submit_ms=1300)
                n += 1
            session._finish()
        self.assertGreater(len(answers), 2, answers)
        self.assertGreater(len(set(answers)), len(answers) // 2, "fresh numbers each showing: %s" % answers)

    def test_curriculum_links(self):
        items = self.env["homeschool.item"]
        for code in CODES[:3]:  # two codes absent: skipped
            items |= items.create({"code": code, "name": code, "subject_id": self.math.id})
        deck = self.load()
        self.assertEqual(deck.curriculum_item_ids, items)
        for unit in deck.unit_ids:
            self.assertEqual(unit.curriculum_item_ids, items, unit.name)

    def test_synthetic(self):
        deck = self.load()
        texts = " ".join(deck.item_ids.mapped(lambda i: "%s %s" % (i.prompt, i.hint))
                         + deck.unit_ids.mapped(lambda u: "%s %s" % (u.name, u.intro)))
        with open(os.path.join(ADDON, "generators", "math_sequences.py"), encoding="utf-8") as f:
            texts += f.read()
        for name in ("Felix", "Félix", "Josée", "Joss", "Denis"):
            self.assertNotIn(name, texts)


@tagged("post_install", "-at_install")
class TestIntroFigureOnScreen(PracticeHttpCase):
    """The lesson screen gets the unit's drawing with its intro, the first time only."""

    def test_intro_figure_in_payload(self):
        self.env["homeschool.practice.deck"].action_load_sequences()
        deck = self.env["homeschool.practice.deck"].search([("item_ids.key", "=like", "seq:%")])
        unit = deck.unit_ids.filtered(lambda u: u.sequence == 1)
        unit.action_unlock(self.student)
        self.authenticate("hs_learner", "hs_learner")
        res = self.call("/session/start", deck_id=deck.id, unit_ids=[unit.id], input_type="touch")
        item = res["item"]
        self.assertTrue(item["first_time"])
        self.assertTrue(item["intro"])
        self.assertTrue(item["intro_figure"].startswith("data:image/svg+xml;base64,"))
        svg = base64.b64decode(item["intro_figure"].split(",", 1)[1]).decode()
        self.assertTrue(figures.is_safe(svg))
        self.assertEqual(svg.count("<circle"), 1 + 4 + 9 + 16)
        answer = self.env["homeschool.practice.item"].browse(item["item_id"]).answer
        out = self.call("/session/answer", session_id=res["session_id"], item_id=item["item_id"], given=item["answer"],
                        first_touch_ms=900, submit_ms=1400, client_uuid="uc40")
        self.assertTrue(answer)
        nxt = out.get("next")
        if nxt:
            self.assertFalse(nxt["first_time"])
            self.assertEqual(nxt["intro_figure"], "")

    def test_screen_draws_the_intro_figure_as_an_image(self):
        js = self.url_open("/homeschool_practice/static/src/js/practice.js").text
        show = js[js.index("function showItem("):js.index("function key(")]
        intro = show[:show.index('getElementById("hp-intro-ok")')]
        # an image, and only from an SVG data URI (never markup): the same guard as a card's figure
        self.assertIn('FIGURE.test(item.intro_figure || "")', intro)
        self.assertIn('<img class="hp-intro-figure" src="', intro)
        css = self.url_open("/homeschool_practice/static/src/css/practice.css").text
        self.assertIn(".hp-intro-figure", css)
