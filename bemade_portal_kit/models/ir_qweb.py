# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
from odoo import models

from ..tools import pk_field_fallback


class IrQweb(models.AbstractModel):
    _inherit = 'ir.qweb'

    def _prepare_environment(self, values):
        """Task 5739 (kit 1.30): the autosave field's template
        (``bemade_portal_kit.pk_field_autosave``) draws its first view with
        ``pk_field_fallback``, whoever renders it: a consumer's page passes
        its own render values, not always the kit's ``pk_render_helpers``."""
        values.setdefault('pk_field_fallback', pk_field_fallback)
        return super()._prepare_environment(values)
