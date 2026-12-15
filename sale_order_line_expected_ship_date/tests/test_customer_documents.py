# Copyright 2026 Bemade Inc. (Marc Durepos <marc@bemade.org>, https://www.bemade.org)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""
Tests for the date shown to the customer on order lines with no promised date.

Acceptance criteria:
1. On the PDF of a quotation, a ticked line shows "To be confirmed" and the others
   their lead time. On a confirmed order, the others show their expected ship date.
2. On the portal page of a confirmed order, likewise with the expected ship date.
3. With nothing ticked, "To be confirmed" appears nowhere. Sections have no date cell.
"""

from datetime import timedelta

from lxml import html

from odoo import fields
from odoo.tests import HttpCase, tagged

TO_CONFIRM = "To be confirmed"
# The portal page follows the visitor's language, which depends on the installed modules.
TO_CONFIRM_PORTAL = (TO_CONFIRM, "À confirmer")


@tagged("post_install", "-at_install")
class TestCustomerDocuments(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, lang="en_US"))
        partner = cls.env["res.partner"].create(
            {"name": "Documents Customer", "lang": "en_US"}
        )
        products = cls.env["product.product"].create(
            [
                {"name": "Estimated Widget", "type": "consu", "list_price": 10},
                {"name": "Promised Widget", "type": "consu", "list_price": 10},
            ]
        )
        cls.order = cls.env["sale.order"].create(
            {
                "partner_id": partner.id,
                "client_order_ref": "documents",
                "order_line": [
                    fields.Command.create(
                        {"display_type": "line_section", "name": "Some Section"}
                    ),
                    *(
                        fields.Command.create({"product_id": product.id})
                        for product in products
                    ),
                ],
            }
        )
        cls.estimated, cls.promised = cls.order.order_line.filtered("product_id")
        (cls.estimated | cls.promised).customer_lead = 37

    def _confirm(self):
        self.order.with_context(skip_tax_warning=True).action_confirm()
        (self.estimated | self.promised).expected_ship_date = self.ship_date = (
            fields.Date.today() + timedelta(days=41)
        )

    def _format_date(self, value):
        return self.env["ir.qweb.field.date"].value_to_html(value, {})

    def _rows(self, document):
        """Map each product or section name to the text of its row's last cell."""
        rows = {}
        for row in html.fromstring(document).xpath("//tbody//tr"):
            text = " ".join(row.text_content().split())
            for name in ("Estimated Widget", "Promised Widget", "Some Section"):
                if name in text:
                    rows[name] = " ".join(row.xpath("./td")[-1].text_content().split())
        return rows

    def _pdf_rows(self):
        content, _type = self.env["ir.actions.report"]._render_qweb_html(
            "sale.report_saleorder", self.order.ids
        )
        return self._rows(content)

    def _portal_rows(self):
        response = self.url_open(self.order.get_portal_url())
        self.assertEqual(response.status_code, 200)
        return self._rows(response.content)

    def test_pdf_of_a_quotation(self):
        before = self._pdf_rows()
        self.assertIn("37", before["Estimated Widget"])
        self.assertIn("37", before["Promised Widget"])
        self.estimated.no_date_promised = True
        self.assertEqual(
            self._pdf_rows(), {**before, "Estimated Widget": TO_CONFIRM}
        )

    def test_pdf_of_a_confirmed_order(self):
        self._confirm()
        before = self._pdf_rows()
        date = self._format_date(self.ship_date)
        self.assertEqual(before["Estimated Widget"], date)
        self.assertEqual(before["Promised Widget"], date)
        self.estimated.no_date_promised = True
        self.assertEqual(
            self._pdf_rows(), {**before, "Estimated Widget": TO_CONFIRM}
        )

    def test_portal_of_a_confirmed_order(self):
        self._confirm()
        before = self._portal_rows()
        self.assertIn(str(self.ship_date.year), before["Estimated Widget"])
        self.assertEqual(before["Promised Widget"], before["Estimated Widget"])
        self.estimated.no_date_promised = True
        after = self._portal_rows()
        self.assertIn(after.pop("Estimated Widget"), TO_CONFIRM_PORTAL)
        before.pop("Estimated Widget")
        self.assertEqual(after, before)
