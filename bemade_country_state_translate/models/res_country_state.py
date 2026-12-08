# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
from odoo import fields, models


class ResCountryState(models.Model):
    _inherit = 'res.country.state'

    # Core keeps its string, help and ``required``; only ``translate`` is added.
    name = fields.Char(translate=True)
