# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Practice in the homeschool portal app: « Today »'s quests widget and the
tutor's progress page (``models/portal_kit.py``).

What a learner may see never includes the mastery state, a box, a threshold
or a timing (UC-11 §5): the quests widget carries the quest's label, its
progress and whether it is done, nothing else. The progress page (proficiency
per unit) is for the adults who follow the learner (``tutor``): the learner's
own login gets a 403 there, even on a student he also follows."""
from werkzeug.exceptions import Forbidden, NotFound

from odoo import http
from odoo.http import request

from odoo.addons.bemade_portal_kit.tools import pk_format_date
from odoo.addons.homeschool_portal.controllers.portal import HomeschoolPortal

from ..models.portal_kit import PRACTICE_URL


class HomeschoolPracticeShell(HomeschoolPortal):

    # ------------------------------------------------------------------
    # « Today »: the day's quests
    # ------------------------------------------------------------------
    def _hs_dash_quests(self, instance, scope, ctx):
        """The learner's quests of the day (drawn once a day, as the game does). The
        learner gets « Start » on each open quest; a tutor reads them."""
        student = ctx.get("hs_student")
        values = {"hs_quests": [], "hs_rest_day": False, "list_url": False}
        if not student:
            return values
        student = student.sudo()
        Quest = request.env["homeschool.practice.quest"].sudo()
        today = Quest._today(student)
        learner = ctx.get("hs_role") == "student"
        quests = Quest._draw(student, today)
        values.update({
            "hs_rest_day": not student._practice_is_practice_day(today),
            "hs_quests": [{
                "id": q.id, "label": q.label, "progress": min(q.progress, q.target), "target": q.target,
                "done": q.done, "minutes": q.kind == "minutes",
                # sitting mode: « Séance n »; a later sitting's quest says « Plus tard » (never when)
                "sitting": q.sitting_id.sequence or 0,
                "later": bool(q.sitting_id) and q.sitting_id.state == "locked" and not q.done,
                "start_url": "%s?quest=%d" % (PRACTICE_URL, q.id)
                if learner and not q.done and not (q.sitting_id and q.sitting_id.state == "locked") else False,
            } for q in quests],
            "hs_practice_url": PRACTICE_URL if learner else False,
            "list_url": PRACTICE_URL if learner else "/my/homeschool/%d/practice/progress" % student.id,
        })
        return values

    # ------------------------------------------------------------------
    # the tutor's progress page
    # ------------------------------------------------------------------
    @http.route(["/my/homeschool/practice/progress"], type="http", auth="user", website=True)
    def portal_practice_progress_current(self, **kw):
        """The nav entry: the progress of the learner the tutor is looking at."""
        students = self._portal_students().filtered(lambda s: self._portal_role(s) == "resource")
        if not students:
            raise Forbidden()
        student = self._hs_current_student(students)
        return request.redirect("/my/homeschool/%d/practice/progress" % student.id)

    @http.route(["/my/homeschool/<int:student_id>/practice/progress"], type="http", auth="user", website=True)
    def portal_practice_progress(self, student_id, **kw):
        """Read-only, per learner: the units unlocked by deck, the proficiency of each
        (share of its items that are secure), how often it was practised (sessions that
        asked it, answers given) and when it was last practised. For a
        resource user of the student only (never the learner himself)."""
        student = self._portal_student(student_id)
        if self._portal_role(student) != "resource":
            raise Forbidden()
        env = request.env
        Access = env["homeschool.practice.unit.access"].sudo()
        Mastery = env["homeschool.practice.mastery"].sudo()
        Attempt = env["homeschool.practice.attempt"].sudo()
        rows = Access.search([("student_id", "=", student.id), ("state", "=", "unlocked")])
        decks = []
        for deck in rows.deck_id.sorted(lambda d: (d.sequence, d.id)):
            units = []
            deck_rows = rows.filtered(lambda r, d=deck: r.deck_id == d)
            for row in deck_rows.sorted(lambda r: (r.unit_id.sequence, r.unit_id.id)):
                unit = row.unit_id
                last = Mastery.search([("student_id", "=", student.id), ("unit_id", "=", unit.id),
                                       ("last_seen", "!=", False)], order="last_seen desc", limit=1).last_seen
                attempts = Attempt.search([("session_id.student_id", "=", student.id), ("item_id.unit_id", "=", unit.id)])
                units.append({
                    "unit": unit,
                    "sessions": len(attempts.session_id),
                    "answers": len(attempts),
                    "proficiency": unit._proficiency(student),
                    "unlocked_on": pk_format_date(env, row.unlocked_on) if row.unlocked_on else "",
                    "last_practised": pk_format_date(env, student._practice_local_date(last)) if last else "",
                })
            decks.append({"deck": deck, "units": units})
        # « À revoir ensemble » (task 144): the units the learner set aside, to go over with him
        how = dict(Access._fields["parked_how"]._description_selection(env))
        parked = [{
            "row": row, "unit": row.unit_id, "deck": row.deck_id,
            "parked_on": pk_format_date(env, student._practice_local_date(row.parked_on)) if row.parked_on else "",
            "how": how.get(row.parked_how, ""),
        } for row in Access.search([("student_id", "=", student.id), ("state", "=", "parked")]).sorted(
            lambda r: (r.deck_id.sequence, r.unit_id.sequence, r.id))]
        values = self._homeschool_values(student, "homeschool_practice_progress")
        values.update({"decks": decks, "parked": parked,
                       "reactivate_url": "/my/homeschool/%d/practice/reactivate" % student.id})
        return self._hs_render("homeschool_practice.portal_practice_progress", values, "hs_practice_progress",
                               title=env._("Practice"), active_nav="hs_practice_progress")

    @http.route(["/my/homeschool/<int:student_id>/practice/reactivate"], type="http", auth="user",
                methods=["POST"], website=True)
    def portal_practice_reactivate(self, student_id, access_id=None, **kw):
        """« Remettre dans la pratique » (task 144): a tutor of the learner puts a unit the
        learner set aside back into his practice. Resource users of that learner only (the
        learner himself: 403); the row must be that learner's. The portal reads unit access
        but never writes it: the write runs as superuser once checked."""
        student = self._portal_student(student_id)
        if self._portal_role(student) != "resource":
            raise Forbidden()
        try:
            access_id = int(access_id or 0)
        except ValueError:
            raise NotFound()
        row = request.env["homeschool.practice.unit.access"].sudo().browse(access_id).exists()
        if not row:
            raise NotFound()
        if row.student_id != student:
            raise Forbidden()
        row._reactivate()
        return request.redirect("/my/homeschool/%d/practice/progress" % student.id)
