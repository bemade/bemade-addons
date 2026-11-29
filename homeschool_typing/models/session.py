# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""A typing session: from « Commencer » to the finished build or « J'arrête ».

The screen sends one batch of key events per word typed (``_word``, numbered by
``seq`` so a retry counts once); each batch places one block of the build. Active
time counts each key's gap since the previous one, capped at a minute, and never
more than the time the server saw pass since the previous batch."""
from odoo import api, fields, models

from . import keys as K


class TypingSession(models.Model):
    _name = "homeschool.typing.session"
    _description = "Typing session"
    _inherit = ["homeschool.company.mixin"]
    _order = "started_at desc, id desc"

    student_id = fields.Many2one("homeschool.student", required=True, ondelete="cascade", index=True, check_company=True)
    build_id = fields.Many2one("homeschool.typing.build", ondelete="set null", check_company=True)
    started_at = fields.Datetime(default=fields.Datetime.now, required=True)
    ended_at = fields.Datetime()
    last_batch_at = fields.Datetime(help="Server time of the last word received.")
    state = fields.Selection([("open", "Open"), ("done", "Build finished"), ("stopped", "Stopped")],
                             default="open", required=True)
    last_seq = fields.Integer(help="The last word batch counted (a retry with the same number counts once).")
    words = fields.Integer(readonly=True)
    presses = fields.Integer("Key presses", readonly=True)
    correct = fields.Integer("Right presses", readonly=True)
    active_seconds = fields.Float(readonly=True, digits=(10, 1))
    active_minutes = fields.Float(compute="_compute_rates", store=True, digits=(10, 1))
    accuracy = fields.Float("Accuracy (%)", compute="_compute_rates", store=True, digits=(5, 1))
    wpm = fields.Float("Words per minute", compute="_compute_rates", store=True, digits=(5, 1),
                       help="(Right characters / 5) per active minute. Backend only: never shown to the learner.")

    @api.depends("active_seconds", "presses", "correct")
    def _compute_rates(self):
        for s in self:
            s.active_minutes = round(s.active_seconds / 60.0, 1)
            s.accuracy = round(100.0 * s.correct / s.presses, 1) if s.presses else 0.0
            s.wpm = round((s.correct / 5.0) / (s.active_seconds / 60.0), 1) if s.active_seconds else 0.0

    @api.model
    def _start(self, student, now=None):
        """A new session on the learner's current build (open sessions of his are
        stopped first: one session at a time)."""
        now = now or fields.Datetime.now()
        Session = self.sudo()
        for old in Session.search([("student_id", "=", student.id), ("state", "=", "open")]):
            old._finish(now=now)
        build = student._typing_current_build()
        return Session.create({"student_id": student.id, "build_id": build.id, "started_at": now})

    def _word(self, seq, events, now=None):
        """One word typed: its key events, then one block. Returns what the screen
        may know: ``{placed, total, build_done, new_keys, faded, milestone}``."""
        self.ensure_one()
        me = self.sudo()
        now = now or fields.Datetime.now()
        profile = me.student_id._typing_profile()
        try:
            seq = int(seq or 0)
        except (TypeError, ValueError):
            seq = 0
        out = {"new_keys": [], "milestone": False}
        if me.state == "open" and seq > me.last_seq:
            clean = profile._clean_events(events)
            out = profile._record(events, now=now)
            claimed = sum(min(ms, K.GAP_CAP_SECONDS * 1000) for _e, _t, _c, ms in clean) / 1000.0
            seen = max((now - (me.last_batch_at or me.started_at)).total_seconds(), 0.0)
            me.write({
                "last_seq": seq, "last_batch_at": now, "words": me.words + 1,
                "presses": me.presses + len(clean),
                "correct": me.correct + sum(1 for e, t, _c, _ms in clean if e == t),
                "active_seconds": me.active_seconds + min(claimed, seen),
            })
            build = me.build_id
            if build and build.state == "building":
                build._place()
                if build.state == "done":
                    me.write({"state": "done", "ended_at": now})
        build = me.build_id
        out.update({
            "placed": build.blocks_placed if build else 0,
            "total": build.block_count if build else 0,
            "build_done": bool(build) and build.state == "done",
            "faded": profile._faded_keys(),
            "keys": list(profile.unlocked_keys),
        })
        return out

    def _finish(self, now=None):
        """« J'arrête » (or a new session): the build stays in progress for next time."""
        for s in self.sudo():
            if s.state == "open":
                s.write({"state": "stopped", "ended_at": now or fields.Datetime.now()})
        return True
