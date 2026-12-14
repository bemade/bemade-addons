# -*- coding: utf-8 -*-
"""Card = pattern, fresh each time (task 135).

An item is a *pattern*: its versions are its authored variants (the item's own content is
version #1) and, when the item names a ``generator``, any number of generated ones. Each
showing draws a version the learner has not seen recently (``_draw_version``); mastery stays
per item, so units, quests and the mastery bonus keep their meaning. Times tables have one
version and never change."""
import logging
import random

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .. import generators
from ..generators import catalog, core
from . import figures

_logger = logging.getLogger(__name__)

RECENT_MAX = 5  # K = min(5, n - 1) versions avoided per learner and item  [C]
GENERATED_SHARE = 0.7  # an item with both: about 7 draws in 10 are generated  [C]


class PracticeItemVariant(models.Model):
    """An authored version of a card (the item's own content is version #1)."""
    _name = "homeschool.practice.item.variant"
    _description = "Practice item version"
    _order = "item_id, sequence, id"
    _rec_name = "prompt"

    item_id = fields.Many2one("homeschool.practice.item", required=True, ondelete="cascade", index=True)
    unit_id = fields.Many2one(related="item_id.unit_id", store=True, index=True)
    deck_id = fields.Many2one(related="item_id.deck_id", store=True)
    company_id = fields.Many2one(related="item_id.company_id", store=True, index=True)
    sequence = fields.Integer(default=10)
    prompt = fields.Char(required=True, translate=True)
    answer = fields.Char(required=True)
    options = fields.Char(
        help="Choices cards: the options separated by « | », the right one starred (« a|*à »). "
             "Empty for a keypad card.")
    hint = fields.Char(translate=True, help="Empty: the item's hint.")
    figure_spec = fields.Char("Figure spec", help="Empty: the item's figure.")
    source = fields.Selection([("original", "Original card"), ("authored", "Authored")],
                              required=True, default="authored")
    active = fields.Boolean(default=True)

    @api.constrains("answer", "options", "item_id")
    def _check_version(self):
        for v in self:
            opts = catalog.parse_options(v.options or "")
            mode = v.item_id.answer_mode
            if mode in core.BOARD_MODES:  # ordering / matching / line / shade (tasks 137, 142): the answer holds the board
                if opts or core.mode_of({"answer": v.answer}) != mode or core.tile_problems(mode, v.answer):
                    raise ValidationError(self.env._(
                        "A version of an ordering or matching item has no options and an answer of the "
                        "item's kind (%(key)s).", key=v.item_id.key))
                continue
            if mode == "choices":
                if not opts or len(opts) < 2 or sum(ok for _lb, ok in opts) != 1:
                    raise ValidationError(self.env._(
                        "A version of a choices item has two options or more, exactly one starred (%(key)s).",
                        key=v.item_id.key))
                if next(lb for lb, ok in opts if ok) != v.answer:
                    raise ValidationError(self.env._(
                        "The starred option is the version's answer (%(key)s).", key=v.item_id.key))
            elif opts or not (v.answer or "").isdigit():
                raise ValidationError(self.env._(
                    "A version of a keypad item has a digits-only answer and no options (%(key)s).",
                    key=v.item_id.key))

    def _as_version(self):
        self.ensure_one()
        item = self.item_id
        if self.source == "original":
            # the original card is read live from the item: a parent's edit applies at once
            return dict(item._original_version(), variant_id=self.id, key="v:%s" % self.id)
        figure = self.figure_spec or item.figure_spec or ""
        return {
            "variant_id": self.id, "key": "v:%s" % self.id, "prompt": self.prompt, "answer": self.answer,
            "options": catalog.parse_options(self.options or ""),
            "hint": self.hint or item.hint or "", "figure": figure,
        }


