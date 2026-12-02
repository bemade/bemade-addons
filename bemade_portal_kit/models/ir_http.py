# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
from odoo import api, models, tools
from odoo.modules.module import get_manifest

SHELL_BUNDLES = ('bemade_portal_kit.assets_shell', 'bemade_portal_kit.assets_shell_minimal')


class IrHttp(models.AbstractModel):
    _inherit = 'ir.http'

    @classmethod
    def _get_translation_frontend_modules_name(cls):
        """Task 5197 (P2): serve the kit's JS terms (``_t``) to frontend
        pages — on a website DB the frontend loads /website/translations,
        which only includes the modules listed here."""
        mods = super()._get_translation_frontend_modules_name()
        return mods + ['bemade_portal_kit']

    @api.model
    @tools.ormcache()
    def _pk_shell_translation_modules(self):
        """Task 5585: the modules whose JS terms a slim-shell page needs
        (``/my/app/translations``): ``web``, the kit, and every installed
        module that registers files in a shell bundle — no website ones.
        A module whose scripts reach the shell another way extends this."""
        mods = ['web', 'bemade_portal_kit']
        for module in sorted(self.env.registry._init_modules):
            if module in mods:
                continue
            assets = (get_manifest(module) or {}).get('assets') or {}
            if any(bundle in assets for bundle in SHELL_BUNDLES):
                mods.append(module)
        return tuple(mods)

    @api.model
    def _pk_shell_session_info(self):
        """Task 5585: ``web.frontend_layout``'s session info, with the kit's
        translations route (``/website/translations`` serves every website
        module's terms, ~400 KB, to every page)."""
        info = self.get_frontend_session_info()
        info['translationURL'] = '/my/app/translations'
        return info
