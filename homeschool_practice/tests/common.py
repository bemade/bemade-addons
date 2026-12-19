# -*- coding: utf-8 -*-
"""Shared fixtures for the practice tests. Everything is synthetic."""
import json
from datetime import timedelta

from odoo import fields, http
from odoo.tests import HttpCase, new_test_user

from odoo.addons.homeschool.tests.common import HomeschoolCase


class PracticeCase(HomeschoolCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Deck = cls.env["homeschool.practice.deck"]
        cls.Unit = cls.env["homeschool.practice.unit"]
        cls.PItem = cls.env["homeschool.practice.item"]
        cls.Session = cls.env["homeschool.practice.session"]
        cls.Attempt = cls.env["homeschool.practice.attempt"]
        cls.Mastery = cls.env["homeschool.practice.mastery"]
        cls.Quest = cls.env["homeschool.practice.quest"]
        cls.Xp = cls.env["homeschool.practice.xp"]
        cls.deck = cls.Deck.create({"name": "Times tables", "curriculum_item_ids": [fields.Command.link(cls.item_math.id)]})
        cls.deck._generate_multiplication(tables=range(2, 10), upto=12)
        cls.t7 = cls.deck.unit_ids.filtered(lambda u: u.sequence == 7)
        cls.t3 = cls.deck.unit_ids.filtered(lambda u: u.sequence == 3)
        cls.student.practice_weekdays = "1234567"

    def item(self, key):
        return self.deck.item_ids.filtered(lambda i: i.key == key)

    def mastery(self, item, student=None):
        return self.Mastery.search([("student_id", "=", (student or self.student).id), ("item_id", "=", item.id)])

    def answer_all(self, session, right=True, first_touch=900, hint=False, stop=None):
        """Answer every item served (right or wrong); returns the events of each answer."""
        out = []
        n = 0
        while session._current_item() and (stop is None or n < stop):
            item = session._current_item()
            given = item.answer if right else ("999" if item.answer_mode == "keypad" else "?")
            out.append(session._answer(item, given, hint_used=hint, first_touch_ms=first_touch, submit_ms=first_touch + 400)[1])
            n += 1
        return out

    def run_session(self, unit=None, kind=None, right=True, first_touch=900, input_type="touch"):
        session = self.Session._start(self.student, self.deck, kind=kind or ("unit" if unit else "review"),
                                      unit=unit, input_type=input_type)
        self.answer_all(session, right=right, first_touch=first_touch)
        session._finish()
        return session

    def shift_due(self, days=-30):
        """Make every mastery row of the student due (as if days had passed)."""
        rows = self.Mastery.search([("student_id", "=", self.student.id)])
        rows.write({"due_on": fields.Date.today() + timedelta(days=days)})


API = "/my/homeschool/practice/api"


class PracticeHttpCase(HttpCase):
    """The learner (portal, fr_CA), his teacher (resource user) and another learner, with the
    7 table unlocked, a reward type and today's practice enabled. Everything is invented."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        if not env["res.lang"]._lang_get("fr_CA"):
            env["res.lang"]._activate_lang("fr_CA")
        env["ir.module.module"]._load_module_terms(["homeschool_practice", "homeschool_portal", "homeschool"], ["fr_CA"], overwrite=True)
        portal = env.ref("base.group_portal")
        cls.partner = env["res.partner"].create({"name": "Test Learner"})
        cls.student = env["homeschool.student"].create({"partner_id": cls.partner.id, "practice_weekdays": "1234567"})
        cls.learner = new_test_user(env, login="hs_learner", groups="base.group_portal", lang="fr_CA",
                                    partner_id=cls.partner.id, tz="America/Toronto")
        cls.student.user_id = cls.learner
        cls.teacher = new_test_user(env, login="hs_teacher", groups="base.group_portal")
        cls.student.resource_user_ids = [fields.Command.link(cls.teacher.id)]
        other_partner = env["res.partner"].create({"name": "Other Learner"})
        cls.other_student = env["homeschool.student"].create({"partner_id": other_partner.id})
        cls.other = new_test_user(env, login="hs_other", groups="base.group_portal", partner_id=other_partner.id)
        cls.other_student.user_id = cls.other
        cls.deck = env["homeschool.practice.deck"].create({"name": "Times tables"})
        cls.deck._generate_multiplication(tables=[3, 7], upto=12)
        cls.deck.unit_ids.filtered(lambda u: u.sequence == 7).action_unlock(cls.student)
        rt = env["homeschool.reward.type"].create({"name": "Gaming time", "unit": "min"})
        rt.with_context(lang="fr_CA").name = "Temps de jeu"

    def call(self, path, **params):
        r = self.url_open(API + path, data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": params}),
                          headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 200, r.text[:300])
        body = r.json()
        self.assertNotIn("error", body, body.get("error"))
        return body["result"]


class ParkCase(PracticeCase):
    """« Revoir ensemble » (task 144): a synthetic concept deck of two keypad units (not a
    times-tables deck), the first unit unlocked for the learner, a deck quest for today."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.sums = cls.Deck.create({"name": "Synthetic sums", "session_size": 8, "intro_size": 8,
                                    "max_new_per_session": 8, "subject_id": cls.math.id})
        cls.small = cls.Unit.create({"deck_id": cls.sums.id, "name": "Small sums", "sequence": 1,
                                     "intro": "2 + 3 = 5: count on from the bigger number."})
        cls.big = cls.Unit.create({"deck_id": cls.sums.id, "name": "Bigger sums", "sequence": 2})
        for unit, base in ((cls.small, 1), (cls.big, 20)):
            for k in range(8):
                cls.PItem.create({"unit_id": unit.id, "key": "sum-%s-%s" % (base, k), "step": k,
                                  "prompt": "%s + %s" % (base, k), "answer": str(base + k), "answer_mode": "keypad",
                                  "hint": "Count on."})
        cls.small.action_unlock(cls.student)
        Template = cls.env["homeschool.practice.quest.template"]
        today = cls.Quest._today(cls.student)
        cls.deck_quest = cls.Quest.create({
            "student_id": cls.student.id, "day": today, "target": 5, "deck_id": cls.sums.id,
            "template_id": Template.create({"name": "A round of sums", "kind": "deck_session", "target": 5}).id})

    def access(self, unit, student=None):
        return self.env["homeschool.practice.unit.access"].search(
            [("student_id", "=", (student or self.student).id), ("unit_id", "=", unit.id)])

    def start_sums(self, unit=None, student=None):
        return self.Session._start(student or self.student, self.sums, kind="unit", unit=unit or self.small)

    def play(self, session, wrong=(), stop=None):
        """Answer the cards served: wrong for the items in ``wrong``, right otherwise. Returns
        the events of each answer."""
        out = []
        while session._current_item() and (stop is None or len(out) < stop):
            item = session._current_item()
            given = "999" if item in wrong else item.answer
            out.append(session._answer(item, given, first_touch_ms=900, submit_ms=1300)[1])
        return out