class PracticeItem(models.Model):
    _inherit = "homeschool.practice.item"

    generator = fields.Char(
        help="A registered card generator (e.g. « math_conversions.convert »): every showing may draw a "
             "fresh version of this card.")
    generator_params = fields.Char("Generator settings", help="The generator's settings, « key=value » words.")
    variant_ids = fields.One2many("homeschool.practice.item.variant", "item_id", string="Versions")
    variant_count = fields.Integer(compute="_compute_variant_count", string="Authored versions")

    @api.model_create_multi
    def create(self, vals_list):
        items = super().create(vals_list)
        items._ensure_original_variant()
        return items

    @api.depends("variant_ids")
    def _compute_variant_count(self):
        for item in self:
            item.variant_count = len(item.variant_ids)

    @api.constrains("generator", "generator_params", "answer_mode")
    def _check_generator(self):
        for item in self.filtered("generator"):
            try:
                v = core.realize(item.generator, item.generator_params or "", random.Random(0))
            except (core.GeneratorError, KeyError, ValueError, IndexError) as e:
                raise ValidationError(self.env._("This generator can't draw a card (%(key)s): %(err)s",
                                                 key=item.key, err=e)) from e
            if v["mode"] != item.answer_mode:
                raise ValidationError(self.env._(
                    "The generator draws cards of another answer mode (%(key)s).", key=item.key))

    def _ensure_original_variant(self):
        """The item's own content as version #1 (once). Returns the items that got one."""
        Variant = self.env["homeschool.practice.item.variant"].sudo().with_context(active_test=False)
        have = set(Variant.search([("item_id", "in", self.ids)]).item_id.ids)
        todo = self.filtered(lambda i: i.id not in have)
        vals_list = []
        for item in todo:
            vals = {"item_id": item.id, "sequence": 0, "source": "original", "prompt": item.prompt,
                    "answer": item.answer}
            if item.answer_mode == "choices":
                vals["options"] = "|".join(("*" if c.correct else "") + c.label
                                           for c in item.choice_ids.sorted(lambda c: (c.sequence, c.id)))
            vals_list.append(vals)
        Variant.create(vals_list)
        return todo

    def _varies(self):
        """More than one version: a generator, or two authored versions or more."""
        self.ensure_one()
        return bool(self.generator) or len(self.variant_ids) > 1

    def _fixed_choice_order(self):
        """Every card of the unit offers the same options (« a » ou « à »): the screen keeps
        the written order (UC-24)."""
        self.ensure_one()
        sets = {frozenset(i.choice_ids.mapped("label"))
                for i in self.unit_id.item_ids if i.answer_mode == "choices"}
        return len(sets) == 1

    def _draw_version(self, student, rng):
        """One version of the card for this learner: never one of the last K he was shown
        (K = min(5, versions − 1)); the original card the first time he meets the item.
        Returns a dict: ``variant_id`` (False for a generated one), ``key``, ``prompt``,
        ``answer``, ``options`` (``[(label, correct)]``), ``hint``, ``figure`` (a spec)."""
        self.ensure_one()
        variants = self.variant_ids.sorted(lambda v: (v.sequence, v.id))
        if not variants:
            return self._original_version()
        if not self._varies():
            return variants[0]._as_version()
        recent = self.env["homeschool.practice.attempt"].sudo().search(
            [("student_id", "=", student.id), ("item_id", "=", self.id), ("version_key", "!=", False)],
            order="id desc", limit=RECENT_MAX)
        if not recent:
            original = variants.filtered(lambda v: v.source == "original")[:1] or variants[0]
            return original._as_version()
        n = float("inf") if self.generator else len(variants)
        k = int(min(RECENT_MAX, n - 1))
        avoid = set(recent[:k].mapped("version_key"))
        # a generated twin of a recent card counts too: same prompt AND same right answer (a
        # card whose prompt never changes, « Lequel est un nombre carré ? », varies by its answer)
        avoid_text = {(a.shown_prompt, a.shown_answer) for a in recent[:k]}
        authored = [v for v in variants if "v:%s" % v.id not in avoid]
        if self.generator and (not authored or rng.random() < GENERATED_SHARE):
            for _try in range(20):
                try:
                    v = core.realize(self.generator, self.generator_params or "", rng)
                except core.GeneratorError:
                    _logger.exception("practice generator %s failed on %s", self.generator, self.key)
                    break
                key = core.version_key(v)
                if key not in avoid and (v["prompt"], v["answer"]) not in avoid_text:
                    v.update(variant_id=False, key=key, hint=v["hint"] or self.hint or "",
                             figure=v["figure"] or self.figure_spec or "")
                    return v
        if authored:
            return authored[rng.randrange(len(authored))]._as_version()
        return variants[rng.randrange(len(variants))]._as_version()

    def _original_version(self):
        self.ensure_one()
        return {
            "variant_id": False, "key": "item", "prompt": self.prompt, "answer": self.answer,
            "options": [(c.label, c.correct) for c in self.choice_ids.sorted(lambda c: (c.sequence, c.id))],
            "hint": self.hint or "", "figure": self.figure_spec or "",
        }

    @staticmethod
    def _figure_uri(spec):
        import base64
        if not spec:
            return ""
        return "data:image/svg+xml;base64," + base64.b64encode(figures.render(spec).encode()).decode()

    def _check_shown(self, answer, given):
        """The same rule as ``_is_correct``, against a shown version's answer."""
        self.ensure_one()
        given = (given or "").strip()
        if self.answer_mode == "keypad":
            return given.lstrip("0") == (answer or "").lstrip("0") if given.isdigit() else False
        if self.answer_mode in core.BOARD_MODES:
            return core.tiles_correct(self.answer_mode, answer, given)
        return given == answer

    def _parts_right(self, answer, given):
        """Ordering / matching (task 137): the indices of the parts placed right (the slots,
        or the left labels in the answer's order). Empty for the other modes."""
        self.ensure_one()
        if self.answer_mode not in core.BOARD_MODES:
            return []
        return core.parts_right(self.answer_mode, answer, (given or "").strip())


