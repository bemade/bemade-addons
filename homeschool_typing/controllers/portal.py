# -*- coding: utf-8 -*-
# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""The trainer's page (full screen, no app chrome) and its tile on « Today »."""
import hashlib
import os

from werkzeug.exceptions import Forbidden

from odoo import http
from odoo.http import request

from odoo.addons.homeschool_portal.models.portal_kit import HS_APP
from odoo.addons.homeschool_practice.controllers.portal_kit import HomeschoolPracticeShell

from ..models.portal_kit import TYPING_URL

_STATIC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "src")
_asset_version = None


def asset_version():
    """Hash of the script and stylesheet: a code change reaches the browser without a version bump."""
    global _asset_version
    if _asset_version is None:
        digest = hashlib.sha1()
        for name in ("js/typing.js", "css/typing.css"):
            with open(os.path.join(_STATIC, name), "rb") as f:
                digest.update(f.read())
        _asset_version = digest.hexdigest()[:12]
    return _asset_version


class TypingPortal(http.Controller):

    @http.route(TYPING_URL, type="http", auth="user", website=False)
    def typing(self, **kw):
        """The trainer, for the learner himself. Its ✕ goes back to the portal app's
        « Today » while the app is on, else to the stock homeschool page."""
        student = request.env["homeschool.student"].sudo().search([("user_id", "=", request.env.uid)], limit=1)
        if not student or request.env.user._is_internal():
            raise Forbidden()
        kit = request.env["portal.kit"]
        in_app = kit._pk_shell_active() and kit._pk_current_app() == HS_APP
        html = request.env["ir.qweb"]._render("homeschool_typing.typing_app", {
            "html_lang": (request.env.user.lang or "fr_CA").replace("_", "-"),
            "asset_version": asset_version(), "exit_url": "/my/home" if in_app else "/my/homeschool",
        })
        return request.make_response("<!DOCTYPE html>\n" + str(html),
                                     headers=[("Content-Type", "text/html; charset=utf-8")])


class HomeschoolTypingShell(HomeschoolPracticeShell):

    def _hs_dash_typing(self, instance, scope, ctx):
        """« Today »'s tile: a way into the trainer for the learner (nothing for a tutor)."""
        student = ctx.get("hs_student")
        learner = bool(student) and ctx.get("hs_role") == "student"
        return {"hs_typing_url": TYPING_URL if learner else False}
