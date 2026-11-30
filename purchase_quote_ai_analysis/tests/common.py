from odoo.addons.bemade_llm.tests.common import LlmCase

DUMMY_KEY = 'sk-test-dummy-deepseek'


class QuoteLlmCase(LlmCase):
    """``LlmCase`` (``mock_post``, ``ok``) with the module's own DeepSeek
    provider and quote stream, given a dummy key."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.deepseek = cls.env.ref('purchase_quote_ai_analysis.llm_provider_deepseek')
        cls.quote_stream = cls.env.ref('purchase_quote_ai_analysis.llm_stream_purchase_quote_analysis')
        cls.deepseek.api_key = DUMMY_KEY
