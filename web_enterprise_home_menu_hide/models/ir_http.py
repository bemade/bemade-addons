from odoo import models


class IrHttp(models.AbstractModel):
    _inherit = "ir.http"

    def session_info(self):
        result = super().session_info()
        result.update(self._home_menu_session_info())
        return result

    def _home_menu_session_info(self):
        user = self.env.user
        if not user._is_internal():
            return {}
        if not self.env.cr.readonly:
            user._home_menu_sync_apps()
        return {"home_menu_hidden_menu_ids": user._home_menu_hidden_menu_ids()}
