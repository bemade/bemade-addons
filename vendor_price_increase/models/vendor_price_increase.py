# Copyright 2026 Bemade Inc. (https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0)

from collections import defaultdict
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Command
from odoo.tools import float_compare, float_is_zero, float_round

# Inputs whose change makes a preview stale.
PLAN_INPUTS = {
    "partner_id",
    "percent",
    "date_start",
    "categ_ids",
    "skip_undated",
    "skip_old",
    "company_id",
}


class VendorPriceIncrease(models.Model):
    _name = "vendor.price.increase"
    _description = "Vendor Price Increase"
    _order = "id desc"

    name = fields.Char(compute="_compute_name", store=True)
    partner_id = fields.Many2one(
        "res.partner",
        string="Vendor",
        required=True,
        ondelete="restrict",
        help="Only the prices recorded on this partner change, not those of its "
        "contacts or of a company under it.",
    )
    percent = fields.Float(
        string="Increase (%)",
        digits=(16, 2),
        required=True,
        help="Each price is multiplied by 1 + this percentage, then rounded to "
        "the Product Price precision.",
    )
    date_start = fields.Date(
        string="Start Date",
        required=True,
        default=fields.Date.context_today,
        help="The raised prices start on this date; the prices they replace end "
        "the day before.",
    )
    categ_ids = fields.Many2many(
        "product.category",
        string="Product Categories",
        help="Only products in these categories or their child categories. "
        "Leave empty for every price of the vendor.",
    )
    skip_undated = fields.Boolean(
        string="Leave Out Undated Prices",
        help="Do not change a price that has no start date.",
    )
    skip_old = fields.Boolean(
        string="Leave Out Old Prices",
        help="Do not change a price that started more than a year before the "
        "start date.",
    )
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    state = fields.Selection(
        [("draft", "Draft"), ("previewed", "Previewed"), ("done", "Done")],
        default="draft",
        required=True,
        copy=False,
    )
    line_ids = fields.One2many(
        "vendor.price.increase.line", "increase_id", string="Prices", copy=False
    )
    count_raise = fields.Integer(string="Prices Raised", compute="_compute_counts")
    count_end = fields.Integer(string="Prices Ended", compute="_compute_counts")
    count_skip = fields.Integer(string="Prices Left Out", compute="_compute_counts")
    count_undated = fields.Integer(
        string="Undated Prices", compute="_compute_counts"
    )
    count_old = fields.Integer(string="Old Prices", compute="_compute_counts")

    @api.depends("partner_id", "percent", "date_start")
    def _compute_name(self):
        for increase in self:
            increase.name = "%s +%s %% %s" % (
                increase.partner_id.name or "",
                ("%f" % (increase.percent or 0.0)).rstrip("0").rstrip("."),
                increase.date_start or "",
            )

    @api.depends("line_ids.action", "line_ids.is_undated", "line_ids.is_old")
    def _compute_counts(self):
        for increase in self:
            lines = increase.line_ids
            increase.count_raise = len(lines.filtered(lambda line: line.action == "raise"))
            increase.count_end = len(lines.filtered(lambda line: line.action == "end"))
            increase.count_skip = len(lines.filtered(lambda line: line.action == "skip"))
            increase.count_undated = len(lines.filtered("is_undated"))
            increase.count_old = len(lines.filtered("is_old"))

    @api.constrains("percent")
    def _check_percent(self):
        for increase in self:
            if increase.percent <= 0:
                raise ValidationError(
                    self.env._("The increase must be above 0 %.")
                )

    def write(self, vals):
        if PLAN_INPUTS & set(vals) and "state" not in vals:
            previewed = self.filtered(lambda i: i.state == "previewed")
            if previewed:
                vals = dict(vals, state="draft")
                super(VendorPriceIncrease, previewed).write(vals)
                vals.pop("state")
                return super(VendorPriceIncrease, self - previewed).write(vals)
        return super().write(vals)

    # ------------------------------------------------------------------
    # Buttons
    # ------------------------------------------------------------------
    def action_preview(self):
        for increase in self:
            if increase.state == "done":
                raise UserError(
                    self.env._("A confirmed increase cannot be previewed again.")
                )
            increase.write(
                {
                    "line_ids": [Command.clear()]
                    + [Command.create(vals) for vals in increase._plan()],
                    "state": "previewed",
                }
            )
        return True

    def action_confirm(self):
        for increase in self:
            if increase.state != "previewed":
                raise UserError(
                    self.env._("Preview the increase before confirming it.")
                )
            # Plan again: prices may have changed since the preview.
            increase.write(
                {
                    "line_ids": [Command.clear()]
                    + [Command.create(vals) for vals in increase._plan()]
                }
            )
            increase._apply()
            increase.write({"state": "done"})
        return True

    def action_reset_draft(self):
        for increase in self:
            if increase.state == "done":
                raise UserError(
                    self.env._("A confirmed increase cannot be reset.")
                )
            increase.write({"state": "draft", "line_ids": [Command.clear()]})
        return True

    # ------------------------------------------------------------------
    # Planning (no writes to vendor prices)
    # ------------------------------------------------------------------
    def _price_domain(self):
        """The vendor's prices the increase may touch: in force at the start
        date, or starting on or after it (those block their product and
        quantity break)."""
        self.ensure_one()
        Info = self.env["product.supplierinfo"]
        domain = [
            ("partner_id", "=", self.partner_id.id),
            ("company_id", "in", [self.company_id.id, False]),
            ("product_tmpl_id", "!=", False),
            "|",
            ("date_end", "=", False),
            ("date_end", ">=", self.date_start),
        ]
        if "purchase_requisition_line_id" in Info._fields:
            # A price copied from a purchase agreement belongs to the agreement.
            domain.append(("purchase_requisition_line_id", "=", False))
        if self.categ_ids:
            domain.append(("product_tmpl_id.categ_id", "child_of", self.categ_ids.ids))
        return domain

    def _buy_order(self, price):
        """Core ``_select_seller`` order: net price in the company currency,
        then sequence, then id."""
        net = price.currency_id._convert(
            price.price_discounted,
            self.company_id.currency_id,
            self.company_id,
            self.date_start,
            round=False,
        )
        return (net, price.sequence, price.id)

    def _plan(self):
        """Return the values of the increase's lines. Writes nothing."""
        self.ensure_one()
        start = self.date_start
        old_before = start - relativedelta(years=1)
        digits = self.env["decimal.precision"].precision_get("Product Price")
        prices = (
            self.env["product.supplierinfo"]
            .with_context(active_test=False)
            .search(self._price_domain(), order="product_tmpl_id, min_qty, id")
        )
        groups = defaultdict(lambda: self.env["product.supplierinfo"])
        for price in prices:
            key = (
                price.product_tmpl_id.id,
                price.product_id.id,
                float_round(price.min_qty, precision_digits=6),
            )
            groups[key] |= price

        plan = []
        for group in groups.values():
            current = group.filtered(
                lambda p: not p.date_start or p.date_start < start
            )
            if not current:
                continue
            newer = group - current
            newer_date = min(newer.mapped("date_start")) if newer else False

            def line_vals(price, action, reason=False, new_price=0.0):
                return {
                    "supplierinfo_id": price.id,
                    "product_tmpl_id": price.product_tmpl_id.id,
                    "product_id": price.product_id.id,
                    "min_qty": price.min_qty,
                    "currency_id": price.currency_id.id,
                    "price": price.price,
                    "discount": price.discount,
                    "date_start": price.date_start,
                    "date_end": price.date_end,
                    "new_price": new_price,
                    "action": action,
                    "reason": reason,
                    "newer_date": newer_date if reason == "newer" else False,
                    "is_undated": not price.date_start,
                    "is_old": bool(price.date_start and price.date_start < old_before),
                }

            if newer:
                plan += [line_vals(p, "skip", "newer") for p in current]
                continue
            best = min(current, key=self._buy_order)
            new_price = float_round(
                best.price * (1 + self.percent / 100), precision_digits=digits
            )
            reason = False
            if float_is_zero(best.price, precision_digits=digits):
                reason = "zero"
            elif self.skip_undated and not best.date_start:
                reason = "undated"
            elif self.skip_old and best.date_start and best.date_start < old_before:
                reason = "old"
            elif not float_compare(new_price, best.price, precision_digits=digits):
                reason = "rounding"
            if reason:
                plan.append(line_vals(best, "skip", reason))
                plan += [
                    line_vals(p, "skip", "other_left_out") for p in current - best
                ]
                continue
            plan.append(line_vals(best, "raise", new_price=new_price))
            plan += [line_vals(p, "end") for p in current - best]
        return plan

    # ------------------------------------------------------------------
    # Apply
    # ------------------------------------------------------------------
    def _apply(self):
        """Create the raised copies, then end the prices they replace."""
        self.ensure_one()
        Info = self.env["product.supplierinfo"].with_context(
            tracking_disable=True, mail_create_nolog=True, mail_notrack=True
        )
        raised = self.line_ids.filtered(lambda line: line.action == "raise")
        ended = self.line_ids.filtered(lambda line: line.action == "end")
        create_vals = []
        for line in raised:
            create_vals += (
                line.supplierinfo_id.with_env(Info.env)
                .copy_data({"price": line.new_price, "date_start": self.date_start})
            )
        copies = Info.create(create_vals)
        for line, copy in zip(raised, copies):
            line.new_supplierinfo_id = copy
        (raised | ended).supplierinfo_id.with_env(Info.env).write(
            {"date_end": self.date_start - timedelta(days=1)}
        )


