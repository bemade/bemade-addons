# Copyright 2025 Bemade Inc.
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models
from odoo.tools import float_repr


class StockMoveLine(models.Model):
    _inherit = "stock.move.line"

    package_type_id = fields.Many2one(
        "stock.package.type",
        help="Package type for this stock move line.",
    )

    package_compatibility_warning = fields.Text(
        compute="_compute_package_compatibility",
        help="Warning message when product doesn't fit in package type.",
    )

    is_package_incompatible = fields.Boolean(
        string="Package Incompatible",
        compute="_compute_package_compatibility",
        help="True when package type is incompatible with product.",
    )

    @api.depends("package_type_id", "product_id", "quantity", "product_uom_id")
    def _compute_package_compatibility(self):
        """Warn when the line's goods exceed the package type's weight or volume.

        Units follow core: the product's weight and volume, and the package
        type's max weight, are in the system weight and volume units; package
        dimensions are in the system length unit. All three come from the
        product.template getters, which other modules may override, so no unit
        pair is assumed.
        """
        Template = self.env["product.template"]
        weight_uom = Template._get_weight_uom_id_from_ir_config_parameter()
        volume_uom = Template._get_volume_uom_id_from_ir_config_parameter()
        length_uom = Template._get_length_uom_id_from_ir_config_parameter()
        weight_digits = self.env["decimal.precision"].precision_get("Stock Weight")
        volume_digits = self.env["decimal.precision"].precision_get("Volume")
        for line in self:
            line.package_compatibility_warning = False
            line.is_package_incompatible = False

            package_type = line.package_type_id
            product = line.product_id
            if not package_type or not product:
                continue

            # Quantity in the product's own unit, as core does for weights
            # and volumes (e.g. stock.picking shipping_volume).
            qty = line.product_uom_id._compute_quantity(
                line.quantity, product.uom_id, round=False
            )

            if package_type.max_weight > 0:
                total_weight = product.weight * qty
                if self._exceeds(total_weight, package_type.max_weight):
                    line.package_compatibility_warning = self.env._(
                        "Weight incompatibility: Product weight"
                        " (%(weight)s %(unit)s) exceeds"
                        " package max weight (%(max)s %(unit)s)",
                        weight=float_repr(total_weight, weight_digits),
                        max=float_repr(package_type.max_weight, weight_digits),
                        unit=weight_uom.name,
                    )
                    line.is_package_incompatible = True
                    continue

            dimensions = (
                package_type.packaging_length,
                package_type.width,
                package_type.height,
            )
            if all(d > 0 for d in dimensions) and product.volume > 0:
                package_volume = self._package_volume(
                    dimensions, length_uom, volume_uom
                )
                total_volume = product.volume * qty
                if self._exceeds(total_volume, package_volume):
                    line.package_compatibility_warning = self.env._(
                        "Volume incompatibility: Product volume"
                        " (%(volume)s %(unit)s) exceeds"
                        " package volume (%(package)s %(unit)s)",
                        volume=float_repr(total_volume, volume_digits),
                        package=float_repr(package_volume, volume_digits),
                        unit=volume_uom.name,
                    )
                    line.is_package_incompatible = True

    @api.model
    def _package_volume(self, dimensions, length_uom, volume_uom):
        """Volume of a box of ``dimensions`` (in ``length_uom``), in ``volume_uom``.

        Each side goes to metres, the product to m³, then m³ to the target
        unit, so any length/volume pair works.
        """
        meter = self.env.ref("uom.product_uom_meter")
        cubic_meter = self.env.ref("uom.product_uom_cubic_meter")
        volume_m3 = 1.0
        for side in dimensions:
            volume_m3 *= length_uom._compute_quantity(side, meter, round=False)
        return cubic_meter._compute_quantity(volume_m3, volume_uom, round=False)

    @api.model
    def _exceeds(self, value, limit):
        """True if ``value`` is above ``limit`` by more than float noise.

        A relative tolerance, because unit factors are not exact (1728 in³
        comes out as 0.999998 ft³) and volumes range from mm³ to ft³.
        """
        return value > limit * (1 + 1e-5)
