from odoo import api, fields, models
from odoo.fields import Domain


class ProductTemplate(models.Model):
    _inherit = "product.template"

    alt_code_ids = fields.One2many(
        "product.alt.code",
        "product_tmpl_id",
        string="Alternate Part Numbers",
    )

    @api.model_create_multi
    def create(self, vals_list):
        # Variants are created after the template's own fields are written, so
        # alternate numbers given at creation are written once the variant exists.
        pending = [vals.pop("alt_code_ids", None) for vals in vals_list]
        templates = super().create(vals_list)
        for template, commands in zip(templates, pending):
            if commands:
                template.write({"alt_code_ids": commands})
        return templates

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        """Templates whose variants carry a matching alternate part number come first."""
        if not name or operator in Domain.NEGATIVE_OPERATORS:
            return super().name_search(name, domain, operator, limit)
        alt_templates = self.search_fetch(
            Domain(domain or Domain.TRUE)
            & Domain("product_variant_ids.alt_code_ids", "any", [("code", operator, name)]),
            ["display_name"],
            limit=limit,
        )
        if not alt_templates:
            return super().name_search(name, domain, operator, limit)
        res = [(t.id, t.display_name) for t in alt_templates.sudo()]
        if limit and len(res) >= limit:
            return res
        rest = super().name_search(name, domain, operator, limit)
        found = set(alt_templates.ids)
        res += [r for r in rest if r[0] not in found]
        return res[:limit] if limit else res
