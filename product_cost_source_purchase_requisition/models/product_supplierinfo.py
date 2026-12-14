# Copyright 2026 Bemade Inc.
# License LGPL-3 - See https://www.gnu.org/licenses/lgpl-3.0.html
from odoo import models

#: Context key: leave out the vendor prices a confirmed blanket order copied.
SKIP_AGREEMENT_PRICES = "skip_purchase_agreement_prices"


class ProductSupplierinfo(models.Model):
    _inherit = "product.supplierinfo"

    def _get_filtered_supplier(self, company_id, product_id, params=False):
        """Drop agreement copies when the context asks for it.

        Every seller lookup goes through here (``_prepare_sellers``, hence
        ``_select_seller``, and the cost engine's last-known-price fallback), so
        one filter keeps the copies out of all of them.
        """
        sellers = super()._get_filtered_supplier(company_id, product_id, params)
        if self.env.context.get(SKIP_AGREEMENT_PRICES):
            sellers = sellers.filtered(lambda s: not s.purchase_requisition_line_id)
        return sellers

    def _cost_source_agreement_in_force(self, date):
        """Whether the blanket order behind this copy binds on ``date``."""
        self.ensure_one()
        agreement = self.purchase_requisition_id
        return bool(
            agreement
            and agreement.state == "confirmed"
            and (not agreement.date_start or agreement.date_start <= date)
            and (not agreement.date_end or agreement.date_end >= date)
        )
