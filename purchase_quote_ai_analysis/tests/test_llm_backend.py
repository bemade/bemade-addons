"""Use case: the quote analysis goes through the bemade_llm stream.

Acceptance criteria
- The module ships the DeepSeek provider (https://api.deepseek.com,
  json_object, not local) and the ``purchase_quote_analysis`` stream
  (deepseek-chat, 4096 max tokens, 60 s timeout, cloud allowed, no
  pseudonymizer).
- « Analyse » sends ONE request to https://api.deepseek.com/chat/completions
  with the stream's model, the unchanged system prompt, the RFQ lines and the
  quote text (as data), ``response_format`` json_object, the provider key
  and a 60 s timeout.
- An answer that does not follow ``QUOTE_SCHEMA`` gives a clean UserError
  that does not contain the answer text; nothing is written to the wizard.
- A disabled stream, a missing stream, an archived provider (neutralized
  copy) or a provider without key gives the « not configured » UserError and
  sends nothing.
- A transport failure (HTTP 500) gives a clean UserError without the
  provider's body.
- A truncated answer says the quote is too long.
- No prompt, quote or answer text reaches ``ir.logging``.
- The deprecated ``_call_deepseek`` seam still works when patched to
  return a JSON string (fitcrew_supply_workflow's tests rely on it).
"""

import json
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from odoo.addons.bemade_llm.tests.common import FakeResponse, chat_payload
from odoo.addons.purchase_quote_ai_analysis.wizard.quote_analysis_wizard import (
    QUOTE_SCHEMA,
    SYSTEM_PROMPT,
    PurchaseQuoteAnalysisWizard,
)

from .common import DUMMY_KEY, QuoteLlmCase

QUOTE_TEXT = 'SYNTHETIC-QUOTE ZX-41 widget 2 x 12.00 net'
ANSWER = {
    'line_items': [
        {'po_line_index': 0, 'description': 'ZX-41 widget', 'qty': 2.0, 'unit_price': 12.0},
    ],
    'landed_costs': [{'description': 'Transport', 'amount': 5.0}],
    'untaxed_total': 29.0,
}


