# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""A learner's typing profile: his keys, his keyboard, his milestone.

Every write goes through the server engine (``_record``, ``_set_layout``,
``_next_line``) run by the API after checking the learner is the caller."""
import json
import random

from odoo import api, fields, models

from . import keys as K

LINE_WORDS = 5          # items in a line of words
LINE_GROUPS = 6         # items in a line of letter groups
MIN_WORDS = 12          # fewer real words than this for the unlocked keys: letter groups
FOCUS_WEIGHT = 4.0      # a word with a newest or unsure key is drawn this much more often
SAME_THEME_WEIGHT = 0.35  # a theme already in the line is drawn this much less
MAX_EVENTS = 1000       # key events per batch (a word is a few dozen at most)


class TypingProfile(models.Model):
    _name = "homeschool.typing.profile"
    _description = "Typing profile"
    _inherit = ["homeschool.company.mixin"]
    _rec_name = "student_id"

    student_id = fields.Many2one("homeschool.student", required=True, ondelete="cascade", index=True, check_company=True)
    layout = fields.Selection([
        (K.LAYOUT_CA_FR, "Canadian French (« Canadien français »)"),
        (K.LAYOUT_CSA, "Canadian French – CSA"),
        (K.LAYOUT_UNKNOWN, "Not checked yet"),
    ], default=K.LAYOUT_UNKNOWN, required=True,
        help="Picked by the keyboard check on the learner's first run; it only changes the drawing of the "
             "on-screen keyboard (grading uses the typed character).")
    layout_codes = fields.Text(default="{}", help="Physical keys seen for é è à ç ù in the keyboard check (JSON).")
    unlocked_keys = fields.Char(default=lambda self: "".join(K.INITIAL_KEYS), required=True,
                                help="The keys unlocked, in unlock order (the space bar included).")
    milestone_on = fields.Date(
        "Alphabet and accents mastered on",
        help="The day every letter a–z and é è à ç ù was unlocked and sure (95 % over its last 25 presses).")
    stat_ids = fields.One2many("homeschool.typing.key.stat", "profile_id", string="Keys")

    _student_unique = models.Constraint("unique(student_id)", "A learner has one typing profile.")

    # ------------------------------------------------------------------
    # keys and statistics
    # ------------------------------------------------------------------
    def _stat(self, char, create=True):
        self.ensure_one()
        Stat = self.env["homeschool.typing.key.stat"].sudo()
        stat = Stat.search([("profile_id", "=", self.id), ("char", "=", char)], limit=1)
        if not stat and create:
            stat = Stat.create({"profile_id": self.id, "student_id": self.student_id.id, "char": char})
        return stat

    def _stats(self):
        self.ensure_one()
        return {s.char: s for s in self.sudo().stat_ids}

    def _faded_keys(self):
        """The unlocked keys whose label has faded on the on-screen keyboard."""
        self.ensure_one()
        stats = self._stats()
        return [k for k in self.unlocked_keys if k in stats and stats[k].faded]

    def _weak_keys(self):
        """Unlocked keys not sure yet (too few presses or under 95 % over the last 25)."""
        self.ensure_one()
        stats = self._stats()
        return [k for k in self.unlocked_keys if k not in stats or not stats[k].sure]

    def _newest_keys(self):
        self.ensure_one()
        unlocked = self.unlocked_keys
        if len(unlocked) <= len(K.INITIAL_KEYS):
            return [k for k in unlocked if k != " "]
        for step in reversed(K.UNLOCK_STEPS):
            if all(k in unlocked for k in step):
                return list(step)
        return []

    @api.model
    def _clean_events(self, events):
        """Valid key events only: ``(expected, typed, code, ms)``."""
        out = []
        for ev in (events or [])[:MAX_EVENTS]:
            if not isinstance(ev, dict):
                continue
            expected = ev.get("e")
            typed = ev.get("t")
            if not isinstance(expected, str) or expected not in K.ALL_KEYS:
                continue
            if not isinstance(typed, str) or not typed or len(typed) > 2:
                continue
            try:
                ms = int(ev.get("ms") or 0)
            except (TypeError, ValueError):
                ms = 0
            ms = min(max(ms, 0), 600000)
            code = ev.get("c") if isinstance(ev.get("c"), str) else ""
            out.append((expected, typed, code[:24], ms))
        return out

    def _record(self, events, now=None):
        """Record key events (each one press of its expected key) and apply the rules:
        unlock the next step when every unlocked key is sure, date the milestone.
        Returns ``{"new_keys": [...], "milestone": bool}`` — never a figure."""
        self.ensure_one()
        me = self.sudo()
        clean = self._clean_events(events)
        by_char = {}
        for expected, typed, _code, ms in clean:
            by_char.setdefault(expected, []).append((typed == expected, typed, ms))
        for char, rows in by_char.items():
            me._stat(char)._add(rows)
        new_keys = me._check_unlock() if clean else []
        milestone = me._check_milestone(now=now) if clean else False
        return {"new_keys": new_keys, "milestone": milestone}

    def _all_sure(self, keys):
        stats = self._stats()
        return all(k in stats and stats[k].sure for k in keys)

    def _check_unlock(self):
        """At most one step: the next keys when every unlocked key is sure."""
        self.ensure_one()
        step = K.next_step(self.unlocked_keys)
        if not step or not self._all_sure(self.unlocked_keys):
            return []
        self.unlocked_keys = self.unlocked_keys + "".join(step)
        return list(step)

    def _check_milestone(self, now=None):
        self.ensure_one()
        if self.milestone_on:
            return False
        if not K.MILESTONE_KEYS <= set(self.unlocked_keys) or not self._all_sure(K.MILESTONE_KEYS):
            return False
        moment = now or fields.Datetime.now()
        self.milestone_on = self.student_id._practice_local_date(moment)
        return True

    # ------------------------------------------------------------------
    # the keyboard check
    # ------------------------------------------------------------------
    def _layout_codes(self):
        self.ensure_one()
        try:
            data = json.loads(self.layout_codes or "{}")
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def _needs_layout_check(self):
        self.ensure_one()
        return self.layout == K.LAYOUT_UNKNOWN

    def _set_layout(self, codes):
        """Store the keys seen for é è à ç ù and the layout they point to."""
        self.ensure_one()
        clean = {}
        for char in K.LAYOUT_CHECK_CHARS:
            seq = (codes or {}).get(char) if isinstance(codes, dict) else None
            if isinstance(seq, list):
                clean[char] = [str(c)[:24] for c in seq[:3] if isinstance(c, str) and c]
        self.sudo().write({"layout": K.classify_layout(clean), "layout_codes": json.dumps(clean)})
        return self.layout

    def _reset_layout(self):
        self.sudo().write({"layout": K.LAYOUT_UNKNOWN, "layout_codes": "{}"})

    # ------------------------------------------------------------------
    # what he types next
    # ------------------------------------------------------------------
    def _next_line(self, rng=None):
        """One line to type: real words and short phrases made of unlocked characters
        only, or letter groups while too few words fit. The newest and least sure keys
        come more often; several themes mix in a line."""
        self.ensure_one()
        rng = rng or random.Random()
        unlocked = self.unlocked_keys
        words = self.env["homeschool.typing.word"].sudo().search([])._fitting(unlocked)
        focus = set(self._newest_keys()) | set(self._weak_keys())
        focus.discard(" ")
        if len(words) < MIN_WORDS:
            return self._letter_groups(rng, focus, words)
        line, themes = [], []
        pool = list(words)
        while pool and len(line) < LINE_WORDS:
            weights = []
            for w in pool:
                weight = FOCUS_WEIGHT if focus & set(w.text) else 1.0
                weight *= SAME_THEME_WEIGHT ** themes.count(w.theme)
                weights.append(weight)
            pick = rng.choices(pool, weights=weights)[0]
            pool.remove(pick)
            line.append(pick.text)
            themes.append(pick.theme)
        return line

    def _letter_groups(self, rng, focus, words):
        letters = [k for k in self.unlocked_keys if k.isalpha()]
        focus_letters = [k for k in letters if k in focus] or letters
        line = []
        real = list(words)
        rng.shuffle(real)
        for i in range(LINE_GROUPS):
            if real and i % 3 == 2:
                line.append(real.pop().text)
                continue
            size = rng.choice((2, 3, 3, 4))
            if rng.random() < 0.3:
                group = rng.choice(focus_letters) * size  # « fff »
            else:
                group = "".join(rng.choice(focus_letters if rng.random() < 0.6 else letters) for _ in range(size))
                if not set(group) & set(focus_letters):
                    group = rng.choice(focus_letters) + group[1:]
            line.append(group)
        return line
