# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Builds: every word typed places one block; a finished build goes to the gallery."""
import json

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from . import blueprints

THEMES = [
    ("blocks", "Blocks and mines"),
    ("bricks", "Building bricks"),
    ("printing", "3D printing"),
    ("dragons", "Dragons"),
    ("everyday", "Everyday"),
]
BOX = 12  # a blueprint fits in a 12 × 12 × 12 box


class TypingBuildTemplate(models.Model):
    _name = "homeschool.typing.build.template"
    _description = "Typing build (blueprint)"
    _order = "sequence, id"

    name = fields.Char(required=True)
    code = fields.Char(required=True, help="Stable key of a seeded blueprint.")
    sequence = fields.Integer(default=10, help="Builds are offered in this order (small ones first).")
    theme = fields.Selection(THEMES, required=True, default="blocks")
    blueprint = fields.Text(required=True, default="[]",
                            help="JSON list of blocks [x, y, z, \"#rrggbb\"], in placing order (bottom up).")
    block_count = fields.Integer(compute="_compute_block_count", store=True)
    requires_milestone = fields.Boolean(
        "After the milestone", help="Offered only once the learner has mastered the alphabet and the accents "
                                    "(his celebration), and then first.")
    active = fields.Boolean(default=True)

    _code_unique = models.Constraint("unique(code)", "A blueprint code is unique.")

    @api.depends("blueprint")
    def _compute_block_count(self):
        for t in self:
            t.block_count = len(t._blocks())

    def _blocks(self):
        self.ensure_one()
        try:
            data = json.loads(self.blueprint or "[]")
        except ValueError:
            return []
        return data if isinstance(data, list) else []

    @api.constrains("blueprint")
    def _check_blueprint(self):
        for t in self:
            cells = set()
            for block in t._blocks():
                ok = isinstance(block, list) and len(block) == 4 and all(isinstance(v, int) for v in block[:3]) \
                    and isinstance(block[3], str)
                if not ok or not all(0 <= v < BOX for v in block[:3]):
                    raise ValidationError(self.env._("Blueprint %(name)s: each block is [x, y, z, colour] inside "
                                                     "a 12 × 12 × 12 box.", name=t.name))
                x, y, z, _c = block
                rests = y == 0 or any(n in cells for n in ((x, y - 1, z), (x - 1, y, z), (x + 1, y, z),
                                                         (x, y, z - 1), (x, y, z + 1)))
                if (x, y, z) in cells or not rests:
                    raise ValidationError(self.env._("Blueprint %(name)s: block %(block)s is placed twice or "
                                                     "floats.", name=t.name, block=block))
                cells.add((x, y, z))

    @api.model
    def _seed_default_templates(self):
        """Create (or refresh) the seeded blueprints by code; idempotent."""
        for seq, (code, name, theme, blocks, after_milestone) in enumerate(blueprints.all_blueprints(), start=1):
            vals = {"name": name, "theme": theme, "sequence": seq * 10, "blueprint": json.dumps(blocks),
                    "requires_milestone": after_milestone}
            existing = self.with_context(active_test=False).search([("code", "=", code)], limit=1)
            if existing:
                existing.write({"blueprint": vals["blueprint"], "requires_milestone": after_milestone})
            else:
                self.create(dict(vals, code=code))
        return True


class TypingBuild(models.Model):
    _name = "homeschool.typing.build"
    _description = "Typing build of a learner"
    _inherit = ["homeschool.company.mixin"]
    _order = "done_on desc, id desc"

    student_id = fields.Many2one("homeschool.student", required=True, ondelete="cascade", index=True, check_company=True)
    template_id = fields.Many2one("homeschool.typing.build.template", required=True, ondelete="restrict")
    name = fields.Char(related="template_id.name")
    block_count = fields.Integer(related="template_id.block_count")
    blocks_placed = fields.Integer(readonly=True)
    state = fields.Selection([("building", "Building"), ("done", "Finished")], default="building", required=True)
    done_on = fields.Date("Finished on")

    def _place(self):
        self.ensure_one()
        if self.state != "building":
            return
        placed = min(self.blocks_placed + 1, self.block_count)
        vals = {"blocks_placed": placed}
        if placed >= self.block_count:
            vals.update(state="done", done_on=self.student_id._practice_today())
        self.write(vals)

    def _payload(self):
        """What the screen draws: the name, the blueprint and how many blocks are in."""
        self.ensure_one()
        return {"id": self.id, "name": self.template_id.name, "blocks": self.template_id._blocks(),
                "placed": self.blocks_placed, "done": self.state == "done"}
