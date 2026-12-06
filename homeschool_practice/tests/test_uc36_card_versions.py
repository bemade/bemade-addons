# -*- coding: utf-8 -*-
"""UC-36 — A card is a pattern with fresh versions; a smarter round planner (task 135).

Acceptance criteria
-------------------
1. An item's versions are its authored variants (its own content is version #1, created
   with the item) and, when it names a ``generator``, any number of generated ones. A deck
   whose cards have one version each (the times tables) or a daily deck keeps the classic
   planner, unchanged.
2. Each showing draws a version the learner has not seen in his last K showings of the item
   (K = min(5, versions − 1)); the first time he meets the item, the original card. The
   attempt stores what was shown (version, prompt, answer, choices) and ``correct`` is judged
   against the **shown** answer. The API serves that version and, on a miss, returns its
   answer and hint.
3. Varied decks: an item answered right at its last showing less than 2 days ago and not
   due is not served while other items are available; a unit round tops up from the
   deck's other unlocked units before it brings a cooled item back; a round never repeats
   an item while the deck has other unlocked items; with a pool smaller than the round, a
   repeated item shows another version.
4. Two consecutive rounds of the same unit share at most 2 identical shown prompts (fixed
   seed, many rounds; the measured overlap is logged).
5. « Bizarre ? »: after answering only (the API refuses a card not answered in the
   session), one report per answer with the exact shown text; no effect on scoring.
6. Migration helpers: « prédicat » → « groupe verbe » (idempotent); version #1 for items
   without versions.
"""
import importlib.util
import json
import logging
import os
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from ..generators import core
from ..models.terminology import rename_predicate
from .common import API, PracticeCase, PracticeHttpCase

_logger = logging.getLogger(__name__)


def _sum(rng, p):
    """A test pattern: « a + b », a fixed by the card, b drawn (50 versions)."""
    a, b = int(p.get("a", 1)), rng.randint(1, 50)
    return {"prompt": "%s + %s" % (a, b), "answer": str(a + b), "hint": "Count %s more." % b}


def _pick(rng, p):
    word = rng.choice(["chat", "chien", "lapin", "renard", "hibou", "cheval", "ours", "loup", "tortue",
                       "souris", "vache", "poule", "canard", "mouton", "chèvre"])
    return {"prompt": "Le nom : « le %s dort »" % word,
            "options": [("le", False), (word, True), ("dort", False)]}


if "test_uc36.sum" not in core.REGISTRY:
    core.register("test_uc36.sum")(_sum)
    core.register("test_uc36.pick")(_pick)


