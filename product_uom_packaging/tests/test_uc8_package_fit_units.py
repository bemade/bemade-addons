"""
Test UC8: Package fit check uses the database's units

As a warehouse manager, I want the package fit warning to compare the package
and the product in the same unit, whatever units the database is set to, so
that it warns when, and only when, the goods do not fit.

Acceptance Criteria:
- Package dimensions are read in the system length unit and the product volume
  in the system volume unit, both through product.template's
  ``_get_*_uom_id_from_ir_config_parameter`` getters, and converted before the
  comparison: on a metric database (mm and m³) a product bigger than the
  package warns, and one that fits does not.
- On an imperial database (ft and ft³) the check still works.
- Any pair of system units works, e.g. length in inches with volume in ft³.
- The volume, like the weight, is multiplied by the line quantity.
- The line quantity is converted to the product's unit of measure before it
  multiplies the weight or the volume.
- The warnings name the real units (weight and volume), never a fixed "kg".
"""

from odoo.tests.common import TransactionCase

from .common import set_units


class TestUC8PackageFitUnits(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.uom_unit = cls.env.ref("uom.product_uom_unit")
        cls.uom_dozen = cls.env.ref("uom.product_uom_dozen")
        cls.uom_inch = cls.env.ref("uom.product_uom_inch")
        cls.uom_kg = cls.env.ref("uom.product_uom_kgm")
        cls.uom_lb = cls.env.ref("uom.product_uom_lb")
        cls.stock_location = cls.env.ref("stock.stock_location_stock")
        cls.customer_location = cls.env.ref("stock.stock_location_customers")

    def _set_units(self, length="mm", volume="m3", weight="kg"):
        """Patch the system unit getters, so no installed override interferes."""
        set_units(self, length=length, volume=volume, weight=weight)

    def _package(self, length=0, width=0, height=0, max_weight=0):
        return self.env["stock.package.type"].create(
            {
                "name": "Box",
                "packaging_length": length,
                "width": width,
                "height": height,
                "max_weight": max_weight,
            }
        )

    def _line(self, product, package, quantity=1.0, uom=None):
        return self.env["stock.move.line"].create(
            {
                "product_id": product.id,
                "product_uom_id": (uom or product.uom_id).id,
                "quantity": quantity,
                "package_type_id": package.id,
                "company_id": self.env.company.id,
                "location_id": self.stock_location.id,
                "location_dest_id": self.customer_location.id,
            }
        )

    def test_metric_product_bigger_than_package_warns(self):
        """mm and m³: a 0.5 m³ product does not fit a 300 mm cube (0.027 m³)."""
        self._set_units()
        package = self._package(300, 300, 300)
        product = self.env["product.product"].create({"name": "Crate", "volume": 0.5})

        line = self._line(product, package)

        self.assertTrue(line.is_package_incompatible)
        self.assertIn("Volume incompatibility", line.package_compatibility_warning)
        self.assertIn("m³", line.package_compatibility_warning)

    def test_metric_product_that_fits_does_not_warn(self):
        """mm and m³: a 0.01 m³ product fits a 300 mm cube (0.027 m³)."""
        self._set_units()
        package = self._package(300, 300, 300)
        product = self.env["product.product"].create({"name": "Brick", "volume": 0.01})

        line = self._line(product, package)

        self.assertFalse(line.is_package_incompatible)
        self.assertFalse(line.package_compatibility_warning)

    def test_imperial_volume_times_quantity(self):
        """ft and ft³: three 0.5 ft³ products do not fit a 1 ft cube; one does."""
        self._set_units(length="ft", volume="ft3")
        package = self._package(1, 1, 1)
        product = self.env["product.product"].create({"name": "Pail", "volume": 0.5})

        self.assertFalse(self._line(product, package, quantity=1).is_package_incompatible)
        line = self._line(product, package, quantity=3)
        self.assertTrue(line.is_package_incompatible)
        self.assertIn("ft³", line.package_compatibility_warning)

    def test_inch_length_with_cubic_feet_volume(self):
        """Length in inches, volume in ft³: a 12 in cube holds 1 ft³."""
        self._set_units(length="in", volume="ft3")
        package = self._package(12, 12, 12)
        too_big = self.env["product.product"].create({"name": "Drum", "volume": 1.5})
        fits = self.env["product.product"].create({"name": "Bag", "volume": 0.5})
        exact = self.env["product.product"].create({"name": "Cube", "volume": 1.0})

        self.assertTrue(self._line(too_big, package).is_package_incompatible)
        self.assertFalse(self._line(fits, package).is_package_incompatible)
        self.assertFalse(
            self._line(exact, package).is_package_incompatible,
            "A product exactly the package's size fits",
        )

    def test_line_quantity_converted_to_product_uom(self):
        """A dozen 1 kg units weigh 12 kg, over a 10 kg limit."""
        self._set_units()
        package = self._package(max_weight=10)
        product = self.env["product.product"].create({"name": "Mortar", "weight": 1.0})

        line = self._line(product, package, quantity=1, uom=self.uom_dozen)

        self.assertTrue(line.is_package_incompatible)
        self.assertIn("12.0", line.package_compatibility_warning)

    def test_weight_message_names_the_weight_unit(self):
        """With weights in pounds, the message says lb, not kg."""
        self._set_units(weight="lb")
        package = self._package(max_weight=5)
        product = self.env["product.product"].create({"name": "Sack", "weight": 10.0})

        warning = self._line(product, package).package_compatibility_warning

        self.assertIn("lb", warning)
        self.assertNotIn("kg", warning)
