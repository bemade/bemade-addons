# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""The words and short phrases the trainer serves (a shared list, hand-written)."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import file_open

from . import keys as K
from .build import THEMES

WORDS_FILE = "homeschool_typing/data/words_fr.txt"


class TypingWord(models.Model):
    _name = "homeschool.typing.word"
    _description = "Typing word or phrase"
    _order = "theme, text"

    text = fields.Char(required=True, help="Lowercase; only the trainer's keys (a–z, é è à ç ù, ' , and spaces).")
    theme = fields.Selection(THEMES, required=True, default="everyday")
    letters = fields.Char(compute="_compute_letters", store=True, help="Its distinct characters, the space excluded.")
    active = fields.Boolean(default=True)

    _text_unique = models.Constraint("unique(text, theme)", "This word is already in the list for this theme.")

    @api.depends("text")
    def _compute_letters(self):
        for w in self:
            w.letters = "".join(sorted(set(w.text or "") - {" "}))

    @api.constrains("text")
    def _check_text(self):
        for w in self:
            if not w.text or not set(w.text) <= K.ALL_KEYS or w.text != w.text.strip():
                raise ValidationError(self.env._(
                    "« %(text)s »: only lowercase letters a–z, é è à ç ù, the apostrophe, the comma and single "
                    "spaces between words.", text=w.text))

    def _fitting(self, unlocked):
        """The words made only of ``unlocked`` characters."""
        keys = set(unlocked) | {" "}
        return self.filtered(lambda w: set(w.letters or "") <= keys)

    @api.model
    def _seed_default_words(self):
        """Add the seeded list (``data/words_fr.txt``) — what is already there (archived
        included) is left alone, so a parent's archive sticks."""
        existing = {(w.text, w.theme) for w in self.with_context(active_test=False).search([])}
        themes = dict(THEMES)
        theme = None
        vals = []
        with file_open(WORDS_FILE) as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                if line.startswith("#"):
                    name = line.lstrip("#").strip()
                    if name in themes:
                        theme = name
                    continue
                if theme and (line, theme) not in existing:
                    existing.add((line, theme))
                    vals.append({"text": line, "theme": theme})
        if vals:
            self.create(vals)
        return True
