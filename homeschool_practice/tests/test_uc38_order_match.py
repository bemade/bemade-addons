# -*- coding: utf-8 -*-
"""UC-38 (task 137) — Ordering and matching cards.

Acceptance criteria
-------------------
1. **Two new answer modes.** ``order``: the answer is the labels in their right order,
   ``a|b|c|d``; the learner sends his order in the same format. ``match``: the answer is
   the pairs ``l1=r1|l2=r2|…`` sorted by the left label; the learner sends his pairs in the
   same format (any written order). An item or version whose answer does not fit its mode
   (fewer than 3 parts, a label twice, pairs not sorted) is refused.
2. **Grading is all or nothing**, against the version shown; ``parts_right`` lists the
   parts placed right (the slots of an ordering card, the left labels of a matching card,
   in the answer's order) and is kept on the attempt and returned to the screen.
3. **The board's layout is drawn once per position** with the position's seeded random:
   an ordering card's ``tiles`` are its labels never in their right order; a matching card
   shows ``left`` (the answer's order) and ``right`` (the partners shuffled). The same
   position shows the same layout again (a reload), and the layout is kept on the attempt.
4. **Queue rule.** A partly right ordering / matching card counts as a miss (mastery as for
   any miss) but is not re-presented in the session (its later cards are dropped, it is
   never a filler). A card with no part right follows the normal retry rules, and task
   140's limits still hold (at most 3 showings per item, the ceiling).
5. **The correction** (the learner fixes the missed card on the spot and checks it again)
   is not a new attempt: no mastery, XP or quest change. Once all right, the attempt gets
   a silent ``corrected`` flag, the correction time and whether the answer was shown
   (« Montre-moi »). A right answer cannot be « corrected ».
6. **First content.** The new cards (« Ordonner des fractions » × 4 families, « Fraction,
   nombre décimal, pourcentage » × 3, « Les fractions équivalentes », « Infinitif ou verbe
   conjugué », five units of « La géométrie ») are generated: every one passes the variety
   check with at least 4 × a round's size (40) distinct versions, unique labels on every
   card, and values all different on an ordering card. An upgrade adds them to every
   family's loaded copy of the unit (by key) and introduces them to the learners who have
   the unit unlocked; it is idempotent.
7. **API.** The item payload of an ordering card carries ``tiles``, a matching card ``left``
   and ``right``; both carry ``tip`` (« Comment jouer »: True once per learner and card
   type). No timing field ever. A miss returns ``parts_right``; ``/session/correct`` records
   the correction and returns whether it is right. The labels are in French for the
   learner (« Vérifier », « Montre-moi », « Comment jouer »).
8. **Screen.** One tile board for both modes: pointer events (drag) and tap-tap on the same
   tiles, ``touch-action: none`` on the board, tiles at least 56 px, « Vérifier » enabled
   only when the board is full, no clock (no ``setInterval``).

Fixtures are synthetic.
"""
import json
import random

from odoo.exceptions import UserError, ValidationError
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import mute_logger

from odoo.addons.homeschool_practice.controllers.api import FORBIDDEN_KEYS
from odoo.addons.homeschool_practice.generators import catalog, core

from .common import PracticeCase, PracticeHttpCase

ORDER = "1/8|1/4|1/2|3/4"
MATCH = "1/2=0,5|1/4=0,25|3/4=0,75|3/5=0,6"
NEW_KEYS = {
    "math_fractions": ["or-15", "or-16", "or-17", "or-18", "fd-16", "fd-17", "fd-18", "eq-17"],
    "grammar_fr_56": ["inf-17"],
    "math_geometry": ["fp-17", "tr-17", "q-17", "c-17", "a-17"],
}


