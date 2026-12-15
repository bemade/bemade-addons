from odoo import Command, api, fields, models
from odoo.exceptions import AccessError

APP_FIELD = "home_menu_app_ids"


class ResUsers(models.Model):
    _inherit = "res.users"

    home_menu_app_ids = fields.One2many(
        "res.users.home.menu.app", "user_id", string="Home Screen Apps"
    )
    home_menu_hidden_ids = fields.Many2many(
        "ir.ui.menu",
        string="Hidden Apps",
        compute="_compute_home_menu_hidden_ids",
        help="Apps this user has hidden from their home screen.",
    )

    @property
    def SELF_READABLE_FIELDS(self):
        return super().SELF_READABLE_FIELDS + [APP_FIELD, "home_menu_hidden_ids"]

    @property
    def SELF_WRITEABLE_FIELDS(self):
        return super().SELF_WRITEABLE_FIELDS + [APP_FIELD]

    @api.depends("home_menu_app_ids.visible")
    def _compute_home_menu_hidden_ids(self):
        for user in self:
            hidden = user.home_menu_app_ids.filtered(lambda line: not line.visible)
            user.home_menu_hidden_ids = hidden.menu_id

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        users._home_menu_sync_apps()
        return users

    def write(self, vals):
        if APP_FIELD in vals:
            self._home_menu_check_commands(vals[APP_FIELD])
        res = super().write(vals)
        if any(key.startswith(("groups_id", "in_group_", "sel_groups_")) for key in vals):
            self._home_menu_sync_apps()
        return res

    def _home_menu_is_manager(self):
        return self.env.su or self.env.user.has_group("base.group_erp_manager")

    def _home_menu_check_commands(self, commands):
        """Keep a user's write on their own record to their own toggles.

        Base ``res.users.write`` runs self-writeable fields as superuser, so
        without this a user could reach other users' lines through their own
        record. Only ``visible`` updates on the user's own lines get through.
        """
        if self._home_menu_is_manager():
            return
        own = self.env.user.sudo().home_menu_app_ids
        if self != self.env.user or any(
            command[0] != Command.UPDATE
            or command[1] not in own.ids
            or set(command[2]) - {"visible"}
            for command in commands
        ):
            raise AccessError(self.env._("You can only show or hide your own apps."))

    def _home_menu_sync_apps(self):
        """Keep one line per top-level app each internal user can open.

        New apps get a shown line; lines for apps the user can no longer open
        are dropped, so an app regained later comes back shown.
        """
        Line = self.env["res.users.home.menu.app"].sudo()
        for user in self.sudo().filtered(lambda u: u.active and u._is_internal()):
            apps = (
                self.env["ir.ui.menu"]
                .with_user(user)
                .search([("parent_id", "=", False)])
            )
            # Searched, not read through the one2many: the field cache may
            # hold a rule-filtered value read earlier by a non-manager.
            lines = Line.search([("user_id", "=", user.id)])
            lost = lines.filtered(lambda line: line.menu_id not in apps)
            lost.unlink()
            missing = apps - (lines - lost).menu_id
            if missing:
                Line.create(
                    [{"user_id": user.id, "menu_id": menu.id} for menu in missing]
                )

    def _home_menu_hidden_menu_ids(self):
        self.ensure_one()
        lines = self.env["res.users.home.menu.app"].sudo().search(
            [("user_id", "=", self.id), ("visible", "=", False)]
        )
        return lines.menu_id.ids

    def _home_menu_notify(self):
        for user in self:
            user._bus_send(
                "web_enterprise_home_menu_hide/hidden",
                {"hidden_menu_ids": user._home_menu_hidden_menu_ids()},
            )

    def action_home_menu_show_all(self):
        if not self._home_menu_is_manager() and self != self.env.user:
            raise AccessError(self.env._("You can only show or hide your own apps."))
        hidden = self.env["res.users.home.menu.app"].sudo().search(
            [("user_id", "in", self.ids), ("visible", "=", False)]
        )
        hidden.write({"visible": True})
        return True
