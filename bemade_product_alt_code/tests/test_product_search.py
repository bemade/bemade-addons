"""Use case: find a product by one of its alternate part numbers.

Acceptance criteria
-------------------
- ``name_search`` on product.product finds the product from any of its
  active alternate part numbers, exact or partial (ilike).
- ``name_search`` on product.template (the quote line Product column) finds
  the template the same way.
- Alternate part number matches come first, so a large catalogue whose
  names or internal references also match does not crowd them out.
- An archived alternate part number no longer finds the product.
- The standard searches (name, internal reference) keep working.
- Negative operators are not widened by alternate codes.
- The Products search views can filter on the alternate part number.
"""
from odoo.tests import tagged

from .common import AltCodeCommon


@tagged("post_install", "-at_install")
class TestProductSearch(AltCodeCommon):

    def _variant_ids(self, term):
        return [r[0] for r in self.env["product.product"].name_search(term, limit=50)]

    def _template_ids(self, term):
        return [r[0] for r in self.env["product.template"].name_search(term, limit=50)]

    def test_variant_exact_and_partial(self):
        self.assertIn(self.product.id, self._variant_ids("ALT-1001"))
        self.assertIn(self.product.id, self._variant_ids("2002"))
        self.assertIn(self.product.id, self._variant_ids("alt-20"))
        self.assertNotIn(self.other_product.id, self._variant_ids("ALT-1001"))

    def test_alt_matches_first(self):
        # Many products whose name contains the searched text.
        self.env["product.product"].create([
            {"name": f"Filler 2002 item {i}", "sale_ok": True} for i in range(8)
        ])
        self.assertEqual(self.env["product.product"].name_search("2002", limit=5)[0][0], self.product.id)
        self.assertEqual(
            self.env["product.template"].name_search("2002", limit=5)[0][0], self.product.product_tmpl_id.id
        )

    def test_template_search(self):
        tmpl = self.product.product_tmpl_id
        self.assertIn(tmpl.id, self._template_ids("ALT-1001"))
        self.assertIn(tmpl.id, self._template_ids("1001"))

    def test_archived_code_not_found(self):
        self.code_a.active = False
        self.code_b.active = False
        self.assertNotIn(self.product.id, self._variant_ids("ALT-"))

    def test_standard_search_still_works(self):
        self.assertIn(self.product.id, self._variant_ids("Test Gasket"))
        self.assertIn(self.product.id, self._variant_ids("INT-001"))

    def test_negative_operator(self):
        found = self.env["product.product"].search([("display_name", "not ilike", "ALT-1001")])
        self.assertIn(self.product, found)

    def test_search_view_field(self):
        found = self.env["product.product"].search([("alt_code_ids.code", "ilike", "1001")])
        self.assertEqual(found, self.product)
        found_tmpl = self.env["product.template"].search([("alt_code_ids.code", "ilike", "1001")])
        self.assertEqual(found_tmpl, self.product.product_tmpl_id)
