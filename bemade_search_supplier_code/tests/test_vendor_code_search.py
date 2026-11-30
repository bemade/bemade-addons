"""Product search finds any vendor product code.

Acceptance criteria
-------------------
1. A vendor line set on the product TEMPLATE (no variant) contributes its code to
   ``product.product.supplier_codes`` of every variant of that template.
2. A vendor line set on one VARIANT contributes its code to that variant only.
3. Searching the ``supplier_codes`` field (variant and template) finds products
   through template-level and variant-level vendor lines, with ``ilike`` partial
   matches; negative operators return the complement.
4. The generic product name search (``display_name`` / ``name_search``, i.e. the
   Products search box and every product many2one dropdown, quote lines included)
   finds a product by any vendor's product code, on variants and templates, when
   even with a ``partner_id`` in the context (a quotation line passes its customer,
   who may also be one of our vendors).
5. On purchase order lines (the view adds ``supplier_code_vendor_only``), core's
   vendor-specific behaviour is unchanged: the code of that vendor matches, the
   code of another vendor does not.
6. Changing or removing a vendor line's code updates ``supplier_codes``.
7. The « Product » search field of the variant and template search views also
   matches supplier codes.

Fixtures are synthetic (bemade-addons is a public repository) and use codes and
names unlikely to exist in a real database, so the tests also pass on a copy of
production data.
"""