@tagged('-at_install', 'post_install')
class TestLlmBackend(QuoteLlmCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env['res.partner'].create({'name': 'Synthetic Vendor', 'is_company': True})
        cls.product = cls.env['product.product'].create({'name': 'ZX-41 widget', 'type': 'consu'})
        cls.po = cls.env['purchase.order'].create({
            'partner_id': cls.vendor.id,
            'order_line': [(0, 0, {'product_id': cls.product.id, 'product_qty': 2})],
        })

    def _wizard(self):
        return self.env['purchase.quote.analysis.wizard'].create({
            'purchase_order_id': self.po.id,
            'input_mode': 'text',
            'quote_text': QUOTE_TEXT,
        })

    def _assert_not_configured(self, wizard):
        with self.mock_post(self.ok(ANSWER)) as calls:
            with self.assertRaises(UserError) as caught:
                wizard.action_analyse()
        self.assertEqual(calls, [])
        self.assertIn('not configured', str(caught.exception))
        self.assertEqual(wizard.state, 'input')
        return caught.exception

    def test_shipped_records(self):
        self.assertEqual(self.deepseek.code, 'deepseek')
        self.assertEqual(self.deepseek.base_url, 'https://api.deepseek.com')
        self.assertEqual(self.deepseek.structured_output, 'json_object')
        self.assertFalse(self.deepseek.is_local)
        stream = self.quote_stream
        self.assertEqual(stream.code, 'purchase_quote_analysis')
        self.assertEqual(stream.provider_id, self.deepseek)
        self.assertEqual(stream.model, 'deepseek-chat')
        self.assertEqual(stream.max_tokens, 4096)
        self.assertEqual(stream.timeout, 60)
        self.assertTrue(stream.allow_cloud)
        self.assertTrue(stream.enabled)
        self.assertEqual(stream.pseudonymizer, 'none')

    def test_request(self):
        wizard = self._wizard()
        with self.mock_post(self.ok(ANSWER)) as calls:
            wizard.action_analyse()
        self.assertEqual(len(calls), 1)
        call = calls[0]
        self.assertEqual(call['url'], 'https://api.deepseek.com/chat/completions')
        self.assertEqual(call['headers']['Authorization'], f'Bearer {DUMMY_KEY}')
        self.assertEqual(call['timeout'], 60)
        body = call['json']
        self.assertEqual(body['model'], 'deepseek-chat')
        self.assertEqual(body['max_tokens'], 4096)
        self.assertEqual(body['response_format'], {'type': 'json_object'})
        system, user = body['messages']
        self.assertIn(SYSTEM_PROMPT, system['content'])
        self.assertIn('Line 0: ZX-41 widget', user['content'])
        self.assertIn(QUOTE_TEXT, user['content'])
        self.assertEqual(wizard.state, 'review_prices')
        self.assertEqual(wizard.price_line_ids.quoted_unit_price, 12.0)
        self.assertEqual(wizard.quote_untaxed_total, 29.0)

    def test_schema_allows_extra_keys_and_missing_total(self):
        answer = dict(ANSWER, currency='CAD')
        del answer['untaxed_total']
        wizard = self._wizard()
        with self.mock_post(self.ok(answer)):
            wizard.action_analyse()
        self.assertEqual(wizard.state, 'review_prices')
        # no printed total or taxes: the lines + fees sum, 2 x 12.00 + 5.00 (#1801)
        self.assertEqual(wizard.quote_untaxed_total, 29.0)
        self.assertEqual(wizard.quote_total_source, 'lines')

    def test_schema_invalid_answer(self):
        bad = {'line_items': [{'po_line_index': 0, 'unit_price': 'TWELVE-SECRET-TEXT'}]}
        wizard = self._wizard()
        with mute_logger('odoo.addons.purchase_quote_ai_analysis.wizard.quote_analysis_wizard'):
            with self.mock_post(self.ok(bad)):
                with self.assertRaises(UserError) as caught:
                    wizard.action_analyse()
        self.assertNotIn('TWELVE-SECRET-TEXT', str(caught.exception))
        self.assertIn('could not be read', str(caught.exception))
        self.assertFalse(wizard.price_line_ids)

    def test_not_json_answer(self):
        wizard = self._wizard()
        with mute_logger('odoo.addons.purchase_quote_ai_analysis.wizard.quote_analysis_wizard'):
            with self.mock_post(self.ok('Sorry, I cannot help with RAW-PROSE-TEXT')):
                with self.assertRaises(UserError) as caught:
                    wizard.action_analyse()
        self.assertNotIn('RAW-PROSE-TEXT', str(caught.exception))

    def test_truncated_answer(self):
        payload = chat_payload('{"line_items": [')
        payload['choices'][0]['finish_reason'] = 'length'
        wizard = self._wizard()
        with self.mock_post(FakeResponse(200, payload)):
            with self.assertRaises(UserError) as caught:
                wizard.action_analyse()
        self.assertIn('cut off', str(caught.exception))

    def test_http_error_hides_body(self):
        wizard = self._wizard()
        with self.mock_post(FakeResponse(500, {'error': 'PROVIDER-BODY-TEXT'})):
            with self.assertRaises(UserError) as caught:
                wizard.action_analyse()
        self.assertNotIn('PROVIDER-BODY-TEXT', str(caught.exception))
        self.assertIn('could not be reached', str(caught.exception))

    def test_unreachable(self):
        wizard = self._wizard()
        with self.mock_post(exc=self.TransportError('boom')):
            with self.assertRaises(UserError) as caught:
                wizard.action_analyse()
        self.assertIn('could not be reached', str(caught.exception))

    def test_disabled_stream(self):
        self.quote_stream.enabled = False
        self._assert_not_configured(self._wizard())

    def test_missing_stream(self):
        self.quote_stream.active = False
        self._assert_not_configured(self._wizard())

    def test_archived_provider(self):
        # what bemade_llm's neutralize does on a copy
        self.deepseek.write({'active': False, 'api_key': False})
        self._assert_not_configured(self._wizard())

    def test_no_key(self):
        self.deepseek.api_key = False
        self._assert_not_configured(self._wizard())

    def test_env_key_counts(self):
        self.deepseek.api_key = False
        with patch.dict('os.environ', {'BEMADE_LLM_KEY_DEEPSEEK': 'sk-env-dummy'}):
            with self.mock_post(self.ok(ANSWER)) as calls:
                self._wizard().action_analyse()
        self.assertEqual(calls[0]['headers']['Authorization'], 'Bearer sk-env-dummy')

    def test_french_not_configured(self):
        self.env['res.lang']._activate_lang('fr_CA')
        self.quote_stream.enabled = False
        wizard = self._wizard().with_context(lang='fr_CA')
        with self.mock_post(self.ok(ANSWER)):
            with self.assertRaises(UserError) as caught:
                wizard.action_analyse()
        self.assertIn("n'est pas configurée", str(caught.exception))

    def test_no_content_in_logging(self):
        Logging = self.env['ir.logging'].sudo()
        before = Logging.search([]).ids
        with self.mock_post(self.ok(ANSWER)):
            self._wizard().action_analyse()
        lines = Logging.search([('id', 'not in', before)])
        self.assertTrue(lines.filtered(lambda line: 'stream=purchase_quote_analysis' in line.message))
        for line in lines:
            self.assertNotIn('ZX-41', line.message)
            self.assertNotIn('SYNTHETIC-QUOTE', line.message)
            self.assertNotIn('procurement assistant', line.message)
            self.assertNotIn(DUMMY_KEY, line.message)

    def test_legacy_call_deepseek_seam(self):
        wizard = self._wizard()
        with patch.object(
            PurchaseQuoteAnalysisWizard, '_call_deepseek', return_value=json.dumps(ANSWER),
        ), self.mock_post(self.ok(ANSWER)) as calls:
            wizard.action_analyse()
        self.assertEqual(calls, [])
        self.assertEqual(wizard.state, 'review_prices')

    def test_schema_matches_prompt(self):
        self.assertEqual(
            set(QUOTE_SCHEMA['properties']),
            {'line_items', 'landed_costs', 'untaxed_total', 'grand_total', 'taxes'},
        )
        for key in QUOTE_SCHEMA['properties']:
            self.assertIn(f'"{key}"', SYSTEM_PROMPT)
