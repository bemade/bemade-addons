"""Use case: the quote's untaxed total is computed, not read (#1801).

Acceptance criteria
- The AI extracts the quote's printed grand total and each printed tax line;
  the wizard computes the quote's untaxed total as
  ``round(grand_total - sum(taxes), 2)`` and records the source « taxes ».
- On the synthetic Q-1657 shape (a fee inside the printed sub-total,
  transport outside it, TPS/TVQ printed), the quote total is 150.50 whatever
  the AI's own ``untaxed_total`` reading, and after « Apply » the chatter says
  the RFQ total matches, naming the method (« quote total minus taxes »).
- A quote that prints no taxes, or no grand total, falls back to the sum of
  every extracted quote line (matched or not) plus every fee, records the
  source « lines », and the chatter says so.
- An unmatched quote line counts in the fallback sum, so the RFQ that lacks
  it is flagged « differs ».
- Float noise in grand total minus taxes never makes a cent of difference.
- For a fr_CA user, the chatter lines are in French.

All fixtures are synthetic.
"""

from odoo import Command
from odoo.tests import tagged

from .common import QuoteLlmCase


@tagged('-at_install', 'post_install')
class TestQuoteTotal(QuoteLlmCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.vendor = env['res.partner'].create({'name': 'Synthetic Supply Co', 'is_company': True})
        cls.widget = env['product.product'].create({'name': 'SYN-40 widget', 'type': 'consu'})
        cls.band = env['product.product'].create({'name': 'SYN-12 band', 'type': 'consu'})
        cls.fee_surcharge = env['product.product'].create({
            'name': 'SYN Fuel surcharge', 'type': 'service',
        })
        cls.fee_transport = env['product.product'].create({
            'name': 'SYN Transport', 'type': 'service',
        })
        cls.po = env['purchase.order'].create({
            'partner_id': cls.vendor.id,
            'order_line': [
                Command.create({'product_id': cls.widget.id, 'product_qty': 2, 'price_unit': 0.0}),
                Command.create({'product_id': cls.band.id, 'product_qty': 5, 'price_unit': 0.0}),
            ],
        })

    # Q-1657 shape: widget 40.00 less 10% = 36.00 net x 2, band 12.00 x 5,
    # fuel surcharge 3.50 inside the sub-total 135.50, transport 15.00 below
    # it, TPS 7.53, TVQ 15.01, total 173.04. Untaxed = 150.50.
    Q1657 = {
        'line_items': [
            {'po_line_index': 0, 'description': 'SYN-40 widget', 'qty': 2.0, 'unit_price': 36.0},
            {'po_line_index': 1, 'description': 'SYN-12 band', 'qty': 5.0, 'unit_price': 12.0},
            {'po_line_index': -1, 'description': 'Surcharge de carburant', 'qty': 1.0,
             'unit_price': 3.5},
        ],
        'landed_costs': [{'description': 'Transport', 'amount': 15.0}],
        # the AI's own (wrong) reading: the printed sub-total
        'untaxed_total': 135.5,
        'grand_total': 173.04,
        'taxes': [
            {'label': 'TPS', 'amount': 7.53},
            {'label': 'TVQ', 'amount': 15.01},
        ],
    }

    def _analyse(self, response, wizard_env=None):
        env = wizard_env or self.env
        wizard = env['purchase.quote.analysis.wizard'].create({
            'purchase_order_id': self.po.id,
            'input_mode': 'text',
            'quote_text': 'synthetic quote',
        })
        with self.mock_post(self.ok(response)):
            wizard.action_analyse()
        return wizard

    def _apply(self, wizard):
        wizard.action_apply_prices()
        if wizard.state == 'review_landed':
            for lc in wizard.landed_cost_ids:
                lc.product_id = (
                    self.fee_surcharge if 'carburant' in lc.description.lower()
                    else self.fee_transport
                )
            wizard.action_apply_landed_costs()

    def _last_check(self):
        msgs = self.po.message_ids.filtered(
            lambda m: '✅' in (m.body or '') or '⚠️' in (m.body or ''))
        self.assertTrue(msgs, "the total check must post a chatter line")
        return msgs[0].body

    def test_q1657_total_minus_taxes(self):
        wizard = self._analyse(self.Q1657)
        self.assertEqual(wizard.quote_untaxed_total, 150.5)
        self.assertEqual(wizard.quote_total_source, 'taxes')
        self._apply(wizard)
        self.assertEqual(self.po.amount_untaxed, 150.5)
        body = self._last_check()
        self.assertIn('matches the vendor quote', body)
        self.assertIn('quote total minus taxes', body)

    def test_ai_untaxed_reading_is_ignored(self):
        """153.50 and 135.50 were the AI's wrong readings on #1657."""
        for wrong in (135.5, 153.5, None):
            wizard = self._analyse(dict(self.Q1657, untaxed_total=wrong))
            self.assertEqual(wizard.quote_untaxed_total, 150.5)

    def test_no_taxes_falls_back_to_lines(self):
        response = dict(self.Q1657, taxes=[], grand_total=150.5, untaxed_total=None)
        wizard = self._analyse(response)
        self.assertEqual(wizard.quote_total_source, 'lines')
        # 2 x 36 + 5 x 12 + 3.50 + 15.00
        self.assertEqual(wizard.quote_untaxed_total, 150.5)
        self._apply(wizard)
        body = self._last_check()
        self.assertIn('matches the vendor quote', body)
        self.assertIn('sum of the quote lines and fees', body)

    def test_no_grand_total_falls_back_to_lines(self):
        response = dict(self.Q1657, grand_total=None)
        del response['untaxed_total']
        wizard = self._analyse(response)
        self.assertEqual(wizard.quote_total_source, 'lines')
        self.assertEqual(wizard.quote_untaxed_total, 150.5)

    def test_null_tax_amounts_do_not_count(self):
        response = dict(self.Q1657, taxes=[{'label': 'TPS', 'amount': None}])
        wizard = self._analyse(response)
        self.assertEqual(wizard.quote_total_source, 'lines')

    def test_unmatched_line_counts_in_fallback(self):
        response = dict(self.Q1657, taxes=[], grand_total=None)
        response['line_items'] = self.Q1657['line_items'] + [
            {'po_line_index': -1, 'description': 'SYN-9 bracket kit', 'qty': 1.0, 'unit_price': 9.0},
        ]
        wizard = self._analyse(response)
        self.assertEqual(wizard.quote_untaxed_total, 159.5)
        self._apply(wizard)
        body = self._last_check()
        self.assertIn('differs from the vendor', body)
        self.assertIn('sum of the quote lines and fees', body)

    def test_rounding_noise(self):
        """173.04 - 7.53 - 15.01 is 150.49999999999997 in floats."""
        response = dict(self.Q1657, grand_total=100.3, taxes=[
            {'label': 'TPS', 'amount': 0.1}, {'label': 'TVQ', 'amount': 0.2},
        ])
        wizard = self._analyse(response)
        self.assertEqual(wizard.quote_untaxed_total, 100.0)
        self.assertEqual(self._analyse(self.Q1657).quote_untaxed_total, 150.5)

    def test_differs_names_the_method(self):
        response = dict(self.Q1657, grand_total=999.99)
        wizard = self._analyse(response)
        self._apply(wizard)
        body = self._last_check()
        self.assertIn('differs from the vendor', body)
        self.assertIn('quote total minus taxes', body)

    def test_french_chatter(self):
        self.env['res.lang']._activate_lang('fr_CA')
        fr_env = self.env(context=dict(self.env.context, lang='fr_CA'))
        wizard = self._analyse(self.Q1657, wizard_env=fr_env)
        self._apply(wizard)
        body = self._last_check()
        self.assertIn('correspond à la soumission', body)
        self.assertIn('total de la soumission moins les taxes', body)

        response = dict(self.Q1657, taxes=[], grand_total=None)
        response['line_items'] = self.Q1657['line_items'] + [
            {'po_line_index': -1, 'description': 'SYN-9 bracket kit', 'qty': 1.0, 'unit_price': 9.0},
        ]
        wizard = self._analyse(response, wizard_env=fr_env)
        self._apply(wizard)
        body = self._last_check()
        self.assertIn('diffère de la soumission', body)
        self.assertIn('somme des lignes et des frais', body)