class PracticeReport(models.Model):
    """« Bizarre ? »: a learner flags a card that reads wrong, after answering it. Parents
    read the list and close each report (fixed / dismissed). No effect on scoring."""
    _name = "homeschool.practice.report"
    _description = "Practice card report"
    _inherit = ["homeschool.company.mixin"]
    _order = "create_date desc, id desc"
    _rec_name = "prompt"

    student_id = fields.Many2one("homeschool.student", required=True, ondelete="cascade", index=True,
                                 check_company=True)
    item_id = fields.Many2one("homeschool.practice.item", required=True, ondelete="cascade", index=True)
    unit_id = fields.Many2one(related="item_id.unit_id", store=True)
    deck_id = fields.Many2one(related="item_id.deck_id", store=True)
    attempt_id = fields.Many2one("homeschool.practice.attempt", ondelete="set null", index=True)
    variant_id = fields.Many2one("homeschool.practice.item.variant", ondelete="set null")
    generator = fields.Char(related="item_id.generator")
    prompt = fields.Char("Shown card", required=True)
    answer = fields.Char("Expected answer")
    options = fields.Char("Shown choices")
    given = fields.Char("Answer given")
    state = fields.Selection([("new", "New"), ("fixed", "Fixed"), ("dismissed", "Dismissed")],
                             required=True, default="new", index=True)
    note = fields.Text()

    _attempt_unique = models.Constraint("unique(attempt_id)", "A shown card is reported once.")

    def action_fixed(self):
        self.write({"state": "fixed"})

    def action_dismiss(self):
        self.write({"state": "dismissed"})

    def action_reopen(self):
        self.write({"state": "new"})


def load_variety(env, set_name, decks=None):
    """Attach the shipped variety of a card set (``data/variety/<set>*.csv``) to the loaded
    items of ``decks`` (default: every deck): each item gets its original content as version
    #1, its generator (when it has none yet) and its authored versions (matched by prompt).
    Idempotent; an item a parent gave another generator keeps it. Returns the items touched."""
    Item = env["homeschool.practice.item"].sudo().with_context(active_test=False)
    pats, vars_ = catalog.patterns(set_name), catalog.variants(set_name)
    keys = {c["key"] for c in catalog.cards(set_name)}
    domain = [("key", "in", list(keys))]
    if decks is not None:
        domain.append(("deck_id", "in", decks.ids))
    items = Item.search(domain)
    items._ensure_original_variant()
    Variant = env["homeschool.practice.item.variant"].sudo()
    for item in items:
        gen = pats.get(item.key)
        if gen and not item.generator and gen[0] in generators.REGISTRY:
            item.write({"generator": gen[0], "generator_params": gen[1]})
        mode_ok = [v for v in vars_.get(item.key, []) if core.mode_of(v) == item.answer_mode]
        if mode_ok:
            have = set(item.with_context(active_test=False).variant_ids.mapped("prompt"))
            new = []
            for i, v in enumerate(mode_ok, start=1):
                prompt = core.nbsp(v["prompt"])
                if prompt in have:
                    continue
                have.add(prompt)
                new.append({
                    "item_id": item.id, "sequence": i, "source": "authored", "prompt": prompt,
                    "answer": core.nbsp(v["answer"]) if v["options"] else core.canonical(item.answer_mode, v["answer"]),
                    "options": "|".join(("*" if ok else "") + core.nbsp(lb) for lb, ok in v["options"]) or False,
                    "hint": core.nbsp(v["hint"]) if v["hint"] else False,
                    "figure_spec": v["figure"] or False,
                })
            if new:
                Variant.create(new)
    return items
