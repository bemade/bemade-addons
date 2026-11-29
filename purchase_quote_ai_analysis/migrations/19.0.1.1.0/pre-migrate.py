from odoo import SUPERUSER_ID, api

from odoo.addons.purchase_quote_ai_analysis.hooks import adopt_existing_llm_records


def migrate(cr, version):
    adopt_existing_llm_records(api.Environment(cr, SUPERUSER_ID, {}))
