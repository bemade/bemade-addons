from markupsafe import Markup

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError, ValidationError

from ..models.product_merge_service import BLOCK, UNCLASSIFIED


class ProductStockMoveWizard(models.TransientModel):
    _name = "product.stock.move.wizard"
    _description = "Move Stock to Another Product"

    source_template_id = fields.Many2one(
        "product.template",
        string="Source Product Template",
        default=lambda self: self._default_source_template(),
        readonly=True,
    )
    source_product_id = fields.Many2one(
        "product.product",
        required=True,
        default=lambda self: self._default_source_product(),
        domain="[('product_tmpl_id', '=', source_template_id)] if source_template_id else []",
        context={"active_test": False},
        help="The product the stock is recorded under (it can be archived).",
    )
    source_uom_id = fields.Many2one(related="source_product_id.uom_id", string="Source Unit")
    target_product_id = fields.Many2one(
        "product.product",
        required=True,
        domain="[('id', '!=', source_product_id), ('is_storable', '=', True)]",
        help="The product that should hold the stock.",
    )
    target_uom_id = fields.Many2one(related="target_product_id.uom_id", string="Target Unit")
    uom_related = fields.Boolean(compute="_compute_uom_related")
    uom_factor = fields.Float(
        string="Target Units per Source Unit",
        default=1.0,
        digits="Product Unit",
        help="Used when the two units of measure are unrelated: "
        "1 source unit = this many target units. Quantities and unit costs are converted with it.",
    )
    line_ids = fields.One2many(
        "product.stock.move.wizard.line",
        "wizard_id",
        string="Stock",
        compute="_compute_line_ids",
        store=True,
        readonly=False,
    )
    merge = fields.Boolean(
        help="After moving all the stock, move the product's other references (quotations, "
        "RFQs, vendor prices, rules...) to the target, keep its part number as an alternate "
        "part number of the target, and archive it.",
    )
    has_blocking = fields.Boolean(compute="_compute_merge_check")
    blocking_html = fields.Html(compute="_compute_merge_check", sanitize=False)
    warning_html = fields.Html(compute="_compute_merge_check", sanitize=False)

    # ------------------------------------------------------------------
    # Defaults
    # ------------------------------------------------------------------

    def _active_records(self):
        model = self.env.context.get("active_model")
        active_id = self.env.context.get("active_id")
        if model in ("product.product", "product.template") and active_id:
            return self.env[model].with_context(active_test=False).browse(active_id).exists()
        return None

    def _default_source_template(self):
        record = self._active_records()
        if record and record._name == "product.template":
            return record
        return False

    def _default_source_product(self):
        record = self._active_records()
        if not record:
            return False
        if record._name == "product.product":
            return record
        variants = record.with_context(active_test=False).product_variant_ids
        active = variants.filtered("active")
        return (active if len(active) == 1 else variants[:1] if len(variants) == 1 else False) or False

    # ------------------------------------------------------------------
    # Computes and constraints
    # ------------------------------------------------------------------

    @api.depends("source_product_id", "target_product_id")
    def _compute_uom_related(self):
        for wizard in self:
            source, target = wizard.source_product_id, wizard.target_product_id
            wizard.uom_related = bool(
                source and target and source.uom_id._has_common_reference(target.uom_id))

    @api.depends("source_product_id")
    def _compute_line_ids(self):
        for wizard in self:
            commands = [Command.clear()]
            if wizard.source_product_id:
                quants = self.env["stock.quant"].search([
                    ("product_id", "=", wizard.source_product_id.id),
                    ("location_id.usage", "=", "internal"),
                    ("quantity", ">", 0),
                    ("company_id", "in", self.env.companies.ids),
                ], order="location_id, id")
                for quant in quants:
                    available = max(quant.quantity - quant.reserved_quantity, 0.0)
                    commands.append(Command.create({
                        "quant_id": quant.id,
                        "quantity_to_move": available,
                    }))
            wizard.line_ids = commands

    @api.depends("source_product_id", "target_product_id", "merge")
    def _compute_merge_check(self):
        service = self.env["product.merge.service"]
        for wizard in self:
            wizard.has_blocking = False
            wizard.blocking_html = False
            wizard.warning_html = False
            if not (wizard.merge and wizard.source_product_id):
                continue
            blocking = wizard._blocking_references()
            wizard.has_blocking = bool(blocking)
            wizard.blocking_html = service._references_html(blocking)
            others = service._scan_other_references(wizard.source_product_id)
            if others:
                wizard.warning_html = Markup("<ul>%s</ul>") % Markup("").join(
                    Markup("<li>%s</li>") % o for o in others)

    def _blocking_references(self):
        self.ensure_one()
        scan = self.env["product.merge.service"]._scan_references(
            self.source_product_id, self.target_product_id or None, stock_will_move=True)
        return [r for r in scan if r["category"] in (BLOCK, UNCLASSIFIED)]

    @api.constrains("source_product_id", "target_product_id", "uom_factor")
    def _check_products(self):
        for wizard in self:
            source, target = wizard.source_product_id, wizard.target_product_id
            if source == target:
                raise ValidationError(_("Choose a target product different from the source."))
            tracked = (source | target).filtered(lambda p: p.tracking != "none")
            if tracked:
                raise ValidationError(_(
                    "Lot or serial tracked products can't be handled by this tool yet: %s",
                    ", ".join(tracked.mapped("display_name"))))
            if not target.is_storable:
                raise ValidationError(_("The target product must be tracked in inventory."))
            if source.company_id and target.company_id and source.company_id != target.company_id:
                raise ValidationError(_("The two products must belong to the same company."))
            if not source.uom_id._has_common_reference(target.uom_id) and wizard.uom_factor <= 0:
                raise ValidationError(_("The conversion factor must be greater than zero."))

    # ------------------------------------------------------------------
    # Action
    @api.onchange("merge")
    def _onchange_merge_full_quantity(self):
        """Merge moves all the stock: show the full quantity on every line."""
        if self.merge:
            for line in self.line_ids:
                line.quantity_to_move = line.quant_id.quantity

    # ------------------------------------------------------------------

    def action_confirm(self):
        self.ensure_one()
        if not self.env.user.has_group("stock.group_stock_manager"):
            raise UserError(_("Only inventory administrators can move stock between products."))
        service = self.env["product.merge.service"]
        source = self.source_product_id.with_context(active_test=False)
        target = self.target_product_id
        lines = []
        for line in self.line_ids:
            quant = line.quant_id
            if quant.product_id != source:
                raise UserError(_("The stock list is out of date; open the tool again."))
            uom = source.uom_id
            # A merge always moves everything. The column is read-only in that mode and the
            # web client doesn't send read-only values back, so don't trust the line there.
            qty = quant.quantity if self.merge else line.quantity_to_move
            if uom.compare(qty, 0) < 0:
                raise UserError(_("A quantity to move can't be negative."))
            available = quant.quantity - quant.reserved_quantity
            if uom.compare(qty, available) > 0:
                raise UserError(_(
                    "Only %(available)s %(uom)s can be moved from %(location)s "
                    "(the rest is reserved or no longer there).",
                    available=available, uom=uom.name, location=quant.location_id.display_name))
            lines.append((quant, qty))
        if self.merge:
            blocking = self._blocking_references()
            if blocking:
                raise UserError(service._blocking_message(blocking))
        elif not any(not source.uom_id.is_zero(qty) for _quant, qty in lines):
            raise UserError(_("There is no quantity to move."))
        factor = self.uom_factor or 1.0
        moved = service._move_stock(source, target, lines, factor=factor)
        summary = service._merge(source, target, factor=factor) if self.merge else None
        service._post_note(source, target, moved, merge_summary=summary)
        return {
            "type": "ir.actions.act_window",
            "res_model": "product.template",
            "res_id": target.product_tmpl_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }


class ProductStockMoveWizardLine(models.TransientModel):
    _name = "product.stock.move.wizard.line"
    _description = "Move Stock to Another Product: Line"
    _order = "location_id, id"

    wizard_id = fields.Many2one("product.stock.move.wizard", required=True, ondelete="cascade")
    quant_id = fields.Many2one("stock.quant", required=True, ondelete="cascade")
    location_id = fields.Many2one(related="quant_id.location_id", store=True)
    package_id = fields.Many2one(related="quant_id.package_id")
    quantity = fields.Float(related="quant_id.quantity", string="On Hand")
    reserved_quantity = fields.Float(related="quant_id.reserved_quantity", string="Reserved")
    uom_id = fields.Many2one(related="quant_id.product_uom_id", string="Unit")
    quantity_to_move = fields.Float(string="Quantity to Move", digits="Product Unit")