def tile_deck(env, name="Tiles (test)", generators=True):
    """A deck with one unit: two ordering and two matching cards (synthetic)."""
    deck = env["homeschool.practice.deck"].create({"name": name, "session_size": 4, "max_new_per_session": 4})
    unit = env["homeschool.practice.unit"].create({"deck_id": deck.id, "name": "Tiles", "intro": "Intro."})
    Item = env["homeschool.practice.item"]
    vals = [
        {"key": "o1", "prompt": "Range ces fractions du plus petit au plus grand.", "answer": ORDER,
         "answer_mode": "order", "hint": "Compare."},
        {"key": "o2", "prompt": "Range ces fractions du plus petit au plus grand.", "answer": "1/5|2/5|3/5|4/5",
         "answer_mode": "order", "hint": "Compare."},
        {"key": "m1", "prompt": "Associe chaque fraction à son nombre décimal.", "answer": MATCH,
         "answer_mode": "match", "hint": "Sur 100."},
        {"key": "m2", "prompt": "Associe chaque fraction à son pourcentage.", "answer": "1/2=50 %|1/4=25 %|1/5=20 %",
         "answer_mode": "match", "hint": "Sur 100."},
    ]
    gens = {"o1": ("math_fractions.order_tiles", "family=den"), "o2": ("math_fractions.order_tiles", "family=num"),
            "m1": ("math_fractions.match_fdp", "to=decimal"), "m2": ("math_fractions.match_fdp", "to=percent")}
    for step, v in enumerate(vals):
        v.update(unit_id=unit.id, step=step)
        if generators:
            v.update(generator=gens[v["key"]][0], generator_params=gens[v["key"]][1])
    Item.create(vals)
    return deck, unit


def swapped(answer, mode):
    """One swap: the first two parts exchanged (the rest right)."""
    if mode == "order":
        parts = answer.split("|")
        parts[0], parts[1] = parts[1], parts[0]
        return "|".join(parts)
    pairs = core.parse_pairs(answer)
    (l0, r0), (l1, r1) = pairs[0], pairs[1]
    pairs[0], pairs[1] = (l0, r1), (l1, r0)
    return "|".join("%s=%s" % p for p in pairs)


def all_wrong(answer, mode):
    """No part right: reversed (order, 4 tiles) or partners rotated by one (match)."""
    if mode == "order":
        return "|".join(reversed(answer.split("|")))
    pairs = core.parse_pairs(answer)
    rights = [r for _l, r in pairs]
    rights = rights[1:] + rights[:1]
    return "|".join("%s=%s" % (l, r) for (l, _r), r in zip(pairs, rights))


