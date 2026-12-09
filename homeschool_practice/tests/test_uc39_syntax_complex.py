# -*- coding: utf-8 -*-
"""UC-39 — Syntax on more complex sentences (task 136).

Acceptance criteria
-------------------
1. « Syntaxe et ponctuation » has a unit « Des phrases plus complexes », right after « Le
   complément de phrase », with an intro (the three tests on one long sentence), the
   curriculum links of « Sujet, groupe verbe, complément de phrase », and 14 choices cards,
   each drawn by a generator. Like every concept unit it is locked until a parent marks the
   lesson given; unlocking it introduces its first cards.
2. Its cards cover the five sentence types (expanded subject, pronoun subject, inverted
   subject, compléments de phrase at the start, two clauses) and the four card kinds (le
   sujet, le groupe verbe, le complément de phrase, the pronoun of the subject).
3. Every drawn version (200 per card, fixed seed) has 4 distinct choices, exactly one right,
   and balanced choices: a multi-word answer is never the only multi-word choice, the
   lengths stay within a sane ratio, and the right one is not mostly the longest.
4. Agreement is right by construction: determiner / noun / adjective in gender and number
   (elision: l'amie, cet oncle, mon amie), subject–verb, the participle with « être ».
5. The hand bank parses: every marked sentence gives back its sentence, an inverted
   sentence has a complément de phrase, a verb (present and imparfait) and a subject; a
   two-clause sentence names each clause's verb exactly once, so the prompt is unambiguous.
6. An upgrade adds the unit (locked) and its cards to every family's loaded copy of the
   deck, with the sibling unit's curriculum links; idempotent.
7. Synthetic content only.
"""
import importlib.util
import os
import random
import re

from odoo import fields
from odoo.tests import TransactionCase, tagged

from ..generators import core
from ..generators import fr_syntaxe_complexe as cx
from .common import PracticeCase

ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNIT = "Des phrases plus complexes"
DECK = "Syntaxe et ponctuation"
KEYS = ["spx-%02d" % i for i in range(1, 15)]
CARDS = {  # key: (generator, params, sentence type, card kind)
    "spx-01": ("cx_t1", "ask=sujet subj=adj", "T1", "sujet"),
    "spx-02": ("cx_t1", "ask=sujet subj=cdn", "T1", "sujet"),
    "spx-03": ("cx_t1", "ask=pronom", "T1", "pronom"),
    "spx-04": ("cx_t1", "ask=gv", "T1", "gv"),
    "spx-05": ("cx_t1", "ask=sujet subj=rel", "T1", "sujet"),
    "spx-06": ("cx_t2", "ask=sujet", "T2", "sujet"),
    "spx-07": ("cx_t2", "ask=cp", "T2", "cp"),
    "spx-08": ("cx_t4", "ask=cp", "T4", "cp"),
    "spx-09": ("cx_t4", "ask=sujet", "T4", "sujet"),
    "spx-10": ("cx_t4", "ask=gv", "T4", "gv"),
    "spx-11": ("cx_t3", "ask=sujet", "T3", "sujet"),
    "spx-12": ("cx_t3", "ask=cp", "T3", "cp"),
    "spx-13": ("cx_t5", "ask=sujet", "T5", "sujet"),
    "spx-14": ("cx_t5", "ask=pronom", "T5", "pronom"),
}


def draws(gen, params, n=200, seed="uc39"):
    rng = random.Random("%s/%s/%s" % (seed, gen, params))
    return [core.realize("fr_syntaxe." + gen, params, rng) for _i in range(n)]


