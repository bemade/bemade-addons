# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5585 (slim shell): the JS terms of a kit app page.

``GET /my/app/translations?lang=&hash=`` — the core's translations answer
(``/web/webclient/translations``: same JSON, same hash protocol and cache
headers) for the shell's modules only (``ir.http._pk_shell_translation_modules``).
"""
from odoo import http
from odoo.http import request

from odoo.addons.web.controllers.webclient import WebClient


class PortalKitTranslations(http.Controller):

    @http.route('/my/app/translations', type='http', auth='public', readonly=True, sitemap=False)
    def pk_translations(self, hash=None, lang=None, **_kw):
        mods = request.env['ir.http'].sudo()._pk_shell_translation_modules()
        return WebClient().translations(hash, mods=','.join(mods), lang=lang)