class ParkHttpCase(PracticeHttpCase):
    """« Revoir ensemble » over HTTP (task 144): a synthetic concept deck of two keypad units,
    the first unlocked for both learners; a second tutor who follows only the other learner."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.sums = env["homeschool.practice.deck"].create({"name": "Synthetic sums", "session_size": 8,
                                                           "intro_size": 8, "max_new_per_session": 8})
        Unit = env["homeschool.practice.unit"]
        cls.small = Unit.create({"deck_id": cls.sums.id, "name": "Small sums", "sequence": 1})
        cls.big = Unit.create({"deck_id": cls.sums.id, "name": "Bigger sums", "sequence": 2})
        for unit, base in ((cls.small, 1), (cls.big, 20)):
            for k in range(8):
                env["homeschool.practice.item"].create({
                    "unit_id": unit.id, "key": "sum-%s-%s" % (base, k), "step": k, "prompt": "%s + %s" % (base, k),
                    "answer": str(base + k), "answer_mode": "keypad", "hint": "Count on."})
        (cls.small | cls.big).action_unlock(cls.student)
        cls.small.action_unlock(cls.other_student)
        cls.other_teacher = new_test_user(env, login="hs_teacher_b", groups="base.group_portal")
        cls.other_student.resource_user_ids = [fields.Command.link(cls.other_teacher.id)]

    def access(self, unit, student=None):
        return self.env["homeschool.practice.unit.access"].search(
            [("student_id", "=", (student or self.student).id), ("unit_id", "=", unit.id)])

    def raw(self, path, **params):
        """The JSON-RPC body (``result`` or ``error``), never asserting."""
        r = self.url_open(API + path, data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": params}),
                          headers={"Content-Type": "application/json"})
        return r.json()

    def post(self, url, data=None, **kw):
        data = dict(data or {}, csrf_token=http.Request.csrf_token(self))
        return self.url_open(url, data=data, **kw)


LINE = "line n=8 at=3 0=0 8=1"
LINE_100 = "line n=100 at=25 0=0 50=0,5 100=1"
SHADE = "shade bar:8:3"
SHADE_TWO = "shade bar:4:2 bar:2:1"


def draw_deck(env, name="Drawn (test)", unit_name="Drawn"):
    """A deck with one unit of number line and shading cards (task 142), all synthetic."""
    deck = env["homeschool.practice.deck"].create({"name": name, "session_size": 4, "max_new_per_session": 4})
    unit = env["homeschool.practice.unit"].create({"deck_id": deck.id, "name": unit_name, "intro": "Intro."})
    env["homeschool.practice.item"].create([
        {"unit_id": unit.id, "key": "l1", "step": 0, "prompt": "Place 3/8 sur la droite.", "answer": LINE,
         "answer_mode": "line", "hint": "Avance de 3 bonds."},
        {"unit_id": unit.id, "key": "l2", "step": 1, "prompt": "Place 0,25 sur la droite.", "answer": LINE_100,
         "answer_mode": "line", "hint": "2 grands bonds, 5 petits."},
        {"unit_id": unit.id, "key": "s1", "step": 2, "prompt": "Colorie 3/8 de la bande.", "answer": SHADE,
         "answer_mode": "shade", "hint": "3 parts sur 8."},
        {"unit_id": unit.id, "key": "s2", "step": 3, "prompt": "Colorie 2/4 en haut et 1/2 en bas.",
         "answer": SHADE_TWO, "answer_mode": "shade", "hint": "La même longueur."},
    ])
    return deck, unit


WORDS_SUBJ = "words [Le petit chien de Léa] dort sur le divan."
WORDS_CP = "words Le soir, [Noah] lit [l']album."
WORDS_VERB = "words Léa [aime] patiner."


def words_deck(env, name="Words (test)", unit_name="Words"):
    """A deck with one unit of « tap the words » cards (task 143), all synthetic."""
    deck = env["homeschool.practice.deck"].create({"name": name, "session_size": 3, "max_new_per_session": 3})
    unit = env["homeschool.practice.unit"].create({"deck_id": deck.id, "name": unit_name, "intro": "Intro."})
    env["homeschool.practice.item"].create([
        {"unit_id": unit.id, "key": "w1", "step": 0, "prompt": "Touche tous les mots du sujet.", "answer": WORDS_SUBJ,
         "answer_mode": "words", "hint": "C'est… qui dort ?"},
        {"unit_id": unit.id, "key": "w2", "step": 1, "prompt": "Touche les mots en gras.", "answer": WORDS_CP,
         "answer_mode": "words", "hint": "Deux mots."},
        {"unit_id": unit.id, "key": "w3", "step": 2, "prompt": "Touche le verbe conjugué.", "answer": WORDS_VERB,
         "answer_mode": "words", "hint": "Il change avec le sujet."},
    ])
    return deck, unit


class TutorManageHttpCase(ParkHttpCase):
    """Tutors who open and close units from the portal (task 147), on the « Revoir ensemble »
    fixture: « Small sums » and « Bigger sums » open for the learner, a third unit « Huge sums »
    never opened. ``hs_teacher`` manages the learner's practice and also follows the other
    learner (same family) WITHOUT managing it; ``hs_reader`` follows the learner read-only;
    another family has a deck of its own. Everything is invented."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.huge = env["homeschool.practice.unit"].create({"deck_id": cls.sums.id, "name": "Huge sums", "sequence": 3})
        env["homeschool.practice.item"].create([{
            "unit_id": cls.huge.id, "key": "sum-300-%s" % k, "step": k, "prompt": "300 + %s" % k,
            "answer": str(300 + k), "answer_mode": "keypad", "hint": "Count on."} for k in range(10)])
        cls.reader = new_test_user(env, login="hs_reader", groups="base.group_portal")
        cls.student.resource_user_ids = [fields.Command.link(cls.reader.id)]
        cls.other_student.resource_user_ids = [fields.Command.link(cls.teacher.id)]
        cls.student.practice_manager_user_ids = [fields.Command.link(cls.teacher.id)]
        cls.family_b = env["res.company"].create({"name": "Family B (test)"})
        cls.deck_b = env["homeschool.practice.deck"].create({"name": "Family B sums", "company_id": cls.family_b.id})
        cls.unit_b = env["homeschool.practice.unit"].create({"deck_id": cls.deck_b.id, "name": "B sums"})

    def unit_url(self, unit, action, student=None):
        return "/my/homeschool/%d/practice/unit/%d/%s" % ((student or self.student).id, unit.id, action)

    def progress_url(self, student=None):
        return "/my/homeschool/%d/practice/progress" % (student or self.student).id
