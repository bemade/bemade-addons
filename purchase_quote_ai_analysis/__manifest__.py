{
    'name': 'Purchase Quote AI Analysis',
    'version': '19.0.1.2.0',
    'category': 'Inventory/Purchase',
    'license': 'LGPL-3',
    'author': 'Bemade Inc.',
    'website': 'https://www.bemade.org',
    'depends': ['purchase', 'bemade_llm'],
    'description': """
Purchase Quote AI Analysis
==========================

Analyse a vendor's quote against an RFQ: upload or paste the quote, let
the AI (DeepSeek, through the shared ``bemade_llm`` backend) parse the line
items, then review and apply.

- **Price apply**: quoted net unit prices (after any discount) are written to
  the RFQ lines — rounded to the Product Price precision — and to the
  product's supplier info for that vendor.

- **Landed costs on the purchase order**: detected freight/handling/surcharge
  amounts are added as service lines on the RFQ itself, so the RFQ total
  matches the vendor quote. Re-analysing is idempotent — existing fee lines
  (including manually added ones) are updated in place, never duplicated.
  A landed cost left unmapped while marked to apply raises an error instead
  of being silently dropped.

- **Discrepancy review**: products missing from the quote, extra quote lines,
  and quantity mismatches are surfaced before anything is applied.

- **Total sanity check**: after apply, the RFQ's untaxed total is compared to
  the quote's and the verdict is posted to the RFQ chatter. The quote's
  untaxed total is computed, not read: its printed grand total minus its
  printed taxes (TPS/TVQ, GST/HST…), or, when the quote prints no taxes or no
  total, the sum of every quote line (matched or not) and fee. The chatter
  line names the method used.

- **French**: the wizard and its chatter messages are translated
  (``i18n/fr.po``, used for every French locale).

Extension hook: ``_post_apply_landed_costs`` runs after fee lines are applied,
letting downstream modules mirror the charges elsewhere (e.g. onto a linked
sales order).

Setup
-----
The module creates the ``bemade_llm`` provider *DeepSeek* and the stream
*Vendor quote analysis* (code ``purchase_quote_analysis``). Set the DeepSeek
API key on the provider under Settings → Technical → LLM → Providers
(administrators only), or in the environment variable
``BEMADE_LLM_KEY_DEEPSEEK``. Untick *Enabled* on the stream to switch the
analysis off.

Upgrading from 19.0.1.0.x copies the key from the former system parameter
``purchase_quote_ai_analysis.deepseek_api_key`` (or
``fitcrew_supply_workflow.deepseek_api_key``) onto the provider, unless the
provider already has one. The former parameters are no longer read.

On a neutralized database ``bemade_llm`` blanks the key and archives the
provider, so the analysis reports that it is not configured.

For PDF quote uploads, install ``pypdf`` in the Odoo virtualenv::

    pip install pypdf
    """,
    'data': [
        'security/ir.model.access.csv',
        'data/llm_data.xml',
        'views/purchase_order_views.xml',
        'wizard/quote_analysis_wizard_views.xml',
    ],
    'pre_init_hook': 'pre_init_hook',
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'auto_install': False,
    'application': False,
}
