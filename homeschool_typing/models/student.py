# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""The learner's typing: profile, current build, minutes and the parent's figures."""
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models

from . import keys as K


class Student(models.Model):
    _inherit = "homeschool.student"

    typing_profile_ids = fields.One2many("homeschool.typing.profile", "student_id", string="Typing profile")
    typing_layout = fields.Selection(
        [(K.LAYOUT_CA_FR, "Canadian French (« Canadien français »)"), (K.LAYOUT_CSA, "Canadian French – CSA"),
         (K.LAYOUT_UNKNOWN, "Not checked yet")], string="Keyboard", compute="_compute_typing")
    typing_unlocked_display = fields.Char("Keys unlocked", compute="_compute_typing")
    typing_next_keys = fields.Char("Next keys", compute="_compute_typing")
    typing_milestone_on = fields.Date("Alphabet and accents mastered on", compute="_compute_typing")
    typing_stat_ids = fields.One2many("homeschool.typing.key.stat", "student_id", string="Keys")
    typing_session_ids = fields.One2many("homeschool.typing.session", "student_id", string="Typing sessions")
    typing_build_ids = fields.One2many("homeschool.typing.build", "student_id", string="Builds")
    typing_report_html = fields.Html("Typing report", compute="_compute_typing_report", sanitize=False)

    @api.depends("typing_profile_ids.layout", "typing_profile_ids.unlocked_keys", "typing_profile_ids.milestone_on")
    def _compute_typing(self):
        for s in self:
            prof = s.sudo().typing_profile_ids[:1]
            unlocked = prof.unlocked_keys if prof else "".join(K.INITIAL_KEYS)
            s.typing_layout = prof.layout if prof else K.LAYOUT_UNKNOWN
            s.typing_unlocked_display = " ".join("␣" if k == " " else k for k in unlocked)
            s.typing_next_keys = " ".join(K.next_step(unlocked))
            s.typing_milestone_on = prof.milestone_on if prof else False

    # ------------------------------------------------------------------
    # profile and builds
    # ------------------------------------------------------------------
    def _typing_profile(self):
        self.ensure_one()
        Profile = self.env["homeschool.typing.profile"].sudo()
        prof = Profile.search([("student_id", "=", self.id)], limit=1)
        return prof or Profile.create({"student_id": self.id, "company_id": self.sudo().company_id.id})

    def _typing_current_build(self):
        """The build in progress, else a new one: the « after the milestone » build first
        once it is reached, then the next template not finished yet, then (all done) the
        one finished longest ago."""
        self.ensure_one()
        Build = self.env["homeschool.typing.build"].sudo()
        current = Build.search([("student_id", "=", self.id), ("state", "=", "building")], order="id desc", limit=1)
        if current:
            return current
        templates = self.env["homeschool.typing.build.template"].sudo().search([], order="sequence, id")
        if not self._typing_profile().milestone_on:
            templates = templates.filtered(lambda t: not t.requires_milestone)
        builds = Build.search([("student_id", "=", self.id)])
        done = builds.template_id
        fresh = templates - done
        special = fresh.filtered("requires_milestone")
        template = special[:1] or fresh[:1]
        if not template and templates:
            last = {}
            for b in builds:
                day = b.done_on or fields.Date.today()
                last[b.template_id.id] = max(last.get(b.template_id.id, day), day)
            template = min(templates, key=lambda t: (last.get(t.id) or fields.Date.today(), t.sequence, t.id))
        return Build.create({"student_id": self.id, "template_id": template.id, "company_id": self.sudo().company_id.id})

    def _typing_gallery(self):
        self.ensure_one()
        return self.env["homeschool.typing.build"].sudo().search(
            [("student_id", "=", self.id), ("state", "=", "done")], order="done_on desc, id desc")

    # ------------------------------------------------------------------
    # minutes at the keyboard (a separate total from practice time)
    # ------------------------------------------------------------------
    def _typing_sessions_of(self, day_from, day_to):
        """Sessions the learner started between two of his days (included)."""
        self.ensure_one()
        sessions = self.env["homeschool.typing.session"].sudo().search([
            ("student_id", "=", self.id),
            ("started_at", ">=", fields.Datetime.to_datetime(day_from) - timedelta(days=1)),
            ("started_at", "<", fields.Datetime.to_datetime(day_to) + timedelta(days=2)),
        ])
        return sessions.filtered(lambda s: day_from <= self._practice_local_date(s.started_at) <= day_to)

    def _typing_seconds(self, day):
        """Active typing time on the learner's ``day``, in seconds."""
        return int(sum(self._typing_sessions_of(day, day).mapped("active_seconds")))

    def _typing_minutes(self, day):
        """Whole minutes (floor), for the parent."""
        return self._typing_seconds(day) // 60

    def _typing_minutes_shown(self, day):
        """What the learner sees at the end of a session: the day's minutes rounded, at
        least 1 as soon as he typed something."""
        seconds = sum(self._typing_sessions_of(day, day).mapped("active_seconds"))
        return max(1, int(seconds / 60.0 + 0.5)) if seconds > 0 else 0

    # ------------------------------------------------------------------
    # the parent's figures (backend only)
    # ------------------------------------------------------------------
    def _typing_weekly_wpm(self, today=None, weeks=8):
        """``[{week: "2026-W10", start, wpm, minutes}]``, oldest first; ``wpm`` None for
        a week without active time. (Right characters / 5) per active minute."""
        self.ensure_one()
        today = today or self._practice_today()
        monday = today - timedelta(days=today.weekday())
        first = monday - timedelta(weeks=weeks - 1)
        sessions = self._typing_sessions_of(first, monday + timedelta(days=6))
        out = []
        for i in range(weeks):
            start = first + timedelta(weeks=i)
            mine = sessions.filtered(
                lambda s, a=start: a <= self._practice_local_date(s.started_at) <= a + timedelta(days=6))
            seconds = sum(mine.mapped("active_seconds"))
            chars = sum(mine.mapped("correct"))
            iso = start.isocalendar()
            out.append({"week": "%d-W%02d" % (iso[0], iso[1]), "start": start,
                        "wpm": round((chars / 5.0) / (seconds / 60.0), 1) if seconds else None,
                        "minutes": round(seconds / 60.0, 1)})
        return out

    def _typing_daily_minutes(self, today=None, days=14):
        """``[{day, minutes}]`` for the last ``days`` days (oldest first)."""
        self.ensure_one()
        today = today or self._practice_today()
        first = today - timedelta(days=days - 1)
        sessions = self._typing_sessions_of(first, today)
        totals = {}
        for s in sessions:
            d = self._practice_local_date(s.started_at)
            totals[d] = totals.get(d, 0.0) + s.active_seconds
        return [{"day": first + timedelta(days=i), "minutes": round(totals.get(first + timedelta(days=i), 0.0) / 60.0, 1)}
                for i in range(days)]

    def _compute_typing_report(self):
        for s in self:
            if not s.id:
                s.typing_report_html = False
                continue
            me = s.sudo()
            weeks = me._typing_weekly_wpm()
            days = me._typing_daily_minutes()
            _ = s.env._
            head_w = "".join("<th class='text-end'>%s</th>" % escape(w["week"]) for w in weeks)
            wpm = "".join("<td class='text-end'>%s</td>" % ("–" if w["wpm"] is None else w["wpm"]) for w in weeks)
            mins_w = "".join("<td class='text-end'>%s</td>" % w["minutes"] for w in weeks)
            head_d = "".join("<th class='text-end'>%s</th>" % escape(d["day"].strftime("%d/%m")) for d in days)
            mins_d = "".join("<td class='text-end'>%s</td>" % d["minutes"] for d in days)
            html = (
                "<div class='o_ht_report'>"
                "<h5>%(by_week)s</h5><div class='table-responsive'><table class='table table-sm'>"
                "<thead><tr><th></th>%(head_w)s</tr></thead><tbody>"
                "<tr><th>%(wpm_l)s</th>%(wpm)s</tr><tr><th>%(min_l)s</th>%(mins_w)s</tr></tbody></table></div>"
                "<h5>%(by_day)s</h5><div class='table-responsive'><table class='table table-sm'>"
                "<thead><tr>%(head_d)s</tr></thead><tbody><tr>%(mins_d)s</tr></tbody></table></div>"
                "<p class='text-muted'>%(note)s</p></div>"
            ) % {
                "by_week": escape(_("By week")), "head_w": head_w, "wpm_l": escape(_("Words per minute")),
                "wpm": wpm, "min_l": escape(_("Active min")), "mins_w": mins_w,
                "by_day": escape(_("Active minutes per day (last 14 days)")), "head_d": head_d, "mins_d": mins_d,
                "note": escape(_("Backend only: the learner never sees a speed, an accuracy or a time inside a "
                                 "session; he sees the day's total minutes at the end of a session.")),
            }
            s.typing_report_html = Markup(html)

    def action_typing_reset_layout(self):
        """« Redo the keyboard check »: the learner's next run asks for é è à ç ù again."""
        for s in self:
            s._typing_profile()._reset_layout()
        return True