@tagged("post_install", "-at_install")
class TestUnit(PracticeCase):

    def load(self):
        self.Deck.action_load_grammar_fr()
        deck = self.Deck.search([("name", "=", DECK), ("company_id", "=", self.env.company.id)])
        return deck, deck.unit_ids.filtered(lambda u: u.name == UNIT)

    def test_unit_after_the_syntax_units(self):
        sibling = self.env["homeschool.item"].create({
            "code": "FLE-E-SYN-C-I.1.a", "name": "sujet (test)", "subject_id": self.fle.id})
        deck, unit = self.load()
        self.assertEqual(len(unit), 1)
        names = deck.unit_ids.mapped("name")
        self.assertEqual(names.index(UNIT), names.index("Le complément de phrase") + 1)
        self.assertEqual(names[:3], ["Sujet, groupe verbe, complément de phrase", "Le complément de phrase", UNIT])
        self.assertIn("C'est… qui", unit.intro)
        self.assertIn("la sœur de mon meilleur ami", unit.intro)
        first = deck.unit_ids.filtered(lambda u: u.name == "Sujet, groupe verbe, complément de phrase")
        self.assertEqual(unit.curriculum_item_ids, first.curriculum_item_ids)
        self.assertIn(sibling, unit.curriculum_item_ids)

    def test_cards(self):
        _deck, unit = self.load()
        items = unit.item_ids
        self.assertEqual(sorted(items.mapped("key")), KEYS)
        for item in items:
            gen, params, _type, _kind = CARDS[item.key]
            self.assertEqual(item.answer_mode, "choices", item.key)
            self.assertEqual(len(item.choice_ids), 4, item.key)
            self.assertEqual(item.answer, item.choice_ids.filtered("correct").label, item.key)
            self.assertEqual((item.generator, item.generator_params), ("fr_syntaxe." + gen, params), item.key)
            self.assertTrue(item.hint, item.key)
        self.assertEqual({c[2] for c in CARDS.values()}, {"T1", "T2", "T3", "T4", "T5"})
        self.assertEqual({c[3] for c in CARDS.values()}, {"sujet", "gv", "cp", "pronom"})

    def test_locked_until_the_lesson(self):
        _deck, unit = self.load()
        self.assertFalse(unit._unlocked_for(self.student))
        self.assertFalse(self.Mastery.search([("student_id", "=", self.student.id), ("unit_id", "=", unit.id)]))
        unit.action_unlock(self.student)
        self.assertEqual(unit._unlocked_for(self.student), unit)
        rows = self.Mastery.search([("student_id", "=", self.student.id), ("unit_id", "=", unit.id)])
        self.assertTrue(rows, "the lesson given: its first cards are introduced")
        self.assertFalse(unit._unlocked_for(self.student_b))

    def test_a_session_draws_fresh_versions(self):
        deck, unit = self.load()
        unit.action_unlock(self.student)
        session = self.Session._start(self.student, deck, kind="unit", unit=unit, input_type="touch")
        self.assertTrue(session._current_item())
        self.assertEqual(session._current_item().unit_id, unit)

    def test_synthetic(self):
        _deck, unit = self.load()
        texts = " ".join(unit.item_ids.mapped(lambda i: "%s %s" % (i.prompt, i.hint))) + unit.intro
        sources = []
        for path in ("generators/fr_syntaxe_complexe.py", "generators/data/fr_syntaxe_complexe.csv"):
            with open(os.path.join(ADDON, path), encoding="utf-8") as f:
                sources.append(f.read())
        for name in ("Felix", "Félix", "Josée"):
            self.assertNotIn(name, texts)
            for src in sources:
                self.assertNotIn(name, src)


@tagged("post_install", "-at_install")
class TestUpgrade(PracticeCase):
    """The 19.0.3.3.0 post-migrate adds the unit to every family's loaded deck."""

    def migrate(self):
        path = os.path.join(ADDON, "migrations", "19.0.3.3.0", "post-migrate.py")
        spec = importlib.util.spec_from_file_location("hp_post_migrate_19_0_3_3_0", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, "19.0.3.2.0")
        self.env.invalidate_all()

    def test_every_family_gets_the_unit(self):
        Deck = self.Deck
        Deck.action_load_grammar_fr()
        Deck.with_company(self.company_b).action_load_grammar_fr()
        decks = Deck.search([("name", "=", DECK)])
        self.assertEqual(set(decks.company_id.ids), {self.company.id, self.company_b.id})
        # an older database: no such unit yet; the first family linked its sujet unit by hand
        decks.unit_ids.filtered(lambda u: u.name == UNIT).unlink()
        extra = self.env["homeschool.item"].create({
            "code": "TEST-SYN-1", "name": "sujet (lien manuel)", "subject_id": self.fle.id})
        mine = decks.filtered(lambda d: d.company_id == self.company)
        first = mine.unit_ids.filtered(lambda u: u.name == "Sujet, groupe verbe, complément de phrase")
        first.curriculum_item_ids = [fields.Command.link(extra.id)]
        self.migrate()
        for deck in decks:
            unit = deck.unit_ids.filtered(lambda u: u.name == UNIT)
            self.assertEqual(len(unit), 1, deck.company_id.name)
            names = deck.unit_ids.mapped("name")
            self.assertEqual(names.index(UNIT), names.index("Le complément de phrase") + 1)
            self.assertEqual(sorted(unit.item_ids.mapped("key")), KEYS)
            self.assertTrue(all(unit.item_ids.mapped("generator")))
            self.assertTrue(all(i.variant_ids for i in unit.item_ids), "version #1")
            self.assertTrue(unit.intro)
            self.assertFalse(unit._unlocked_for(self.student) | unit._unlocked_for(self.student_b))
        unit = mine.unit_ids.filtered(lambda u: u.name == UNIT)
        self.assertIn(extra, unit.curriculum_item_ids)
        count = self.PItem.search_count([("key", "in", KEYS)])
        self.migrate()
        self.assertEqual(self.PItem.search_count([("key", "in", KEYS)]), count, "idempotent")
        self.assertEqual(len(decks.unit_ids.filtered(lambda u: u.name == UNIT)), 2)


