from odoo import api, fields, models
from odoo.fields import Domain


def _supplierinfo_code_domain(operator, value):
    """Domain on product.supplierinfo for a POSITIVE search on supplier codes.

    ``False`` in the value means "no code": it is handled by the callers.
    """
    if operator == "in":
        return Domain("product_code", "in", [v for v in value if v])
    return Domain("product_code", operator, value)


class ProductProduct(models.Model):
    _inherit = "product.product"

    supplier_codes = fields.Char(
        compute="_compute_supplier_codes",
        string="Supplier Codes",
        store=True,
        search="_search_supplier_codes",
    )

    @api.depends(
        "product_tmpl_id.variant_seller_ids.product_code",
        "product_tmpl_id.variant_seller_ids.product_id",
    )
    def _compute_supplier_codes(self):
        for product in self:
            lines = product.product_tmpl_id.variant_seller_ids.filtered(
                lambda line, p=product: not line.product_id or line.product_id == p
            )
            codes = [code for code in lines.mapped("product_code") if isinstance(code, str)]
            product.supplier_codes = ", ".join(codes)

    @api.model
    def _supplier_lines_domain(self, supplierinfo_domain):
        """Variants to which a vendor line matching ``supplierinfo_domain`` applies.

        A line set on a variant applies to that variant; a line with no variant
        (the usual case) applies to every variant of its template.
        """
        SupplierInfo = self.env["product.supplierinfo"]
        variant_lines = SupplierInfo._search(supplierinfo_domain & Domain("product_id", "!=", False))
        template_lines = SupplierInfo._search(supplierinfo_domain & Domain("product_id", "=", False))
        return Domain("id", "in", variant_lines.subselect("product_id")) | Domain(
            "product_tmpl_id", "in", template_lines.subselect("product_tmpl_id")
        )

    def _search_supplier_codes(self, operator, value):
        if operator in Domain.NEGATIVE_OPERATORS:
            # the ORM negates the positive search
            return NotImplemented
        if operator == "=":
            operator, value = "in", [value]
        if operator == "in":
            domain = Domain.FALSE
            if any(value):
                domain = self._supplier_lines_domain(_supplierinfo_code_domain(operator, value))
            if not all(value):
                # "no code": no applicable vendor line carries a code
                domain |= ~self._supplier_lines_domain(Domain("product_code", "!=", False))
            return domain
        if not value:
            return Domain.TRUE if operator in ("ilike", "like") else NotImplemented
        return self._supplier_lines_domain(_supplierinfo_code_domain(operator, value))

    @api.model
    def _supplier_code_vendor_context(self):
        """True when the ``partner_id`` in context is a vendor (purchase lines).

        Quote lines pass the customer as ``partner_id`` too, so the key alone does
        not tell a purchase line from a sales line: a partner with vendor price
        lines is treated as a vendor, and core's vendor-specific matching applies.
        """
        partner_id = self.env.context.get("partner_id")
        if not partner_id:
            return False
        partner = self.env["res.partner"].browse(partner_id).commercial_partner_id
        return bool(
            self.env["product.supplierinfo"].sudo().search_count(
                [("partner_id", "child_of", partner.id)], limit=1
            )
        )

    @api.model
    def _search_display_name(self, operator, value):
        domain = super()._search_display_name(operator, value)
        if (
            operator in Domain.NEGATIVE_OPERATORS
            or not value
            # core matches the codes of the vendor in context (purchase lines)
            or self._supplier_code_vendor_context()
        ):
            return domain
        return Domain.OR([domain, [("supplier_codes", operator, value)]])

    @api.model
    def name_search(self, name="", domain=None, operator="ilike", limit=100):
        result = super().name_search(name, domain, operator, limit)
        if (
            not name
            or operator in Domain.NEGATIVE_OPERATORS
            or self._supplier_code_vendor_context()
            or (limit and len(result) >= limit)
        ):
            return result
        found_ids = [pid for pid, _name in result]
        search_domain = (
            Domain(domain or Domain.TRUE)
            & Domain("supplier_codes", operator, name)
            & Domain("id", "not in", found_ids)
        )
        products = self.search_fetch(
            search_domain, ["display_name"], limit=limit and limit - len(result)
        )
        return result + [(product.id, product.display_name) for product in products.sudo()]


class ProductTemplate(models.Model):
    _inherit = "product.template"

    supplier_codes = fields.Char(
        compute="_compute_supplier_codes",
        string="Supplier Codes",
        search="_search_supplier_codes",
    )

    @api.depends("variant_seller_ids.product_code")
    def _compute_supplier_codes(self):
        for template in self:
            codes = template.variant_seller_ids.mapped("product_code")
            template.supplier_codes = ", ".join(code for code in codes if isinstance(code, str))

    def _search_supplier_codes(self, operator, value):
        if operator in Domain.NEGATIVE_OPERATORS:
            return NotImplemented
        if operator == "=":
            operator, value = "in", [value]
        if operator == "in":
            domain = Domain.FALSE
            if any(value):
                domain = Domain("variant_seller_ids", "any", _supplierinfo_code_domain(operator, value))
            if not all(value):
                domain |= ~Domain("variant_seller_ids", "any", [("product_code", "!=", False)])
            return domain
        if not value:
            return Domain.TRUE if operator in ("ilike", "like") else NotImplemented
        return Domain("variant_seller_ids", "any", _supplierinfo_code_domain(operator, value))
