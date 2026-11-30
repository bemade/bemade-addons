# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""The trainer in the homeschool portal app: a « Typing » nav entry and a tile
on « Today », for the learner (the trainer itself is a full-screen page)."""
from odoo import api, models
from odoo.tools.translate import LazyTranslate

from odoo.addons.bemade_portal_kit.tools import pk_nav
from odoo.addons.bemade_portal_kit_dashboard.models.portal_kit_dashboard import pk_dash_widget
from odoo.addons.homeschool_portal.models.portal_kit import HS_APP, HS_LEARNER

_lt = LazyTranslate(__name__)

TYPING_URL = "/my/homeschool/typing"


class HomeschoolTypingPortalKit(models.AbstractModel):
    _inherit = "portal.kit"

    @api.model
    def _pk_nav(self):
        return list(super()._pk_nav()) + [
            pk_nav("hs_typing", _lt("Typing"), "hs_typing", TYPING_URL, {HS_LEARNER}, 52, ("tab", "rail"),
                   app=HS_APP),
        ]


class HomeschoolTypingDashboard(models.AbstractModel):
    _inherit = "portal.kit.dashboard"

    @api.model
    def _pk_widgets(self):
        return list(super()._pk_widgets()) + [
            pk_dash_widget("hs_typing", _lt("Typing"), "left", "homeschool_typing.hs_dash_typing",
                           builder="_hs_dash_typing", can="hs.dashboard", app=HS_APP),
        ]