class VariedCase(PracticeCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vdeck = cls.Deck.create({"name": "Sums", "max_new_per_session": 10, "intro_size": 10})
        cls.u1 = cls.Unit.create({"deck_id": cls.vdeck.id, "name": "Sums 1", "sequence": 1})
        cls.u2 = cls.Unit.create({"deck_id": cls.vdeck.id, "name": "Sums 2", "sequence": 2})
        for unit, start in ((cls.u1, 0), (cls.u2, 100)):
            for i in range(16):
                a = start + i
                cls.PItem.create({"unit_id": unit.id, "key": "s%s" % a, "step": i, "prompt": "%s + 1" % a,
                                  "answer": str(a + 1), "answer_mode": "keypad",
                                  "generator": "test_uc36.sum", "generator_params": "a=%s" % a})

    def round(self, unit=None, kind=None, deck=None):
        """One round answered right (the shown answer); returns the shown prompts."""
        s = self.Session._start(self.student, deck or self.vdeck, kind=kind or ("unit" if unit else "review"),
                                unit=unit)
        shown = []
        while s._current_item():
            v = s._shown_version()
            shown.append(v["prompt"])
            s._answer(s._current_item(), v["answer"], first_touch_ms=900, submit_ms=1300)
        s._finish()
        return s, shown

    def age(self, days):
        """Every seen mastery row of the learner was seen ``days`` ago."""
        rows = self.Mastery.search([("student_id", "=", self.student.id), ("last_seen", "!=", False)])
        rows.write({"last_seen": fields.Datetime.now() - timedelta(days=days)})


@tagged("post_install", "-at_install")
class TestCardVersions(VariedCase):

    def test_original_is_version_one(self):
        item = self.vdeck.item_ids[0]
        self.assertEqual(len(item.variant_ids), 1)
        self.assertEqual((item.variant_ids.source, item.variant_ids.prompt), ("original", item.prompt))
        table = self.item("7x8")
        self.assertEqual(table.variant_ids.prompt, "7 × 8")
        self.assertFalse(self.deck._varied(), "the times tables keep the classic planner")
        self.assertTrue(self.vdeck._varied())
        self.vdeck.quest_daily = True
        self.assertFalse(self.vdeck._varied(), "a daily deck never counts as varied")

    def test_first_showing_original_then_fresh(self):
        self.u1.action_unlock(self.student)
        item = self.u1.item_ids.sorted("step")[0]
        rng = __import__("random").Random(1)
        self.assertEqual(item._draw_version(self.student, rng)["prompt"], item.prompt)
        _s, shown = self.round(unit=self.u1)
        self.assertIn(item.prompt, shown)
        seen = set()
        for _i in range(6):
            v = item._draw_version(self.student, rng)
            seen.add(v["prompt"])
        self.assertGreater(len(seen), 1)

    def test_recent_versions_avoided(self):
        items = self.u1.item_ids
        authored = self.Unit.create({"deck_id": self.vdeck.id, "name": "Authored", "sequence": 3})
        card = self.PItem.create({"unit_id": authored.id, "key": "au1", "prompt": "un", "answer": "1",
                                  "answer_mode": "keypad"})
        for i, word in enumerate(["deux", "trois", "quatre"], start=2):
            self.env["homeschool.practice.item.variant"].create(
                {"item_id": card.id, "prompt": word, "answer": str(i)})
        authored.action_unlock(self.student)
        self.assertTrue(card._varies())
        prompts = []
        for _i in range(8):
            s = self.Session._start(self.student, self.vdeck, kind="free", units=authored)
            v = s._shown_version()
            prompts.append(v["prompt"])
            attempt = s._answer(card, v["answer"])[0]
            self.assertTrue(attempt.correct)
            self.assertEqual((attempt.shown_prompt, attempt.version_key), (v["prompt"], v["key"]))
        # 4 versions: K = 3, so any 4 consecutive showings are all different
        for i in range(len(prompts) - 3):
            self.assertEqual(len(set(prompts[i:i + 4])), 4, prompts)
        self.assertTrue(items)

    def test_correct_against_the_shown_version(self):
        self.u1.action_unlock(self.student)
        self.round(unit=self.u1)
        self.age(3)
        s = self.Session._start(self.student, self.vdeck, kind="unit", unit=self.u1)
        v = s._shown_version()
        item = s._current_item()
        self.assertNotEqual(v["answer"], item.answer, "a generated version with its own answer")
        attempt = s._answer(item, item.answer)[0]
        self.assertFalse(attempt.correct, "the item's own answer is wrong for this version")
        self.assertEqual(attempt.shown_answer, v["answer"])
        v2 = s._shown_version()
        self.assertTrue(s._answer(s._current_item(), v2["answer"])[0].correct)

    def test_classic_deck_unchanged(self):
        """Tables: no cooldown, the classic order (due first)."""
        self.t7.action_unlock(self.student)
        self.run_session(unit=self.t7)
        s = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        self.assertEqual(len(s._queue()), 10)
        served = self.PItem.browse(s._queue())
        self.assertTrue(served & self.Mastery.search([("student_id", "=", self.student.id),
                                                      ("last_correct", "=", True)]).item_id,
                        "the tables serve items answered right minutes ago (no cooldown)")


@tagged("post_install", "-at_install")
class TestVariedPlanner(VariedCase):

    def test_cooldown(self):
        self.u1.action_unlock(self.student)
        self.u1._introduce(self.student, 16)
        _s, _shown = self.round(unit=self.u1)
        right = self.Mastery.search([("student_id", "=", self.student.id), ("last_correct", "=", True)])
        self.assertEqual(len(right), 10)
        s = self.Session._start(self.student, self.vdeck, kind="unit", unit=self.u1)
        queue = self.PItem.browse(s._queue())
        fresh = self.u1.item_ids - right.item_id
        self.assertTrue(fresh <= queue, "the 6 not yet seen come first")
        self.assertEqual(len(queue & right.item_id), 4, "then cooled ones, only to fill the round")
        # with another unit unlocked, the round tops up from it instead
        self.u2.action_unlock(self.student)
        s = self.Session._start(self.student, self.vdeck, kind="unit", unit=self.u1)
        queue = self.PItem.browse(s._queue())
        self.assertFalse(queue & right.item_id, "no item answered right minutes ago while others wait")
        # two days later the cooldown is over
        self.age(2)
        right.write({"due_on": fields.Date.today() + timedelta(days=5)})
        s = self.Session._start(self.student, self.vdeck, kind="review")
        self.assertTrue(self.PItem.browse(s._queue()) & right.item_id)

    def test_due_beats_cooldown(self):
        self.u1.action_unlock(self.student)
        _s, _shown = self.round(unit=self.u1)
        right = self.Mastery.search([("student_id", "=", self.student.id), ("last_correct", "=", True)])
        right[:3].write({"due_on": fields.Date.today() - timedelta(days=1)})
        s = self.Session._start(self.student, self.vdeck, kind="unit", unit=self.u1)
        self.assertTrue(right[:3].item_id <= self.PItem.browse(s._queue()))

    def test_no_repeat_in_round_while_others_exist(self):
        self.u1.action_unlock(self.student)
        self.u2.action_unlock(self.student)
        for _i in range(4):
            s, _shown = self.round(unit=self.u1)
            ids = s.attempt_ids.item_id.ids
            self.assertEqual(len(ids), len(set(ids)), "no card twice in a round")
            ids = json.loads(s.queue)
            self.assertEqual(len(ids), len(set(ids)))

    def test_small_pool_repeats_with_other_versions(self):
        small = self.Deck.create({"name": "Small sums", "max_new_per_session": 10, "intro_size": 10})
        unit = self.Unit.create({"deck_id": small.id, "name": "Three", "sequence": 1})
        for a in range(3):
            self.PItem.create({"unit_id": unit.id, "key": "t%s" % a, "step": a, "prompt": "%s + 1" % a,
                               "answer": str(a + 1), "answer_mode": "keypad",
                               "generator": "test_uc36.sum", "generator_params": "a=%s" % a})
        unit.action_unlock(self.student)
        self.round(unit=unit, deck=small)
        s, shown = self.round(unit=unit, deck=small)
        self.assertEqual(len(shown), 10)
        self.assertEqual(len(set(s.attempt_ids.item_id.ids)), 3)
        self.assertGreaterEqual(len(set(shown)), 9, "a repeated card shows another version: %s" % shown)
        self.assertTrue(all(a != b for a, b in zip(json.loads(s.queue), json.loads(s.queue)[1:])))

    def test_overlap_between_consecutive_rounds(self):
        """Many rounds of one unit over 20 days (2 a day): consecutive rounds share at most 2
        identical shown prompts."""
        self.u1.action_unlock(self.student)
        previous, worst, total = None, 0, []
        for day in range(20):
            for _r in range(2):
                _s, shown = self.round(unit=self.u1)
                if previous is not None:
                    overlap = len(set(previous) & set(shown))
                    total.append(overlap)
                    worst = max(worst, overlap)
                previous = shown
            self.age(1)
            rows = self.Mastery.search([("student_id", "=", self.student.id)])
            for r in rows.filtered(lambda r: r.due_on):
                r.due_on = r.due_on - timedelta(days=1)
        _logger.info("UC-36 overlap between consecutive rounds: max %s, mean %.2f over %s pairs",
                     worst, sum(total) / len(total), len(total))
        self.assertLessEqual(worst, 2)


@tagged("post_install", "-at_install")
class TestShippedDeckOverlap(PracticeCase):

    def test_grammar_unit_overlap(self):
        """The same measure on a shipped French unit (« Le verbe »)."""
        self.Deck.action_load_grammar_fr()
        unit = self.Unit.search([("name", "=", "Le verbe")], limit=1)
        unit.action_unlock(self.student)
        previous, worst = None, 0
        for _day in range(8):
            for _r in range(2):
                s = self.Session._start(self.student, unit.deck_id, kind="unit", unit=unit)
                shown = []
                while s._current_item():
                    v = s._shown_version()
                    shown.append(v["prompt"])
                    s._answer(s._current_item(), v["answer"], first_touch_ms=900, submit_ms=1300)
                s._finish()
                if previous is not None:
                    worst = max(worst, len(set(previous) & set(shown)))
                previous = shown
            rows = self.Mastery.search([("student_id", "=", self.student.id), ("last_seen", "!=", False)])
            rows.write({"last_seen": fields.Datetime.now() - timedelta(days=1)})
        _logger.info("UC-36 overlap on « Le verbe »: max %s", worst)
        self.assertLessEqual(worst, 2)


@tagged("post_install", "-at_install")
class TestReportApi(PracticeHttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        deck = cls.env["homeschool.practice.deck"].create({"name": "Sums", "max_new_per_session": 10})
        unit = cls.env["homeschool.practice.unit"].create({"deck_id": deck.id, "name": "Sums", "sequence": 1})
        for i in range(12):
            cls.env["homeschool.practice.item"].create({
                "unit_id": unit.id, "key": "r%s" % i, "step": i, "prompt": "%s + 1" % i, "answer": str(i + 1),
                "answer_mode": "keypad", "generator": "test_uc36.sum", "generator_params": "a=%s" % i})
        unit.action_unlock(cls.student)
        cls.vdeck = deck

    def test_report_after_answer_only(self):
        self.authenticate("hs_learner", "hs_learner")
        labels = self.call("/home")["labels"]
        self.assertEqual((labels["odd"], labels["thanks"]), ("Bizarre ?", "Merci !"))
        res = self.call("/session/start", deck_id=self.vdeck.id)
        item = res["item"]
        with mute_logger("odoo.http"):
            r = self.url_open(API + "/session/report", data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": {
                "session_id": res["session_id"], "item_id": item["item_id"]}}), headers={"Content-Type": "application/json"})
        self.assertIn("error", r.json(), "a card not answered yet can't be reported")
        session = self.env["homeschool.practice.session"].browse(res["session_id"])
        before = (session.correct_count, session.item_count)
        out = self.call("/session/answer", session_id=res["session_id"], item_id=item["item_id"],
                        given="999", first_touch_ms=900, submit_ms=1200)
        self.assertFalse(out["correct"])
        self.assertEqual(out["expected"], item["answer"], "the expected answer is the shown version's")
        self.call("/session/report", session_id=res["session_id"], item_id=item["item_id"])
        self.call("/session/report", session_id=res["session_id"], item_id=item["item_id"])
        reports = self.env["homeschool.practice.report"].search([("student_id", "=", self.student.id)])
        self.assertEqual(len(reports), 1, "one report per answer")
        self.assertEqual((reports.prompt, reports.answer, reports.given, reports.state),
                         (item["prompt"], item["answer"], "999", "new"))
        session.invalidate_recordset()
        self.assertEqual((session.correct_count, session.item_count), (before[0], before[1] + 1),
                         "reporting changes nothing in the scoring")
        js = self.url_open("/homeschool_practice/static/src/js/practice.js").text
        self.assertIn("/session/report", js)

    def test_payload_is_the_shown_version(self):
        self.authenticate("hs_learner", "hs_learner")
        res = self.call("/session/start", deck_id=self.vdeck.id)
        session = self.env["homeschool.practice.session"].browse(res["session_id"])
        v = session._shown_version()
        self.assertEqual((res["item"]["prompt"], res["item"]["answer"]), (v["prompt"], v["answer"]))
        out = self.call("/session/answer", session_id=res["session_id"], item_id=res["item"]["item_id"],
                        given=v["answer"], first_touch_ms=900, submit_ms=1200)
        self.assertTrue(out["correct"])