from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestVendorCodeSearch(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Product = cls.env["product.product"]
        cls.Template = cls.env["product.template"]
        cls.SupplierInfo = cls.env["product.supplierinfo"]
        cls.vendor_a = cls.env["res.partner"].create({"name": "Vendor Alpha"})
        cls.vendor_b = cls.env["res.partner"].create({"name": "Vendor Beta"})

        # Single-variant template with a template-level vendor line.
        cls.fitting_tmpl = cls.Template.create({"name": "Qxzy straight fitting", "type": "consu"})
        cls.fitting = cls.fitting_tmpl.product_variant_id
        cls.tmpl_line = cls.SupplierInfo.create({
            "partner_id": cls.vendor_a.id,
            "product_tmpl_id": cls.fitting_tmpl.id,
            "product_code": "TT-4-QXZM-4",
        })

        # Multi-variant template.
        attribute = cls.env["product.attribute"].create({
            "name": "Test size",
            "create_variant": "always",
            "value_ids": [(0, 0, {"name": "Small"}), (0, 0, {"name": "Large"})],
        })
        cls.valve_tmpl = cls.Template.create({
            "name": "Ball valve",
            "type": "consu",
            "attribute_line_ids": [(0, 0, {
                "attribute_id": attribute.id,
                "value_ids": [(6, 0, attribute.value_ids.ids)],
            })],
        })
        cls.valve_small, cls.valve_large = cls.valve_tmpl.product_variant_ids
        cls.unrelated = cls.Product.create({"name": "Unrelated widget", "type": "consu"})
        # Vendor Beta sells something else: it is a vendor, not a customer
        cls.SupplierInfo.create({
            "partner_id": cls.vendor_b.id,
            "product_tmpl_id": cls.Template.create({"name": "Qxzy beta gasket", "type": "consu"}).id,
            "product_code": "QXBV-OTHER-1",
        })

    def _codes(self, product):
        return sorted(c.strip() for c in (product.supplier_codes or "").split(",") if c.strip())

    # --- 1, 2: stored supplier_codes -------------------------------------
    def test_template_level_line_in_supplier_codes(self):
        self.assertEqual(self._codes(self.fitting), ["TT-4-QXZM-4"])

    def test_template_level_line_applies_to_all_variants(self):
        self.SupplierInfo.create({
            "partner_id": self.vendor_a.id,
            "product_tmpl_id": self.valve_tmpl.id,
            "product_code": "QXBV-ALL-100",
        })
        self.assertEqual(self._codes(self.valve_small), ["QXBV-ALL-100"])
        self.assertEqual(self._codes(self.valve_large), ["QXBV-ALL-100"])

    def test_variant_level_line_applies_to_that_variant_only(self):
        self.SupplierInfo.create({
            "partner_id": self.vendor_b.id,
            "product_tmpl_id": self.valve_tmpl.id,
            "product_id": self.valve_small.id,
            "product_code": "QXBV-SMALL-7",
        })
        self.assertEqual(self._codes(self.valve_small), ["QXBV-SMALL-7"])
        self.assertEqual(self._codes(self.valve_large), [])

    # --- 3: supplier_codes search ---------------------------------------
    def test_search_supplier_codes_template_level(self):
        found = self.Product.search([("supplier_codes", "=", "TT-4-QXZM-4")])
        self.assertEqual(found, self.fitting)

    def test_search_supplier_codes_ilike_partial(self):
        found = self.Product.search([("supplier_codes", "ilike", "qxzm")])
        self.assertIn(self.fitting, found)
        self.assertNotIn(self.unrelated, found)

    def test_search_supplier_codes_variant_level_only_that_variant(self):
        self.SupplierInfo.create({
            "partner_id": self.vendor_b.id,
            "product_tmpl_id": self.valve_tmpl.id,
            "product_id": self.valve_large.id,
            "product_code": "QXBV-LARGE-9",
        })
        found = self.Product.search([("supplier_codes", "ilike", "QXBV-LARGE-9")])
        self.assertEqual(found, self.valve_large)

    def test_search_supplier_codes_template_level_all_variants(self):
        self.SupplierInfo.create({
            "partner_id": self.vendor_a.id,
            "product_tmpl_id": self.valve_tmpl.id,
            "product_code": "QXBV-ALL-100",
        })
        found = self.Product.search([("supplier_codes", "ilike", "QXBV-ALL")])
        self.assertEqual(found, self.valve_small | self.valve_large)

    def test_search_supplier_codes_negative(self):
        found = self.Product.search([
            ("supplier_codes", "not ilike", "QXZM"),
            ("id", "in", (self.fitting | self.unrelated).ids),
        ])
        self.assertEqual(found, self.unrelated)

    def test_search_supplier_codes_false(self):
        """``= False`` finds products without any applicable vendor code."""
        scope = ("id", "in", (self.fitting | self.unrelated).ids)
        self.assertEqual(self.Product.search([("supplier_codes", "=", False), scope]), self.unrelated)
        self.assertEqual(self.Product.search([("supplier_codes", "!=", False), scope]), self.fitting)

    def test_search_template_supplier_codes(self):
        self.SupplierInfo.create({
            "partner_id": self.vendor_b.id,
            "product_tmpl_id": self.valve_tmpl.id,
            "product_id": self.valve_small.id,
            "product_code": "QXBV-SMALL-7",
        })
        self.assertEqual(self.Template.search([("supplier_codes", "ilike", "QXZM")]), self.fitting_tmpl)
        self.assertEqual(self.Template.search([("supplier_codes", "ilike", "QXBV-SMALL")]), self.valve_tmpl)

    # --- 4: name search everywhere --------------------------------------
    def test_variant_display_name_search_finds_vendor_code(self):
        found = self.Product.search([("display_name", "ilike", "TT-4-QXZM-4")])
        self.assertIn(self.fitting, found)
        self.assertNotIn(self.unrelated, found)

    def test_variant_name_search_finds_vendor_code(self):
        ids = [pid for pid, _name in self.Product.name_search("TT-4-QXZM-4")]
        self.assertIn(self.fitting.id, ids)
        ids = [pid for pid, _name in self.Product.name_search("qxzm")]
        self.assertIn(self.fitting.id, ids)

    def test_variant_name_search_keeps_name_matches(self):
        """Supplier-code hits come in addition to the core name matches."""
        self.SupplierInfo.create({
            "partner_id": self.vendor_b.id,
            "product_tmpl_id": self.unrelated.product_tmpl_id.id,
            "product_code": "QXZY-X",
        })
        ids = [pid for pid, _name in self.Product.name_search("qxzy")]
        self.assertIn(self.fitting.id, ids)
        self.assertIn(self.unrelated.id, ids)

    def test_template_display_name_search_finds_vendor_code(self):
        found = self.Template.search([("display_name", "ilike", "TT-4-QXZM-4")])
        self.assertIn(self.fitting_tmpl, found)

    def test_template_name_search_finds_vendor_code(self):
        """The quote line product field searches product.template."""
        ids = [tid for tid, _name in self.Template.name_search("TT-4-QXZM-4")]
        self.assertIn(self.fitting_tmpl.id, ids)

    def test_template_name_search_variant_level_code(self):
        self.SupplierInfo.create({
            "partner_id": self.vendor_b.id,
            "product_tmpl_id": self.valve_tmpl.id,
            "product_id": self.valve_small.id,
            "product_code": "QXBV-SMALL-7",
        })
        ids = [tid for tid, _name in self.Template.name_search("QXBV-SMALL-7")]
        self.assertIn(self.valve_tmpl.id, ids)

    def test_negative_name_search_unchanged(self):
        """A negative operator does not get the supplier-code OR."""
        found = self.Product.search([
            ("display_name", "not ilike", "TT-4-QXZM-4"),
            ("id", "in", (self.fitting | self.unrelated).ids),
        ])
        self.assertEqual(found, self.fitting | self.unrelated)

    # --- 5: purchase context keeps core behaviour -----------------------
    def test_partner_context_same_vendor_matches(self):
        Product = self.Product.with_context(partner_id=self.vendor_a.id, supplier_code_vendor_only=True)
        self.assertIn(self.fitting, Product.search([("display_name", "ilike", "TT-4-QXZM-4")]))
        self.assertIn(self.fitting.id, [pid for pid, _n in Product.name_search("TT-4-QXZM-4")])

    def test_partner_context_other_vendor_does_not_match(self):
        Product = self.Product.with_context(partner_id=self.vendor_b.id, supplier_code_vendor_only=True)
        self.assertNotIn(self.fitting, Product.search([("display_name", "ilike", "TT-4-QXZM-4")]))
        self.assertNotIn(self.fitting.id, [pid for pid, _n in Product.name_search("TT-4-QXZM-4")])

    def test_customer_context_matches_any_vendor_code(self):
        """A quote line passes the customer as partner_id: vendor codes still match,
        even when that customer is also a vendor (Vendor Beta here)."""
        customer = self.vendor_b
        Product = self.Product.with_context(partner_id=customer.id)
        self.assertIn(self.fitting, Product.search([("display_name", "ilike", "TT-4-QXZM-4")]))
        self.assertIn(self.fitting.id, [pid for pid, _n in Product.name_search("TT-4-QXZM-4")])
        Template = self.Template.with_context(partner_id=customer.id)
        self.assertIn(self.fitting_tmpl.id, [tid for tid, _n in Template.name_search("TT-4-QXZM-4")])

    def test_purchase_order_view_sets_the_flag(self):
        arch = self.env["purchase.order"].get_view(
            self.env.ref("purchase.purchase_order_form").id
        )["arch"]
        from lxml import etree

        fields = etree.fromstring(arch).xpath(
            "//field[@name='order_line']//field[@name='product_id'][@context]"
        )
        self.assertTrue(fields)
        for field in fields:
            self.assertIn("supplier_code_vendor_only", field.get("context"))

    # --- 6: recompute -----------------------------------------------------
    def test_changing_code_updates_supplier_codes(self):
        self.tmpl_line.product_code = "TT-6-QXZM-6"
        self.assertEqual(self._codes(self.fitting), ["TT-6-QXZM-6"])
        self.assertEqual(self.Product.search([("supplier_codes", "=", "TT-6-QXZM-6")]), self.fitting)
        self.assertFalse(self.Product.search([("supplier_codes", "=", "TT-4-QXZM-4")]))

    def test_moving_line_to_variant_updates_supplier_codes(self):
        line = self.SupplierInfo.create({
            "partner_id": self.vendor_a.id,
            "product_tmpl_id": self.valve_tmpl.id,
            "product_code": "QXBV-ALL-100",
        })
        line.product_id = self.valve_small
        self.assertEqual(self._codes(self.valve_small), ["QXBV-ALL-100"])
        self.assertEqual(self._codes(self.valve_large), [])

    def test_removing_line_updates_supplier_codes(self):
        self.tmpl_line.unlink()
        self.assertEqual(self._codes(self.fitting), [])

    # --- 7: search views ------------------------------------------------
    def test_product_search_field_matches_supplier_codes(self):
        for model in (self.Product, self.Template):
            arch = model.get_view(view_type="search")["arch"]
            self.assertIn("supplier_codes", arch, model._name)
