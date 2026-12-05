from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ProductPricelistItem(models.Model):
    _inherit = "product.pricelist.item"

    price_target_margin = fields.Float(
        string="Target Margin",
        digits=(16, 2),
        compute="_compute_price_target_margin",
        inverse="_inverse_price_target_margin",
        store=True,
        help="Margin on the sale price. A target margin of 38 % sells at the "
        "vendor price × 1.6129. Saved as the equivalent negative discount.",
    )

    @api.depends("price_discount")
    def _compute_price_target_margin(self):
        for item in self:
            # price = base * (1 - d/100); margin = (price - base) / price
            if item.price_discount < 100:
                item.price_target_margin = (
                    -item.price_discount / (100 - item.price_discount) * 100
                )
            else:
                # The rule prices at zero or below: no margin to show.
                item.price_target_margin = 0.0

    def _inverse_price_target_margin(self):
        for item in self:
            margin = item.price_target_margin
            if margin < 100:
                item.price_discount = -margin / (100 - margin) * 100

    @api.onchange("price_target_margin")
    def _onchange_price_target_margin(self):
        # An inverse only runs on save; show the discount as the margin is typed.
        self._inverse_price_target_margin()
        if any(item.price_target_margin >= 100 for item in self):
            # A rule edited from its pricelist is only saved with the
            # pricelist: warn now rather than at that save.
            return {
                "warning": {
                    "title": self.env._("Target margin too high"),
                    "message": self._target_margin_error(),
                }
            }

    def _target_margin_error(self):
        return self.env._("A target margin must be under 100 %.")

    @api.constrains("price_target_margin")
    def _check_price_target_margin(self):
        if any(item.price_target_margin >= 100 for item in self):
            raise ValidationError(self._target_margin_error())
