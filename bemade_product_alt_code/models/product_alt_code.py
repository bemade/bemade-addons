from odoo import api, fields, models


class ProductAltCode(models.Model):
    _name = "product.alt.code"
    _description = "Alternate Part Number"
    _order = "product_id, sequence, id"
    _rec_names_search = ["code", "label"]

    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    product_id = fields.Many2one(
        "product.product",
        required=True,
        ondelete="cascade",
        index=True,
    )
    product_tmpl_id = fields.Many2one(
        "product.template",
        string="Product Template",
        compute="_compute_product_tmpl_id",
        store=True,
        readonly=False,
        precompute=True,
        index=True,
        ondelete="cascade",
    )
    code = fields.Char(string="Part Number", required=True, index="trigram")
    label = fields.Char(
        help="Where this part number comes from (a drawing, another manufacturer...).",
    )
    description = fields.Text(
        translate=True,
        help="Description put on a sales order line when this part number is chosen. "
        "Leave empty to use the product's own description.",
    )
    company_id = fields.Many2one(related="product_id.company_id", store=True, index=True)

    _code_active_uniq = models.UniqueIndex(
        "(lower(code)) WHERE active",
        "This part number is already used by another active alternate part number.",
    )

    @api.depends("product_id")
    def _compute_product_tmpl_id(self):
        for rec in self:
            if rec.product_id:
                rec.product_tmpl_id = rec.product_id.product_tmpl_id

    def write(self, vals):
        if "code" in vals or vals.get("active"):
            self.flush_model(["active", "code"])
        return super().write(vals)

    @api.depends("code", "label", "product_id")
    def _compute_display_name(self):
        for rec in self:
            parts = [rec.code, rec.label, rec.product_id.display_name]
            rec.display_name = " — ".join(p for p in parts if p)

    @api.model_create_multi
    def create(self, vals_list):
        # A number added from a (single-variant) template form only carries the
        # template: attach it to the template's variant.
        for vals in vals_list:
            if not vals.get("product_id") and vals.get("product_tmpl_id"):
                template = self.env["product.template"].browse(vals["product_tmpl_id"])
                vals["product_id"] = template.product_variant_id.id
        # Archiving a number then reusing its code in the same transaction must
        # reach the database in that order for the partial unique index.
        self.flush_model(["active", "code"])
        return super().create(vals_list)
