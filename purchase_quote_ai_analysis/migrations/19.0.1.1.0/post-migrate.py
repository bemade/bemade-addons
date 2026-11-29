from odoo import SUPERUSER_ID, api

from odoo.addons.purchase_quote_ai_analysis.hooks import migrate_deepseek_key


def migrate(cr, version):
    migrate_deepseek_key(api.Environment(cr, SUPERUSER_ID, {}))