@tagged("post_install", "-at_install")
class TestGrading(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tdeck, cls.tunit = tile_deck(cls.env, generators=False)
        cls.o1 = cls.tdeck.item_ids.filtered(lambda i: i.key == "o1")
        cls.m1 = cls.tdeck.item_ids.filtered(lambda i: i.key == "m1")

    def test_order_grading(self):
        item = self.o1
        self.assertEqual(item.answer_mode, "order")
        self.assertTrue(item._is_correct(ORDER))
        self.assertTrue(item._is_correct(" 1/8 | 1/4|1/2|3/4 "))
        self.assertFalse(item._is_correct(swapped(ORDER, "order")))
        self.assertFalse(item._is_correct(all_wrong(ORDER, "order")))
        self.assertFalse(item._is_correct("1/8|1/4|1/2"), "a tile missing is wrong")
        self.assertFalse(item._is_correct(""))
        self.assertEqual(item._parts_right(ORDER, ORDER), [0, 1, 2, 3])
        self.assertEqual(item._parts_right(ORDER, swapped(ORDER, "order")), [2, 3])
        self.assertEqual(item._parts_right(ORDER, all_wrong(ORDER, "order")), [])
        self.assertTrue(item._check_shown("a|b|c", "a|b|c"))
        self.assertFalse(item._check_shown("a|b|c", "b|a|c"))

    def test_match_grading(self):
        item = self.m1
        self.assertEqual(item.answer_mode, "match")
        self.assertTrue(item._is_correct(MATCH))
        self.assertTrue(item._is_correct("3/5=0,6|1/2=0,5|3/4=0,75|1/4=0,25"), "any written order")
        self.assertFalse(item._is_correct(swapped(MATCH, "match")))
        self.assertFalse(item._is_correct(all_wrong(MATCH, "match")))
        self.assertFalse(item._is_correct("1/2=0,5|1/4=0,25|3/4=0,75"), "a pair missing is wrong")
        self.assertEqual(item._parts_right(MATCH, MATCH), [0, 1, 2, 3])
        self.assertEqual(item._parts_right(MATCH, swapped(MATCH, "match")), [2, 3])
        self.assertEqual(item._parts_right(MATCH, "3/5=0,6|1/2=0,5"), [0, 3], "indices of the left labels")
        self.assertEqual(item._parts_right(MATCH, all_wrong(MATCH, "match")), [])
        self.assertEqual(self.tdeck.item_ids.filtered(lambda i: i.key == "m2").answer, "1/2=50 %|1/4=25 %|1/5=20 %")

    def test_other_modes_unchanged(self):
        item = self.item("7x8")
        self.assertEqual(item._parts_right("56", "56"), [])
        self.assertTrue(item._is_correct("056"))

    @mute_logger("odoo.sql_db")
    def test_bad_answers_refused(self):
        base = {"unit_id": self.tunit.id, "prompt": "x"}
        for key, mode, answer in [("b1", "order", "a|b"), ("b2", "order", "a|a|b"), ("b3", "order", "a|b=c|d"),
                                  ("b4", "match", "b=1|a=2|c=3"), ("b5", "match", "a=1|b=1|c=3"),
                                  ("b6", "match", "a=1|b|c=3"), ("b7", "order", "12"), ("b8", "match", "a|b|c")]:
            with self.subTest(answer=answer), self.assertRaises(ValidationError):
                self.PItem.create(dict(base, key=key, answer_mode=mode, answer=answer))
        with self.assertRaises(ValidationError):
            self.env["homeschool.practice.item.variant"].create({"item_id": self.o1.id, "prompt": "x", "answer": "a|b"})
        self.env["homeschool.practice.item.variant"].create({"item_id": self.o1.id, "prompt": "y", "answer": "a|b|c"})

    def test_generator_mode_must_fit(self):
        with self.assertRaises(ValidationError):
            self.o1.write({"generator": "math_fractions.match_fdp", "generator_params": "to=decimal"})
        self.o1.write({"generator": "math_fractions.order_tiles", "generator_params": "family=bench"})


@tagged("post_install", "-at_install")
class TestBoardAndQueue(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tdeck, cls.tunit = tile_deck(cls.env)

    def setUp(self):
        super().setUp()
        self.tunit.action_unlock(self.student)

    def start(self):
        return self.Session._start(self.student, self.tdeck, kind="unit", unit=self.tunit)

    def test_layout_drawn_once_per_position(self):
        s = self.start()
        seen_modes = set()
        while s._current_item():
            item = s._current_item()
            v = s._shown_version()
            self.assertEqual(s._shown_version(), v, "the same position shows the same board again")
            answer = v["answer"]
            self.assertFalse(core.tile_problems(item.answer_mode, answer), "the answer is canonical")
            if item.answer_mode == "order":
                want = answer.split("|")
                self.assertEqual(sorted(v["tiles"]), sorted(want))
                self.assertNotEqual(v["tiles"], want, "never shown in the right order")
                self.assertEqual(len(set(want)), len(want))
                self.assertNotIn("left", v)
            else:
                pairs = core.parse_pairs(answer)
                self.assertEqual(v["left"], [l for l, _r in pairs])
                self.assertEqual(sorted(v["right"]), sorted(r for _l, r in pairs))
                self.assertEqual(len(set(v["right"])), len(v["right"]))
            seen_modes.add(item.answer_mode)
            attempt, _ev = s._answer(item, answer)
            self.assertTrue(attempt.correct)
            self.assertEqual(attempt.parts_right, ",".join(str(i) for i in range(len(answer.split("|")))))
            self.assertEqual(attempt.shown_options, "|".join(v.get("tiles") or v.get("right")))
        self.assertEqual(seen_modes, {"order", "match"})
        # the layout is a function of the position's seed: drawn again, the same
        rng1, rng2 = random.Random("x/1"), random.Random("x/1")
        self.assertEqual(self.Session._tile_layout("order", ORDER, rng1), self.Session._tile_layout("order", ORDER, rng2))
        self.assertEqual(self.Session._tile_layout("keypad", "12", rng1), {})

    def answer_current(self, s, kind):
        item = s._current_item()
        answer = s._shown_version()["answer"]
        given = {"right": answer, "partial": swapped(answer, item.answer_mode),
                 "zero": all_wrong(answer, item.answer_mode)}[kind]
        attempt, _ev = s._answer(item, given)
        return item, attempt

    def test_partial_miss_not_represented(self):
        s = self.start()
        q = s._queue()
        # the round brings a card back when it has fewer cards than its size
        s.queue = json.dumps(q + q[:1])
        item, attempt = self.answer_current(s, "partial")
        self.assertFalse(attempt.correct)
        self.assertTrue(attempt.parts_right, "some parts right")
        self.assertNotIn(item.id, s._queue()[s.position:], "a partly right card does not come back")
        self.assertEqual(json.loads(s.retries)[str(item.id)], 2, "its budget is spent: never a filler")
        row = self.mastery(item)
        self.assertEqual((row.miss_count, row.box), (1, 1), "it counts as a miss")
        # the rest of the round: the item never comes back
        while s._current_item():
            self.assertNotEqual(s._current_item(), item)
            self.answer_current(s, "right")

    def test_zero_right_miss_comes_back(self):
        s = self.start()
        item, attempt = self.answer_current(s, "zero")
        self.assertFalse(attempt.correct)
        self.assertFalse(attempt.parts_right)
        rest = s._queue()[s.position:]
        self.assertIn(item.id, rest)
        self.assertEqual(rest.index(item.id), 2, "two cards later, as any miss")

    def test_cap_still_holds(self):
        s = self.start()
        served = []
        while s._current_item() and len(served) < 100:
            item, _a = self.answer_current(s, "zero")
            served.append(item.id)
        self.assertFalse(s._current_item())
        self.assertLessEqual(len(served), s._ceiling())
        for item_id in set(served):
            self.assertLessEqual(served.count(item_id), 3)

    def test_correction_not_scored(self):
        s = self.start()
        item = s._current_item()
        answer = s._shown_version()["answer"]
        attempt, _ev = s._answer(item, swapped(answer, item.answer_mode))
        row = self.mastery(item)
        before = (row.box, row.miss_count, row.correct_count, row.state, row.due_on)
        xp = sum(self.Xp.search([("student_id", "=", self.student.id)]).mapped("amount"))
        n_attempts = len(s.attempt_ids)
        right, parts = s._correct(attempt, all_wrong(answer, item.answer_mode), correction_ms=500)
        self.assertFalse(right)
        self.assertEqual(parts, [])
        self.assertFalse(attempt.corrected)
        right, parts = s._correct(attempt, answer, correction_ms=4321, shown=True)
        self.assertTrue(right)
        self.assertEqual(parts, list(range(len(answer.split("|")))))
        self.assertTrue(attempt.corrected)
        self.assertEqual(attempt.correction_ms, 4321)
        self.assertTrue(attempt.correction_shown)
        self.assertFalse(attempt.correct, "the attempt stays a miss")
        s.invalidate_recordset()
        self.assertEqual(len(s.attempt_ids), n_attempts, "no second attempt")
        row.invalidate_recordset()
        self.assertEqual((row.box, row.miss_count, row.correct_count, row.state, row.due_on), before)
        self.assertEqual(sum(self.Xp.search([("student_id", "=", self.student.id)]).mapped("amount")), xp)
        # once corrected, the first timing stays
        s._correct(attempt, answer, correction_ms=9999)
        self.assertEqual(attempt.correction_ms, 4321)
        # a right answer, or another mode, is not corrected
        nxt = s._current_item()
        good, _ev = s._answer(nxt, s._shown_version()["answer"])
        with self.assertRaises(UserError):
            s._correct(good, "x")


@tagged("post_install", "-at_install")
class TestFirstContent(TransactionCase):

    def test_every_new_generator_is_varied(self):
        for set_name, keys in NEW_KEYS.items():
            report = {r["key"]: r for r in catalog.check_set(set_name, draws=250)}
            pats = catalog.patterns(set_name)
            cards = {c["key"]: c for c in catalog.cards(set_name)}
            for key in keys:
                r = report[key]
                self.assertIn(cards[key]["mode"], ("order", "match"), key)
                self.assertFalse(r["problems"], (key, r["problems"][:3]))
                self.assertGreaterEqual(r["generated"], catalog.TARGET_TILES, key)
                self.assertTrue(r["meets"], key)
                gen, params = pats[key]
                rng = random.Random("uc38/%s" % key)
                for _i in range(60):
                    v = core.realize(gen, params, rng)
                    self.assertEqual(v["mode"], cards[key]["mode"], key)
                    if v["mode"] == "order":
                        labels = core.parse_order(v["answer"])
                        self.assertEqual(len(labels), 4, key)
                        self.assertIn("du plus", v["prompt"], "a direction in the prompt")
                    else:
                        pairs = core.parse_pairs(v["answer"])
                        self.assertEqual(len(pairs), 4, key)
                        labels = [x for p in pairs for x in p]
                        self.assertLessEqual(max(len(r.split()) for _l, r in pairs), 8 if gen.startswith("math_geometry") else 3, key)
                    self.assertEqual(len(set(labels)), len(labels), (key, v["answer"]))
                    self.assertTrue(v["hint"], key)

    def test_order_values_all_different(self):
        from fractions import Fraction
        from odoo.addons.homeschool_practice.generators.math_fractions import ASC

        def value(label):
            label = label.replace(" ", " ")
            if label.endswith("%"):
                return Fraction(int(label[:-2]), 100)
            if "," in label:
                return Fraction(label.replace(",", "."))
            if "/" in label:
                a, b = label.split("/")
                return Fraction(int(a), int(b))
            return Fraction(label)
        for params, gen in [("family=den", "order_tiles"), ("family=num", "order_tiles"),
                            ("family=bench", "order_tiles"), ("family=mixed", "order_tiles"), ("", "order_fdp")]:
            rng = random.Random("values/%s" % params)
            for _i in range(200):
                v = core.realize("math_fractions.%s" % gen, params, rng)
                values = [value(lb) for lb in core.parse_order(v["answer"])]
                self.assertEqual(len(set(values)), 4, v["answer"])
                ascending = ASC in v["prompt"]
                self.assertEqual(values, sorted(values, reverse=not ascending), v)

    def test_match_pairs_are_right(self):
        from fractions import Fraction
        rng = random.Random("pairs")
        for to in ("decimal", "percent"):
            for _i in range(100):
                v = core.realize("math_fractions.match_fdp", "to=%s" % to, rng)
                for left, right in core.parse_pairs(v["answer"]):
                    a, b = left.split("/")
                    right = right.replace(" ", " ")
                    got = Fraction(int(right[:-2]), 100) if to == "percent" else Fraction(right.replace(",", "."))
                    self.assertEqual(Fraction(int(a), int(b)), got, v["answer"])
        for _i in range(100):
            v = core.realize("math_fractions.match_equivalent", "", rng)
            for left, right in core.parse_pairs(v["answer"]):
                self.assertEqual(Fraction(*map(int, left.split("/"))), Fraction(*map(int, right.split("/"))))
                self.assertNotEqual(left, right)
        from odoo.addons.homeschool_practice.generators.fr_conjugaison import MATCH_IRREGULAR, MATCH_REGULAR
        self.assertGreaterEqual(len(set(MATCH_IRREGULAR + MATCH_REGULAR)), 30)
        for _i in range(100):
            v = core.realize("fr_conjugaison.match_inf", "", rng)
            infs = [r for _l, r in core.parse_pairs(v["answer"])]
            self.assertEqual(len(set(infs)), 4, "never two forms of the same verb")


@tagged("post_install", "-at_install")
class TestSeeding(PracticeCase):
    """The upgrade adds the new cards to every family's loaded decks (task 137)."""

    def test_seed_cards_everywhere(self):
        Deck = self.Deck
        other = self.env["res.company"].create({"name": "Other family (test)"})
        Deck.action_load_math()
        Deck.with_company(other).action_load_math()
        Deck.action_load_grammar_fr()
        decks = Deck.search([("name", "in", ("Les fractions", "La géométrie", "Conjugaison"))])
        self.assertEqual(set(decks.company_id.ids), {self.env.company.id, other.id})
        new = [k for keys in NEW_KEYS.values() for k in keys]
        items = self.PItem.search([("key", "in", new), ("deck_id", "in", decks.ids)])
        self.assertEqual(len(items), len(new) + 13, "a fresh load brings the new cards (conjugaison: one family)")
        self.assertEqual(set(items.mapped("answer_mode")), {"order", "match"})
        self.assertTrue(all(items.mapped("generator")))
        # an older database: the new cards are not there yet, a learner has the unit unlocked
        fractions = decks.filtered(lambda d: d.name == "Les fractions" and d.company_id == self.env.company)
        unit = fractions.unit_ids.filtered(lambda u: u.name == "Ordonner des fractions")
        items.unlink()
        unit.action_unlock(self.student)
        before = self.Mastery.search_count([("student_id", "=", self.student.id), ("unit_id", "=", unit.id)])
        created = self.seed_all()
        self.assertEqual(len(created), len(new) + 13)
        self.assertEqual(len(created.filtered(lambda i: i.company_id == other)), 13)
        for item in created:
            self.assertTrue(item.generator, item.key)
            self.assertTrue(item.hint, item.key)
            self.assertTrue(item.variant_ids, "version #1")
        rows = self.Mastery.search([("student_id", "=", self.student.id), ("unit_id", "=", unit.id)])
        self.assertEqual(len(rows) - before, 4, "introduced to the learner: the unit is taught")
        self.assertEqual(set(rows.item_id.mapped("key")) & set(new), {"or-15", "or-16", "or-17", "or-18"})
        self.assertFalse(self.seed_all(), "idempotent")

    def seed_all(self):
        created = self.PItem
        for set_name, keys in NEW_KEYS.items():
            created |= self.Deck._seed_cards("homeschool_practice/data/%s_units.csv" % set_name,
                                             "homeschool_practice/data/%s_cards.csv" % set_name, keys)
        return created


@tagged("post_install", "-at_install")
class TestTileApi(PracticeHttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tdeck, cls.tunit = tile_deck(cls.env)
        cls.tunit.action_unlock(cls.student)

    def login(self):
        self.authenticate("hs_learner", "hs_learner")

    def test_labels_in_french(self):
        self.login()
        labels = self.call("/home")["labels"]
        self.assertEqual((labels["verify"], labels["show_me"], labels["how_to_play"], labels["next"]),
                         ("Vérifier", "Montre-moi", "Comment jouer", "Suivant"))
        self.assertTrue(labels["tip_order"].startswith("Glisse"), labels["tip_order"])
        self.assertTrue(labels["tip_match"].startswith("Glisse"), labels["tip_match"])
        self.assertTrue(labels["fix_red"].startswith("Corrige"), labels["fix_red"])

    def test_payload_answer_and_correct(self):
        self.login()
        res = self.call("/session/start", deck_id=self.tdeck.id, unit_ids=[self.tunit.id])
        session = self.env["homeschool.practice.session"].browse(res["session_id"])
        item = res["item"]
        tips = {}
        corrected = False
        guard = 0
        while item and guard < 12:
            guard += 1
            mode = item["answer_mode"]
            self.assertIn(mode, ("order", "match"))
            self.assertFalse(set(item) & FORBIDDEN_KEYS, set(item) & FORBIDDEN_KEYS)
            if mode == "order":
                self.assertEqual(sorted(item["tiles"]), sorted(item["answer"].split("|")))
                self.assertNotIn("left", item)
            else:
                self.assertEqual(item["left"], [l for l, _r in core.parse_pairs(item["answer"])])
                self.assertEqual(sorted(item["right"]), sorted(r for _l, r in core.parse_pairs(item["answer"])))
                self.assertNotIn("tiles", item)
            self.assertIn("tip", item)
            tips.setdefault(mode, []).append(item["tip"])
            given = item["answer"] if corrected else swapped(item["answer"], mode)
            self.assertGreater(len(given), 0)
            out = self.call("/session/answer", session_id=res["session_id"], item_id=item["item_id"], given=given,
                            first_touch_ms=700, submit_ms=5000)
            self.assertFalse(set(out) & FORBIDDEN_KEYS)
            if not corrected:
                self.assertFalse(out["correct"])
                self.assertEqual(out["parts_right"], list(range(2, len(item["answer"].split("|")))))
                attempt = session.attempt_ids.sorted("id")[-1]
                self.assertEqual(attempt.given, given, "a long tile answer is kept whole")
                fix = self.call("/session/correct", session_id=res["session_id"], item_id=item["item_id"],
                                given=item["answer"], correction_ms=3000, shown=False)
                self.assertEqual(fix["correct"], True)
                self.assertFalse(set(fix) & FORBIDDEN_KEYS)
                self.assertTrue(attempt.corrected)
                corrected = True
            else:
                self.assertTrue(out["correct"])
                self.assertNotIn("parts_right", out)
            item = out.get("next")
        for mode, seen in tips.items():
            self.assertEqual(seen[0], True, "the tip, the first time")
            self.assertFalse(any(seen[1:]), "never again")
        self.assertEqual(set(self.student.practice_tips_seen.split(",")), set(tips))

    def test_script_and_style(self):
        js = self.url_open("/homeschool_practice/static/src/js/practice.js").text
        self.assertNotIn("setInterval", js)
        board = js[js.index("function tileBoard("):js.index("// --- end of the tile board")]
        for word in ('"pointerdown"', '"pointermove"', '"pointerup"', "elementFromPoint", "L.verify", "L.show_me",
                     "L.how_to_play", '"/session/correct"', "partsRight(item, given())"):
            self.assertIn(word, board, word)
        for word in ("setInterval", "countdown", "seconds", "toFixed"):  # client_ts (a Date) is sent, never shown
            self.assertNotIn(word, board, word)
        css = self.url_open("/homeschool_practice/static/src/css/practice.css").text
        self.assertRegex(css, r"\.hp-board\s*\{[^}]*touch-action:\s*none")
        self.assertRegex(css, r"\.hp-tile\s*\{[^}]*min-height:\s*(5[6-9]|[6-9]\d)px")
        self.assertIn(".hp-slot.is-right", css)
        self.assertIn(".hp-slot.is-wrong", css)
