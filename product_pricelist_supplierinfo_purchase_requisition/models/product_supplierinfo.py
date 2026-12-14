# Copyright 2026 Bemade Inc.
# License LGPL-3 - See https://www.gnu.org/licenses/lgpl-3.0.html
from odoo import models

#: Context key: leave out the vendor prices a confirmed blanket order copied.
#: Same key as product_cost_source_purchase_requisition's, so a caller sets one
#: flag whichever of the two is installed.
SKIP_AGREEMENT_PRICES = "skip_purchase_agreement_prices"


class ProductSupplierinfo(models.Model):
    _inherit = "product.supplierinfo"

    def _get_filtered_supplier(self, company_id, product_id, params=False):
        sellers = super()._get_filtered_supplier(company_id, product_id, params)
        if self.env.context.get(SKIP_AGREEMENT_PRICES):
            sellers = sellers.filtered(lambda s: not s.purchase_requisition_line_id)
        return sellers
