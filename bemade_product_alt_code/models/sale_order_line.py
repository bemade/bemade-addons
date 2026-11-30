from odoo import api, fields, models


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"

    alt_code_id = fields.Many2one(
        "product.alt.code",
        string="Part Number",
        compute="_compute_alt_code_id",
        store=True,
        readonly=False,
        precompute=True,
        index="btree_not_null",
        domain="[('company_id', 'in', [company_id, False])]",
        help="Alternate part number of the product. Choosing one sets the product "
        "and puts the part number's description on the line.",
    )

    @api.depends("product_id")
    def _compute_alt_code_id(self):
        for line in self:
            if line.alt_code_id and line.alt_code_id.product_id != line.product_id:
                line.alt_code_id = False
            else:
                line.alt_code_id = line.alt_code_id

    @api.onchange("alt_code_id")
    def _onchange_alt_code_id(self):
        for line in self:
            if line.alt_code_id and line.alt_code_id.product_id != line.product_id:
                line.product_id = line.alt_code_id.product_id

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._alt_code_fill_product(vals)
        return super().create(vals_list)

    def write(self, vals):
        self._alt_code_fill_product(vals)
        return super().write(vals)

    @api.model
    def _alt_code_fill_product(self, vals):
        """API path: a part number given without a product brings its product."""
        if vals.get("alt_code_id") and "product_id" not in vals:
            code = self.env["product.alt.code"].browse(vals["alt_code_id"])
            vals["product_id"] = code.product_id.id

    @api.depends("alt_code_id")
    def _compute_name(self):
        return super()._compute_name()

    def _get_sale_order_line_multiline_description_sale(self):
        description = super()._get_sale_order_line_multiline_description_sale()
        alt_code = self.alt_code_id
        if not alt_code or alt_code.product_id != self.product_id:
            return description
        product_part = self.product_id.get_product_multiline_description_sale()
        body = alt_code.description or self.product_id.with_context(
            display_default_code=False
        ).get_product_multiline_description_sale()
        head = f"[{alt_code.code}] {body}"
        if description.startswith(product_part):
            return head + description[len(product_part):]
        return head
