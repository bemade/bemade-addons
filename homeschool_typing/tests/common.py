# -*- coding: utf-8 -*-
"""Shared fixtures for the typing tests. Everything is synthetic (invented learners)."""
import json
from datetime import datetime, timedelta

from odoo import fields
from odoo.tests import HttpCase, new_test_user

from odoo.addons.homeschool.tests.common import HomeschoolCase

API = "/my/homeschool/typing/api"
T0 = datetime(2026, 3, 2, 15, 0, 0)  # a Monday, 10:00 in Québec (UTC-5)


def presses(char, n, right=True, ms=400, code=""):
    """``n`` key events on ``char`` (all right, or all wrong: an « x » typed instead,
    a « q » when the expected key is « x »)."""
    wrong = "q" if char == "x" else "x"
    return [{"e": char, "t": char if right else wrong, "c": code, "ms": ms} for _ in range(n)]


class TypingCase(HomeschoolCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Profile = cls.env["homeschool.typing.profile"]
        cls.Stat = cls.env["homeschool.typing.key.stat"]
        cls.TSession = cls.env["homeschool.typing.session"]
        cls.Template = cls.env["homeschool.typing.build.template"]
        cls.Build = cls.env["homeschool.typing.build"]
        cls.Word = cls.env["homeschool.typing.word"]

    def profile(self, student=None):
        return (student or self.student)._typing_profile()

    def unlock_all_until(self, key, student=None):
        """Unlock the keys up to ``key`` (included) without typing (a test shortcut)."""
        from ..models.keys import KEY_ORDER
        prof = self.profile(student)
        prof.unlocked_keys = "".join(KEY_ORDER[:KEY_ORDER.index(key) + 1])
        return prof

    def make_sure(self, prof, keys=None, n=25, ms=400):
        """Type every key of ``keys`` (default: the unlocked ones) ``n`` times, right."""
        events = []
        for k in keys or prof.unlocked_keys:
            events += presses(k, n, ms=ms)
        return prof._record(events)


class TypingHttpCase(HttpCase):
    """A learner (portal, fr_CA), his teacher (resource user) and another learner."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        if not env["res.lang"]._lang_get("fr_CA"):
            env["res.lang"]._activate_lang("fr_CA")
        env["ir.module.module"]._load_module_terms(
            ["homeschool_typing", "homeschool_practice", "homeschool_portal", "homeschool"], ["fr_CA"], overwrite=True)
        cls.partner = env["res.partner"].create({"name": "Test Typist"})
        cls.student = env["homeschool.student"].create({"partner_id": cls.partner.id})
        cls.learner = new_test_user(env, login="ht_learner", groups="base.group_portal", lang="fr_CA",
                                    partner_id=cls.partner.id, tz="America/Toronto")
        cls.student.user_id = cls.learner
        cls.teacher = new_test_user(env, login="ht_teacher", groups="base.group_portal")
        cls.student.resource_user_ids = [fields.Command.link(cls.teacher.id)]
        other_partner = env["res.partner"].create({"name": "Other Typist"})
        cls.other_student = env["homeschool.student"].create({"partner_id": other_partner.id})
        cls.other = new_test_user(env, login="ht_other", groups="base.group_portal", partner_id=other_partner.id)
        cls.other_student.user_id = cls.other

    def call(self, path, expect_error=False, **params):
        r = self.url_open(API + path, data=json.dumps({"jsonrpc": "2.0", "method": "call", "params": params}),
                          headers={"Content-Type": "application/json"})
        self.assertEqual(r.status_code, 200, r.text[:300])
        body = r.json()
        if expect_error:
            self.assertIn("error", body)
            return body["error"]
        self.assertNotIn("error", body, body.get("error"))
        return body["result"]


def later(seconds):
    return T0 + timedelta(seconds=seconds)
