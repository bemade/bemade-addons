# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1873: drop the three stale portal-therapist project rules
(noupdate orphans of the old project integration). No-op when absent."""
from odoo import SUPERUSER_ID, api

from odoo.addons.bemade_sports_clinic.hooks import sc_drop_stale_project_rules


def migrate(cr, version):
    sc_drop_stale_project_rules(api.Environment(cr, SUPERUSER_ID, {}))
