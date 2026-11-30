import logging

_logger = logging.getLogger(__name__)

PROVIDER_XMLID = 'llm_provider_deepseek'
STREAM_XMLID = 'llm_stream_purchase_quote_analysis'
PROVIDER_CODE = 'deepseek'
STREAM_CODE = 'purchase_quote_analysis'

# Where the DeepSeek key lived before 19.0.1.1.0, in order of preference.
LEGACY_KEY_PARAMS = (
    'purchase_quote_ai_analysis.deepseek_api_key',
    'fitcrew_supply_workflow.deepseek_api_key',
)


def adopt_existing_llm_records(env):
    """Give an existing provider/stream with our code our xmlid, so loading
    ``data/llm_data.xml`` reuses it (noupdate: left as configured) instead of
    failing on the unique code."""
    imd = env['ir.model.data'].sudo()
    for model, code, name in (
        ('bemade.llm.provider', PROVIDER_CODE, PROVIDER_XMLID),
        ('bemade.llm.stream', STREAM_CODE, STREAM_XMLID),
    ):
        if env.ref(f'purchase_quote_ai_analysis.{name}', raise_if_not_found=False):
            continue
        record = env[model].sudo().with_context(active_test=False).search(
            [('code', '=', code)], limit=1,
        )
        if record:
            imd.create({
                'module': 'purchase_quote_ai_analysis',
                'name': name,
                'model': model,
                'res_id': record.id,
                'noupdate': True,
            })
            _logger.info("purchase_quote_ai_analysis: adopted existing %s %r", model, code)


def migrate_deepseek_key(env):
    """Copy the legacy DeepSeek key onto the DeepSeek LLM provider, once.

    A key already on the provider is never overwritten. The legacy parameters
    are left in place (removed in a later release). The key is never logged.

    :return: True when a key was copied
    """
    provider = env.ref(f'purchase_quote_ai_analysis.{PROVIDER_XMLID}', raise_if_not_found=False)
    if not provider:
        return False
    provider = provider.sudo()
    if provider.api_key:
        return False
    icp = env['ir.config_parameter'].sudo()
    for param in LEGACY_KEY_PARAMS:
        key = (icp.get_param(param) or '').strip()
        if key:
            provider.api_key = key
            _logger.info(
                "purchase_quote_ai_analysis: DeepSeek API key copied from parameter %s "
                "to LLM provider %s", param, provider.code,
            )
            return True
    return False


def pre_init_hook(env):
    adopt_existing_llm_records(env)


def post_init_hook(env):
    # A fresh install runs no migration: copy a key left by the client module.
    migrate_deepseek_key(env)