class VendorPriceIncreaseLine(models.Model):
    _name = "vendor.price.increase.line"
    _description = "Vendor Price Increase Line"
    _order = "increase_id, product_tmpl_id, min_qty, id"

    increase_id = fields.Many2one(
        "vendor.price.increase", required=True, ondelete="cascade", index=True
    )
    supplierinfo_id = fields.Many2one(
        "product.supplierinfo", string="Vendor Price", ondelete="set null"
    )
    new_supplierinfo_id = fields.Many2one(
        "product.supplierinfo", string="New Vendor Price", ondelete="set null"
    )
    product_tmpl_id = fields.Many2one("product.template", string="Product")
    product_id = fields.Many2one("product.product", string="Product Variant")
    min_qty = fields.Float(string="Quantity", digits="Product Unit of Measure")
    currency_id = fields.Many2one("res.currency")
    price = fields.Float(string="Current Price", digits="Product Price")
    discount = fields.Float(string="Discount (%)", digits="Discount")
    date_start = fields.Date(string="Current Start")
    date_end = fields.Date(string="Current End")
    new_price = fields.Float(digits="Product Price")
    action = fields.Selection(
        [("raise", "Raised"), ("end", "Ended"), ("skip", "Left out")],
        required=True,
    )
    reason = fields.Selection(
        [
            ("zero", "Zero price"),
            ("rounding", "Too small to change after rounding"),
            ("newer", "A newer price exists"),
            ("undated", "No start date"),
            ("old", "Started more than a year earlier"),
            ("other_left_out", "Odoo buys at another price that is left out"),
        ],
        string="Why Left Out",
    )
    newer_date = fields.Date(string="Newer Price From")
    is_undated = fields.Boolean(string="Undated")
    is_old = fields.Boolean(string="Old")
