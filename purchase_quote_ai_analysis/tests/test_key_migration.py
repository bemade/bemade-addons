"""Use case: the DeepSeek key is set once, on the LLM provider.

Acceptance criteria
- Upgrading from 19.0.1.0.x copies ``purchase_quote_ai_analysis.deepseek_api_key``
  onto the DeepSeek provider when the provider has no key.
- Without it, ``fitcrew_supply_workflow.deepseek_api_key`` is copied.
- The module's own parameter wins over the fallback.
- A key already on the provider is never overwritten.
- Nothing to copy: the provider stays without key.
- The legacy parameters are left in place.
- The key never appears in the server log.
- A provider or stream that already exists with our code (installed by hand
  before) is adopted under our xmlid instead of clashing.
"""

from unittest.mock import patch

from odoo.tests import tagged

from odoo.addons.purchase_quote_ai_analysis import hooks

from .common import QuoteLlmCase

OWN = 'purchase_quote_ai_analysis.deepseek_api_key'
FALLBACK = 'fitcrew_supply_workflow.deepseek_api_key'


@tagged('-at_install', 'post_install')
class TestKeyMigration(QuoteLlmCase):
    def setUp(self):
        super().setUp()
        self.icp = self.env['ir.config_parameter'].sudo()
        self.icp.set_param(OWN, False)
        self.icp.set_param(FALLBACK, False)
        self.deepseek.api_key = False

    def test_copies_fallback_key(self):
        self.icp.set_param(FALLBACK, 'sk-dummy-fallback')
        with patch.object(hooks._logger, 'info') as log_info:
            self.assertTrue(hooks.migrate_deepseek_key(self.env))
        self.assertTrue(log_info.called)
        self.assertNotIn('sk-dummy-fallback', repr(log_info.call_args_list))
        self.assertEqual(self.deepseek.api_key, 'sk-dummy-fallback')
        self.assertEqual(self.icp.get_param(FALLBACK), 'sk-dummy-fallback')

    def test_own_param_wins(self):
        self.icp.set_param(OWN, 'sk-dummy-own')
        self.icp.set_param(FALLBACK, 'sk-dummy-fallback')
        hooks.migrate_deepseek_key(self.env)
        self.assertEqual(self.deepseek.api_key, 'sk-dummy-own')

    def test_existing_key_kept(self):
        self.deepseek.api_key = 'sk-dummy-already-set'
        self.icp.set_param(FALLBACK, 'sk-dummy-fallback')
        self.assertFalse(hooks.migrate_deepseek_key(self.env))
        self.assertEqual(self.deepseek.api_key, 'sk-dummy-already-set')

    def test_nothing_to_copy(self):
        self.assertFalse(hooks.migrate_deepseek_key(self.env))
        self.assertFalse(self.deepseek.api_key)

    def test_adopt_existing_records(self):
        imd = self.env['ir.model.data']
        imd.search([
            ('module', '=', 'purchase_quote_ai_analysis'),
            ('name', 'in', (hooks.PROVIDER_XMLID, hooks.STREAM_XMLID)),
        ]).unlink()
        self.env.registry.clear_cache()
        hooks.adopt_existing_llm_records(self.env)
        self.assertEqual(
            self.env.ref('purchase_quote_ai_analysis.llm_provider_deepseek'), self.deepseek,
        )
        self.assertEqual(
            self.env.ref('purchase_quote_ai_analysis.llm_stream_purchase_quote_analysis'),
            self.quote_stream,
        )
