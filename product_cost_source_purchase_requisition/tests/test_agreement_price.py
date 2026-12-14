# Copyright 2026 Bemade Inc.
# License LGPL-3 - See https://www.gnu.org/licenses/lgpl-3.0.html
"""Use case: a blanket order in force sets the vendor cost.

ACCEPTANCE CRITERIA
1. A confirmed blanket order whose dates cover the cost date makes its price the
   vendor cost: in force, priced on the agreement's start, valid until its end,
   with the agreement's reference on the source.
2. Before the agreement's start, or after its end, its price plays no part, not
   even as the last known price: the regular vendor price is the cost, and with
   none there is no vendor source.
3. An agreement set back to draft plays no part, though Odoo keeps its copies.
4. With several agreements in force, the lowest price in the requested currency
   wins.
5. Against a regular vendor price in force, the lower one wins; on a tie, the
   agreement.
6. A regular price not in force (undated) never beats an agreement in force,
   even when it is lower.
7. The evidence sentence names the agreement and its end date.
"""
from dateutil.relativedelta import relativedelta

from odoo import fields
from odoo.tests import tagged

from odoo.addons.product_cost_source.tests.common import ProductCostSourceCommon


@tagged("-at_install", "post_install")
class TestAgreementPrice(ProductCostSourceCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.today = fields.Date.today()

    def _agreement(self, price, start=None, end=None, product=None, currency=None,
                   confirm=True, vendor=None):
        """A blanket order for one product; confirmed unless told otherwise."""
        agreement = self.env["purchase.requisition"].create(
            {
                "requisition_type": "blanket_order",
                "vendor_id": (vendor or self.vendor).id,
                "date_start": start,
                "date_end": end,
                "currency_id": (currency or self.env.company.currency_id).id,
                "line_ids": [
                    fields.Command.create(
                        {
                            "product_id": (product or self.product).id,
                            "product_qty": 100.0,
                            "price_unit": price,
                        }
                    )
                ],
            }
        )
        if confirm:
            agreement.action_confirm()
        return agreement

    def _in_force(self, price, **kwargs):
        return self._agreement(
            price,
            start=self.today - relativedelta(months=1),
            end=self.today + relativedelta(months=1),
            **kwargs,
        )

    # 1
    def test_agreement_in_force_is_the_cost(self):
        agreement = self._in_force(60.0)
        resolution = self._resolve()
        self.assertAlmostEqual(resolution.unit_cost, 60.0)
        self.assertEqual(resolution.confidence, "firm")
        (source,) = resolution.sources
        self.assertTrue(source.in_force)
        self.assertEqual(source.priced_on, agreement.date_start)
        self.assertEqual(source.in_force_until, agreement.date_end)
        self.assertEqual(source.reference, agreement.name)

    # 2
    def test_lapsed_agreement_plays_no_part(self):
        self._agreement(
            40.0,
            start=self.today - relativedelta(months=3),
            end=self.today - relativedelta(days=1),
        )
        self._supplier_price(75.0, date_start=self.today - relativedelta(months=2))
        resolution = self._resolve()
        self.assertAlmostEqual(resolution.unit_cost, 75.0)
        self.assertFalse(resolution.sources[0].reference)

    def test_future_agreement_plays_no_part(self):
        self._agreement(
            40.0,
            start=self.today + relativedelta(days=1),
            end=self.today + relativedelta(months=3),
        )
        self._supplier_price(75.0, date_start=self.today - relativedelta(months=2))
        self.assertAlmostEqual(self._resolve().unit_cost, 75.0)

    def test_lapsed_agreement_alone_gives_no_vendor_source(self):
        self._agreement(
            40.0,
            start=self.today - relativedelta(months=3),
            end=self.today - relativedelta(days=1),
        )
        resolution = self._resolve()
        self.assertEqual(resolution.sources, [])
        self.assertEqual(resolution.confidence, "unknown")

    # 3
    def test_agreement_back_in_draft_plays_no_part(self):
        agreement = self._in_force(40.0)
        agreement.action_draft()
        self._supplier_price(75.0, date_start=self.today - relativedelta(months=2))
        self.assertAlmostEqual(self._resolve().unit_cost, 75.0)

    # 4
    def test_lowest_agreement_wins(self):
        self._in_force(60.0)
        best = self._in_force(55.0)
        self._in_force(70.0)
        resolution = self._resolve()
        self.assertAlmostEqual(resolution.unit_cost, 55.0)
        self.assertEqual(resolution.sources[0].reference, best.name)

    def test_lowest_agreement_compared_in_requested_currency(self):
        usd = self.env.ref("base.USD")
        company_currency = self.env.company.currency_id
        if usd == company_currency:
            self.skipTest("company currency is USD; conversion is a no-op")
        usd.active = True
        self.env["res.currency.rate"].create(
            {
                "name": self.today - relativedelta(months=1),
                "currency_id": usd.id,
                "company_id": self.env.company.id,
                "rate": 2.0,
            }
        )
        # 100 USD is 50 in company currency: cheaper than 60.
        usd_agreement = self._in_force(100.0, currency=usd)
        self._in_force(60.0)
        resolution = self._resolve()
        self.assertAlmostEqual(resolution.unit_cost, 50.0, places=2)
        self.assertEqual(resolution.sources[0].reference, usd_agreement.name)

    # 5
    def test_lower_regular_price_beats_agreement(self):
        self._in_force(60.0)
        self._supplier_price(55.0, date_start=self.today - relativedelta(months=2))
        resolution = self._resolve()
        self.assertAlmostEqual(resolution.unit_cost, 55.0)
        self.assertFalse(resolution.sources[0].reference)

    def test_lower_agreement_beats_regular_price(self):
        agreement = self._in_force(60.0)
        # A newer regular price, which the engine's recency ranking alone
        # would prefer.
        self._supplier_price(75.0, date_start=self.today - relativedelta(days=2))
        resolution = self._resolve()
        self.assertAlmostEqual(resolution.unit_cost, 60.0)
        self.assertEqual(resolution.sources[0].reference, agreement.name)

    def test_tie_goes_to_the_agreement(self):
        agreement = self._in_force(60.0)
        self._supplier_price(60.0, date_start=self.today - relativedelta(days=2))
        self.assertEqual(self._resolve().sources[0].reference, agreement.name)

    # 6
    def test_undated_regular_price_never_beats_agreement_in_force(self):
        agreement = self._in_force(60.0)
        self._supplier_price(30.0)
        resolution = self._resolve()
        self.assertAlmostEqual(resolution.unit_cost, 60.0)
        self.assertEqual(resolution.sources[0].reference, agreement.name)
        self.assertEqual(resolution.confidence, "firm")

    # 7
    def test_evidence_names_the_agreement(self):
        agreement = self._in_force(60.0)
        (evidence,) = self._resolve().evidence
        self.assertIn(agreement.name, evidence)
        self.assertIn(fields.Date.to_string(agreement.date_end), evidence)
