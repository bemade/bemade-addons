# -*- coding: utf-8 -*-
"""UC-T8 — Multi-learner, access, and no speed figure for the child.

Acceptance criteria
-------------------
1. Every typing record belongs to one learner and to his family (company). A manager
   sees his families' records only.
2. A portal learner reads his builds (gallery) and nothing with a timing: profile, key
   statistics and sessions → nothing, through the ORM. He writes nothing (the API does it
   for him, after checking the student is his). Another learner sees nothing of his.
3. Resource users (the outside teacher) read the learner's typing data, timings
   included, and write nothing.
4. The API (``/my/homeschool/typing/api/…``) is for the learner himself only: a tutor,
   an internal user or a stranger's session id gets an error. The trainer page
   (``/my/homeschool/typing``) renders for the learner (no ``<input`` visible besides
   the hidden capture field, the script and stylesheet hashed) and is forbidden to a
   tutor. With the portal app on, the learner's « Today » has a « Typing » tile and nav
   entry opening the trainer; a tutor's has no nav entry.
5. No payload the child's screen receives carries a speed, latency, accuracy, error or
   press count, score or timer (checked recursively against ``FORBIDDEN_KEYS``); the
   day's minutes travel only in the end-of-session payload (``today_minutes``).
6. The screen's labels arrive in French for a fr_CA learner.
"""
from datetime import timedelta

from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from odoo.addons.homeschool_typing.controllers.api import FORBIDDEN_KEYS

from .common import TypingCase, TypingHttpCase, presses

CSA = {"é": ["Slash"], "è": ["Quote"], "à": ["Backslash"], "ç": ["BracketRight"], "ù": ["IntlBackslash"]}


def walk_keys(payload):
    if isinstance(payload, dict):
        for k, v in payload.items():
            yield k
            yield from walk_keys(v)
    elif isinstance(payload, list):
        for v in payload:
            yield from walk_keys(v)


class TestAccess(TypingCase):

    def setUp(self):
        super().setUp()
        self.learner = self.portal_user()
        self.student.user_id = self.learner
        self.teacher = self.resource_user(self.student)
        s = self.TSession._start(self.student)
        s._word(1, presses("f", 5))
        s._finish()
        b = self.TSession._start(self.student_b)
        b._word(1, presses("j", 5))

    def test_learner_reads_builds_only(self):
        L = self.learner
        self.assertTrue(self.Build.with_user(L).search([]))
        self.assertEqual(self.Build.with_user(L).search([]).student_id, self.student)
        self.assertTrue(self.Template.with_user(L).search([]))
        for model in ("homeschool.typing.profile", "homeschool.typing.key.stat", "homeschool.typing.session"):
            self.assertFalse(self.env[model].with_user(L).search([]), model)
        with self.assertRaises(AccessError):
            self.Stat.with_user(L).create({"student_id": self.student.id, "char": "f"})
        with self.assertRaises(AccessError):
            self.Build.with_user(L).search([], limit=1).write({"blocks_placed": 99})

    def test_other_learner(self):
        other = self.portal_user(partner=self.partner_b, login="other")
        self.student_b.user_id = other
        self.assertEqual(self.Build.with_user(other).search([]).student_id, self.student_b)

    def test_teacher_reads_timings(self):
        T = self.teacher
        stats = self.Stat.with_user(T).search([])
        self.assertTrue(stats)
        self.assertEqual(stats.student_id, self.student)
        self.assertTrue(stats[0].median_latency_ms)
        self.assertTrue(self.TSession.with_user(T).search([]))
        with self.assertRaises(AccessError):
            stats[0].with_user(T).write({"presses": 0})

    def test_managers_by_company(self):
        mgr = self.manager_user()
        mgr_b = self.manager_user(self.company_b, login="mgr_b")
        self.assertEqual(self.Stat.with_user(mgr).search([]).student_id, self.student)
        self.assertEqual(self.Stat.with_user(mgr_b).search([]).student_id, self.student_b)
        self.assertEqual(self.Stat.with_user(mgr).search([], limit=1).company_id, self.company)
        self.assertEqual(self.Build.with_user(mgr_b).search([]).company_id, self.company_b)


