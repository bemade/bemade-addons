# Copyright 2026 Bemade Inc.
# License LGPL-3 - See https://www.gnu.org/licenses/lgpl-3.0.html
from odoo import models

from .product_supplierinfo import SKIP_AGREEMENT_PRICES


class ProductTemplate(models.Model):
    _inherit = "product.template"

    def _get_supplierinfo_pricelist_price(
        self, rule, date=None, quantity=None, product_id=None
    ):
        """A vendor-price rule reads regular vendor prices only.

        An agreement price was negotiated for what the company buys, often for
        one end customer's volume; it is not a base for anyone's sale price.
        """
        return super(
            ProductTemplate, self.with_context(**{SKIP_AGREEMENT_PRICES: True})
        )._get_supplierinfo_pricelist_price(
            rule, date=date, quantity=quantity, product_id=product_id
        )
