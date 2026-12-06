# -*- coding: utf-8 -*-
"""UC-35 — The learner's screen in sitting mode: « Séance n » cards, « ronde » wording.

Acceptance criteria
-------------------
1. ``/home`` in sitting mode carries ``sittings`` (number, status done / open / locked, its
   quest ids, what a done one paid) and ``long_goals`` (counts only: sittings this week out
   of the week's, the strong-week threshold, this month's and the month milestone). Never a
   time: no « available from », no clock, no countdown, nothing from the forbidden list
   (UC-11). One sitting a day: no sittings, no long-goals strip (``False``).
2. The labels come in the learner's language: « Séance », « Plus tard », « Séance terminée ! »;
   the end of a run says « Ronde terminée ! »; the quests say « ronde(s) », never « séance »
   for a run.
3. A locked sitting's quest cannot be started (« Plus tard »): ``session/start`` refuses it.
4. The screen script draws the cards (done ✓ and its reward, open with its quests, locked
   with « Plus tard » only) and the strip as counts; still no clock (``setInterval``) and no
   countdown anywhere in it.
5. « Today » (portal app widget): a later sitting's quest shows « Plus tard » and no « Start ».
6. With ``website`` installed (the shared addon CI), the portal language follows the website:
   the test makes fr_CA available there and selects it (no-op otherwise).
"""
import json

from odoo import Command
from odoo.tests import tagged

from odoo.addons.homeschool_practice.controllers.api import FORBIDDEN_KEYS

from .common import API, PracticeHttpCase


@tagged("post_install", "-at_install")
class TestSittingPortal(PracticeHttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.student.write({"practice_sittings_per_day": 3, "practice_quests_per_sitting": 3,
                           "practice_sitting_minutes": 4, "practice_sitting_gap_minutes": 60})
        cls.deck.quest_daily = True

    def _frontend_lang(self, code):
        if self.env["ir.module.module"]._get("website").state != "installed":
            return
        lang = self.env["res.lang"]._lang_get(code)
        for website in self.env["website"].sudo().search([]):
            if lang not in website.language_ids:
                website.language_ids = [Command.link(lang.id)]
        self.opener.cookies.set("frontend_lang", code)

    def login(self):
        self.authenticate("hs_learner", "hs_learner")
        self._frontend_lang("fr_CA")

    def assert_clean(self, payload, path="$"):
        if isinstance(payload, dict):
            for k, v in payload.items():
                self.assertNotIn(k, FORBIDDEN_KEYS | {"available_from", "done_at"}, "%s.%s leaks" % (path, k))
                self.assert_clean(v, "%s.%s" % (path, k))
        elif isinstance(payload, list):
            for i, v in enumerate(payload):
                self.assert_clean(v, "%s[%d]" % (path, i))

    def test_home_sittings_and_labels(self):
        self.login()
        home = self.call("/home")
        self.assert_clean(home)
        self.assertEqual([s["number"] for s in home["sittings"]], [1, 2, 3])
        self.assertEqual([s["status"] for s in home["sittings"]], ["open", "locked", "locked"])
        for sitting in home["sittings"]:
            self.assertEqual(len(sitting["quests"]), 3)
        self.assertEqual(home["long_goals"]["week"], 0)
        self.assertEqual(home["long_goals"]["week_total"], 21)  # 7 practice days × 3
        labels = home["labels"]
        self.assertEqual(labels["sitting"], "Séance")
        self.assertEqual(labels["later"], "Plus tard")
        self.assertEqual(labels["sitting_done"], "Séance terminée !")
        self.assertEqual(labels["session_done"], "Ronde terminée !")
        self.assertIn("{n}", labels["week_sittings"])
        deck_quests = [q for q in home["quests"] if q["kind"] == "deck_session"]
        self.assertTrue(deck_quests)
        for quest in deck_quests:
            self.assertIn("ronde", quest["label"])
        for quest in home["quests"]:
            self.assertNotIn("séance", quest["label"].lower(), "a run is a « ronde »")
        self.assertNotIn("countdown", json.dumps(home))

    def test_locked_sitting_cannot_start(self):
        self.login()
        home = self.call("/home")
        locked = home["sittings"][1]["quests"][0]
        r = self.url_open(API + "/session/start", data=json.dumps(
            {"jsonrpc": "2.0", "method": "call", "params": {"quest_id": locked}}),
            headers={"Content-Type": "application/json"})
        self.assertIn("error", r.json())
        open_quest = home["sittings"][0]["quests"][0]
        self.assertTrue(self.call("/session/start", quest_id=open_quest)["session_id"])

    def test_one_sitting_has_no_cards(self):
        self.student.practice_sittings_per_day = 1
        self.login()
        home = self.call("/home")
        self.assertEqual(home["sittings"], [])
        self.assertFalse(home["long_goals"])
        self.assertEqual(len(home["quests"]), 3)

    def test_script_draws_cards_without_a_clock(self):
        js = self.url_open("/homeschool_practice/static/src/js/practice.js").text
        cards = js[js.index("function sittingCards("):js.index("function longGoals(")]
        self.assertIn("L.later", cards)
        self.assertIn('"locked"', cards)
        for word in ("setInterval", "setTimeout", "Date(", "available", "countdown", "minutes"):
            self.assertNotIn(word, cards, word)
        strip = js[js.index("function longGoals("):js.index("function renderHome(")]
        for word in ("streak", "missed", "setInterval"):
            self.assertNotIn(word, strip)
        self.assertNotIn("setInterval", js)

    def test_today_widget_says_later(self):
        self.env["ir.config_parameter"].sudo().set_param("bemade_portal_kit.enabled", "1")
        self.login()
        body = self.url_open("/my/home").text
        quests = self.env["homeschool.practice.quest"].search([("student_id", "=", self.student.id)])
        self.assertEqual(len(quests), 9)
        for quest in quests:
            self.assertIn('data-hs-quest="%d"' % quest.id, body)
            start = 'href="/my/homeschool/practice?quest=%d"' % quest.id
            if quest.sitting_id.sequence == 1:
                self.assertIn(start, body)
            else:
                self.assertNotIn(start, body, "a later sitting: « Plus tard », no « Start »")
        self.assertIn("Plus tard", body)
        self.assertIn("Séance 2", " ".join(body.split()))