@tagged("post_install", "-at_install")
class TestApi(TypingHttpCase):

    def assert_child_safe(self, payload, allow=()):
        keys = set(walk_keys(payload))
        self.assertFalse((keys & FORBIDDEN_KEYS) - set(allow), keys & FORBIDDEN_KEYS)
        if "today_minutes" not in allow:
            self.assertNotIn("today_minutes", keys)

    def test_full_round_is_child_safe(self):
        self.authenticate("ht_learner", "ht_learner")
        start = self.call("/start")
        self.assert_child_safe(start)
        self.assertTrue(start["needs_layout_check"])
        self.assertEqual(start["labels"]["stop"], "J'arrête")
        layout = self.call("/layout", codes=CSA)
        self.assert_child_safe(layout)
        self.assertEqual(layout["layout"], "ca_csa")
        start = self.call("/start")
        self.assertFalse(start["needs_layout_check"])
        self.assertEqual(start["keys"], ["f", "j", " "])
        line = start["line"]
        self.assertTrue(line)
        word = line[0]
        events = [{"e": ch, "t": ch, "c": "", "ms": 350} for ch in word + " "]
        session = self.env["homeschool.typing.session"].browse(start["session_id"])
        session.started_at = session.started_at - timedelta(seconds=30)  # the server saw time pass
        out = self.call("/word", session_id=start["session_id"], seq=1, events=events, need_line=True)
        self.assert_child_safe(out)
        self.assertEqual(out["placed"], 1)
        self.assertTrue(out["line"])
        fin = self.call("/finish", session_id=start["session_id"])
        self.assert_child_safe(fin, allow=("today_minutes",))
        self.assertEqual(fin["today_minutes"], 1)
        gallery = self.call("/gallery")
        self.assert_child_safe(gallery)
        self.assert_child_safe(self.call("/labels"))

    def test_unclear_check_goes_on(self):
        self.authenticate("ht_learner", "ht_learner")
        self.assertEqual(self.call("/layout", codes={})["layout"], "unknown")
        self.assertTrue(self.call("/start")["needs_layout_check"])
        start = self.call("/start", checked=True)
        self.assertFalse(start["needs_layout_check"])
        self.assertTrue(start["session_id"])

    def test_learner_only(self):
        self.authenticate("ht_learner", "ht_learner")
        self.call("/layout", codes=CSA)
        sid = self.call("/start")["session_id"]
        self.authenticate("ht_other", "ht_other")
        with mute_logger("odoo.http"):
            self.call("/word", expect_error=True, session_id=sid, seq=1, events=[])
        self.authenticate("ht_teacher", "ht_teacher")
        with mute_logger("odoo.http"):
            self.call("/start", expect_error=True)
        self.authenticate("admin", "admin")
        with mute_logger("odoo.http"):
            self.call("/start", expect_error=True)

    def test_page(self):
        self.authenticate("ht_learner", "ht_learner")
        r = self.url_open("/my/homeschool/typing")
        self.assertEqual(r.status_code, 200)
        html = r.text
        self.assertTrue(html.startswith("<!DOCTYPE html>"))
        self.assertIn("typing.js?v=", html)
        self.assertIn("typing.css?v=", html)
        self.assertEqual(html.count("<input"), 0)
        self.assertEqual(html.count("<textarea"), 1)
        self.assertIn('lang="fr-CA"', html)
        js = self.url_open("/homeschool_typing/static/src/js/typing.js")
        self.assertEqual(js.status_code, 200)
        self.authenticate("ht_teacher", "ht_teacher")
        with mute_logger("odoo.http"):
            self.assertEqual(self.url_open("/my/homeschool/typing").status_code, 403)

    def test_today_tile_and_nav(self):
        self.env["ir.config_parameter"].sudo().set_param("bemade_portal_kit.enabled", "1")
        self.authenticate("ht_learner", "ht_learner")
        body = self.url_open("/my/home").text
        self.assertIn('data-pk-dash-widget="hs_typing"', body)
        self.assertIn('data-ht-open="1"', body)
        self.assertIn('href="/my/homeschool/typing"', body)
        self.assertIn('data-pk-nav-key="hs_typing"', body)
        self.authenticate("ht_teacher", "ht_teacher")
        body = self.url_open("/my/home").text
        self.assertNotIn('data-pk-nav-key="hs_typing"', body)
        self.assertNotIn('data-ht-open="1"', body)
