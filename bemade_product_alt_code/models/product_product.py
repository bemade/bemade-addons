from odoo import api, fields, models
from odoo.fields import Domain


class ProductProduct(models.Model):
    _inherit = "product.product"

    alt_code_ids = fields.One2many(
        "product.alt.code",
        "product_id",
        string="Alternate Part Numbers",
    )

    @api.model
    def _search_display_name(self, operator, value):
        domain = super()._search_display_name(operator, value)
        if operator in Domain.NEGATIVE_OPERATORS or not value:
            return domain
        if operator == "in":
            codes = [v for v in value if isinstance(v, str)]
            if not codes:
                return domain
            alt_domain = [("alt_code_ids", "any", [("code", "in", codes)])]
        else:
            alt_domain = [("alt_code_ids", "any", [("code", operator, value)])]
        return Domain.OR([domain, alt_domain])

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        """Products whose alternate part number matches come first.

        The standard lookup fills ``limit`` with name / internal reference
        matches on a large catalogue, so matches on an alternate part number are
        looked up first and the standard results complete the list.
        """
        alt_products = self._alt_code_name_search(name, domain, operator, limit)
        if not alt_products:
            return super().name_search(name, domain, operator, limit)
        res = [(p.id, p.display_name) for p in alt_products.sudo()]
        if limit and len(res) >= limit:
            return res
        rest = super().name_search(name, domain, operator, limit)
        found = set(alt_products.ids)
        res += [r for r in rest if r[0] not in found]
        return res[:limit] if limit else res

    @api.model
    def _alt_code_name_search(self, name, domain, operator, limit):
        if not name or operator in Domain.NEGATIVE_OPERATORS:
            return self.browse()
        alt_domain = Domain(domain or Domain.TRUE) & Domain(
            "alt_code_ids", "any", [("code", operator, name)]
        )
        return self.search_fetch(alt_domain, ["display_name"], limit=limit)