@tagged("post_install", "-at_install")
class TestMigrationHelpers(PracticeCase):

    def test_rename_predicate(self):
        cases = {
            "Sujet, prédicat, complément de phrase": "Sujet, groupe verbe, complément de phrase",
            "Le prédicat : « Mon frère joue. »": "Le groupe verbe : « Mon frère joue. »",
            "prédicat": "groupe verbe",
            "Le groupe du verbe : « mange une pomme »": "Le groupe verbe : « mange une pomme »",
            "Quel groupe du verbe a seulement un verbe ?": "Quel groupe verbe a seulement un verbe ?",
            "Sujet : C'est… qui. Prédicat : le groupe du verbe. Complément": "Sujet : C'est… qui. Groupe verbe : ce qu'on en dit. Complément",
            "Le groupe du verbe joue le rôle de prédicat.": "Le groupe verbe, c'est ce qu'on dit du sujet.",
            "Dans une phrase, le groupe du verbe joue le rôle de…": "Dans une phrase, ce qu'on dit du sujet, c'est…",
        }
        for old, new in cases.items():
            self.assertEqual(rename_predicate(old), new)
            self.assertEqual(rename_predicate(new), new, "idempotent")

    def test_migration_renames_loaded_cards(self):
        self.Deck.action_load_grammar_fr()
        unit = self.Unit.search([("name", "=", "Sujet, groupe verbe, complément de phrase")])
        self.assertTrue(unit)
        item = unit.item_ids.filtered(lambda i: i.key == "spc-04")
        # a database loaded before the rename
        unit.name = "Sujet, prédicat, complément de phrase"
        item.write({"answer": "prédicat"})
        item.choice_ids.filtered("correct").label = "prédicat"
        path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "migrations", "19.0.3.0.0", "post-migrate.py")
        spec = importlib.util.spec_from_file_location("hp_migrate_19_0_3", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        self.env.flush_all()
        self.assertGreaterEqual(mod.rename(self.env.cr), 3)
        self.env.invalidate_all()
        self.assertEqual(unit.name, "Sujet, groupe verbe, complément de phrase")
        self.assertEqual(item.answer, "groupe verbe")
        self.assertEqual(item.choice_ids.filtered("correct").label, "groupe verbe")
        self.assertEqual(mod.rename(self.env.cr), 0, "idempotent")
        # version #1 for an item that has none, kept once
        self.env["homeschool.practice.item.variant"].search([("item_id", "=", item.id)]).unlink()
        self.assertEqual(item._ensure_original_variant(), item)
        self.assertFalse(item._ensure_original_variant())