@tagged("post_install", "-at_install")
class TestGenerator(TransactionCase):

    def test_every_card_draws_four_balanced_choices(self):
        for key, (gen, params, _type, kind) in CARDS.items():
            longest = 0
            for v in draws(gen, params):
                labels = [lb for lb, _ok in v["options"]]
                right = [lb for lb, ok in v["options"] if ok]
                self.assertEqual(len(labels), 4, (key, v["prompt"]))
                self.assertEqual(len(set(labels)), 4, (key, labels))
                self.assertEqual(len(right), 1, (key, labels))
                self.assertEqual(right[0], v["answer"])
                self.assertIn(v["answer"], labels)
                words = {lb: len(lb.split()) for lb in labels}
                if words[v["answer"]] > 1:
                    self.assertTrue(any(n > 1 for lb, n in words.items() if lb != v["answer"]),
                                    "the right one is the only multi-word choice: %s %s" % (key, labels))
                sizes = sorted(len(lb) for lb in labels)
                self.assertLessEqual(sizes[-1] / sizes[0], 30, (key, labels))
                if kind != "pronom":
                    self.assertLessEqual(sizes[-1] / sizes[1], 12, (key, labels))
                if len(v["answer"]) == sizes[-1] and sizes.count(sizes[-1]) == 1:
                    longest += 1
            self.assertLess(longest, 100, "%s: the right choice is the longest in %d of 200" % (key, longest))

    def test_the_answer_is_a_group_of_the_sentence(self):
        for key, (gen, params, _type, kind) in CARDS.items():
            for v in draws(gen, params, n=50):
                sentence = re.search(r"« (.*) »$", v["prompt"].replace(" ", " ")).group(1)
                if kind == "pronom":
                    self.assertIn(v["answer"], ("il", "elle", "ils", "elles"))
                else:
                    self.assertIn(v["answer"].replace(" ", " "), sentence, key)

    def test_varied(self):
        for key, (gen, params, _type, _kind) in CARDS.items():
            self.assertGreaterEqual(core.variety("fr_syntaxe." + gen, params, draws=400), 40, key)

    def test_prompt_names_the_kind(self):
        starts = {"sujet": ("Le sujet",), "gv": ("Le groupe verbe",), "cp": ("Le complément de phrase", "Un complément de phrase"),
                  "pronom": ("Quel pronom",)}
        for key, (gen, params, _type, kind) in CARDS.items():
            for v in draws(gen, params, n=30):
                self.assertTrue(v["prompt"].startswith(starts[kind]), (key, v["prompt"]))
                self.assertTrue(v["hint"], key)

    def test_two_compléments_de_phrase(self):
        seen = 0
        for v in draws("cx_t4", "ask=cp"):
            if v["prompt"].startswith("Un complément"):
                seen += 1
                sentence = v["prompt"].replace("\u00a0", " ").split("« ", 1)[1]
                self.assertEqual(sentence.count(","), 2, sentence)
        self.assertTrue(seen, "some sentences have two compléments de phrase")


