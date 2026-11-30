"""Use case: a product carries several alternate part numbers.

Acceptance criteria
-------------------
- A product variant can carry several alternate part numbers, each with an
  optional label and an optional description.
- The template exposes the alternate part numbers of its variants, and a
  number added from a single-variant template lands on that variant.
- An alternate part number is unique among ACTIVE numbers, case-insensitively.
- An archived number does not block re-using the same code.
- The display name of a number reads ``code — label — product``.
"""
from psycopg2 import IntegrityError

from odoo.fields import Command
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import AltCodeCommon


@tagged("post_install", "-at_install")
class TestAltCodeModel(AltCodeCommon):

    def test_product_has_several_codes(self):
        self.assertEqual(self.product.alt_code_ids, self.code_a | self.code_b)
        self.assertEqual(self.product.product_tmpl_id.alt_code_ids, self.code_a | self.code_b)
        self.assertEqual(self.code_a.product_tmpl_id, self.product.product_tmpl_id)
        self.assertFalse(self.code_b.description)

    def test_code_from_single_variant_template(self):
        template = self.env["product.template"].create({
            "name": "Test Template Single",
            "alt_code_ids": [Command.create({"code": "TPL-77", "description": "From template"})],
        })
        self.assertEqual(len(template.alt_code_ids), 1)
        self.assertEqual(template.alt_code_ids.product_id, template.product_variant_id)
        template.write({"alt_code_ids": [Command.create({"code": "TPL-78"})]})
        self.assertEqual(template.product_variant_id.alt_code_ids.mapped("code"), ["TPL-77", "TPL-78"])

    def test_code_unique_case_insensitive(self):
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError), self.cr.savepoint():
            self.AltCode.create({"product_id": self.other_product.id, "code": "alt-1001"})

    def test_archived_code_can_be_reused(self):
        self.code_a.active = False
        reused = self.AltCode.create({"product_id": self.other_product.id, "code": "ALT-1001"})
        self.assertTrue(reused.active)

    def test_display_name(self):
        self.assertEqual(self.code_a.display_name, "ALT-1001 — Origin A — [INT-001] Test Gasket")
        no_label = self.AltCode.create({"product_id": self.other_product.id, "code": "ALT-3003"})
        self.assertEqual(no_label.display_name, "ALT-3003 — [INT-002] Test Washer")