@tagged("post_install", "-at_install")
class TestAgreement(TransactionCase):

    def test_determiners(self):
        self.assertEqual(cx.determiner("def", "f", "s", "amie"), "l'amie")
        self.assertEqual(cx.determiner("dem", "m", "s", "oncle"), "cet oncle")
        self.assertEqual(cx.determiner("dem", "f", "s", "amie"), "cette amie")
        self.assertEqual(cx.determiner("poss", "f", "s", "amie"), "mon amie")
        self.assertEqual(cx.determiner("poss", "f", "s", "sœur"), "ma sœur")
        self.assertEqual(cx.determiner("def", "m", "p", "chiots"), "les chiots")

    def test_feminine_plural_subject(self):
        rng = random.Random("fp")
        fp = {a[3] for a in cx.ADJECTIVES}
        for _i in range(50):
            s = cx.subject(rng, "adj", head="joueuse", number="p", kind="def")
            self.assertTrue(s["text"].startswith("les joueuses "), s["text"])
            self.assertIn(s["text"].split(" ", 2)[2], fp)
            self.assertEqual(cx.pronoun_of(s["gender"], s["number"]), "elles")
            g = cx.verb_group(rng, s, "pc", transitive=False)
            self.assertRegex(g["text"], r"^sont \w+(ées|ies)$")
            g = cx.verb_group(rng, s, "pc", transitive=True)
            self.assertTrue(g["text"].startswith("ont "), g["text"])
            g = cx.verb_group(rng, s, "p", transitive=True)
            self.assertIn(g["verb"], {v[1] for v in cx.VERBS})
        sentence = cx.t1_sentence(random.Random(3), form="adj", head="cousine", number="p", tense="pc",
                                  transitive=False)
        self.assertRegex(sentence["text"], r"^Mes cousines \w+ sont \w+(ées|ies) .+\.$")

    def test_masculine_singular_and_plural(self):
        rng = random.Random("m")
        for _i in range(30):
            s = cx.subject(rng, "adj", head="oncle", number="s")
            self.assertTrue(s["text"].startswith("mon oncle "), s["text"])
            self.assertIn(s["text"].split(" ")[2], {a[0] for a in cx.ADJECTIVES})
            g = cx.verb_group(rng, s, "pc", transitive=False)
            self.assertRegex(g["text"], r"^est \w+[éi]$")
            g = cx.verb_group(rng, s, "p", transitive=True)
            self.assertIn(g["verb"], {v[0] for v in cx.VERBS})
            s = cx.subject(rng, "cdn", head="chien", number="p")
            self.assertTrue(s["text"].startswith("les chiens d"), s["text"])
            self.assertEqual(cx.pronoun_of(s["gender"], s["number"]), "ils")

    def test_relative_clause_agrees(self):
        rng = random.Random("rel")
        plural = {r[1] for rs in cx.RELATIVES.values() for r in rs}
        singular = {r[0] for rs in cx.RELATIVES.values() for r in rs}
        for _i in range(40):
            s = cx.subject(rng, "rel", head="voisine", number="p", kind="def")
            self.assertIn(s["text"].removeprefix("les voisines "), plural)
            s = cx.subject(rng, "rel", head="chiot", number="s", kind="dem")
            self.assertIn(s["text"].removeprefix("ce chiot "), singular)

    def test_cp_fits_the_verb(self):
        """« arriver », « partir »… take a time group only (a place after them is a verb
        complement); the tense of a time group fits the verb's."""
        rng = random.Random("cp")
        for _i in range(300):
            sent = cx.t1_sentence(rng)
            cp = sent["cps"][0]
            meaning, _part, tenses = cx.CPS[cp]
            self.assertIn(sent["tense"], tenses.split(), sent["text"])
            if not sent["g"]["obj"]:
                self.assertEqual(meaning, "time", sent["text"])
            if cx._animal(sent["s"]["cat"]):
                self.assertNotEqual(meaning, "cause", sent["text"])


@tagged("post_install", "-at_install")
class TestHandBank(TransactionCase):

    def test_bank_parses(self):
        rows = cx.BANK
        self.assertGreaterEqual(sum(1 for r in rows if r["type"] == "T3"), 15)
        self.assertGreaterEqual(sum(1 for r in rows if r["type"] == "T5"), 20)
        for row in rows:
            text, groups = cx.parse_marked(row["marked"])
            self.assertEqual(text, row["sentence"], row["marked"])
            self.assertNotIn("[", text)
            self.assertNotIn("{", text)
            if row["type"] == "T3":
                self.assertEqual(set(groups), {"cp", "v", "s"}, row["marked"])
                self.assertEqual(groups["v"]["alts"], 2, "present and imparfait: %s" % row["marked"])
                self.assertTrue(text.startswith(groups["cp"]["text"]))
                self.assertTrue(text.endswith(groups["s"]["text"] + "."))
                other, _g = cx.parse_marked(row["marked"], 1)
                self.assertNotEqual(other, text)
            else:
                self.assertEqual(set(groups), {"s1", "g1", "s2", "g2"}, row["marked"])
                for i in "12":
                    verb = cx.clause_verb(groups["g" + i])
                    self.assertEqual(len(re.findall(r"(?<![\w'])%s(?!\w)" % re.escape(verb), text)), 1,
                                     "the verb « %s » names one clause: %s" % (verb, text))
                    self.assertIn(groups["s" + i]["pronoun"], (None, "il", "elle", "ils", "elles"))
                self.assertNotEqual(groups["s1"]["text"].lower(), groups["s2"]["text"].lower())

    def test_bank_groups_concatenate_back(self):
        """The text between the marks plus each group (its first wording) gives back the
        sentence: the groups are exact spans of it."""
        for row in cx.BANK:
            pieces = cx.MARK.split(row["marked"])  # text, tag, pronoun, body, text, …
            out = []
            for i, piece in enumerate(pieces):
                if i % 4 == 0:
                    out.append(piece)
                elif i % 4 == 3:
                    out.append(piece.split("/")[0].replace("{", "").replace("}", ""))
            self.assertEqual("".join(out), row["sentence"], row["marked"])
