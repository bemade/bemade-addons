from odoo import Command
from odoo.tests import TransactionCase, new_test_user


class HomeMenuHideCase(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env, login="hmh_user",
            name="Home Menu User",
            groups="base.group_user",
            tz="America/Toronto",
        )
        cls.colleague = new_test_user(
            cls.env,
            login="hmh_colleague",
            name="Home Menu Colleague",
            groups="base.group_user",
            tz="America/Toronto",
        )
        cls.manager = new_test_user(
            cls.env,
            login="hmh_manager",
            name="Home Menu Manager",
            groups="base.group_user,base.group_erp_manager",
            tz="America/Toronto",
        )
        # A top-level app every internal user can open.
        cls.action = cls.env["ir.actions.act_window"].create(
            {"name": "HMH Partners", "res_model": "res.partner"}
        )
        cls.app = cls.env["ir.ui.menu"].create({"name": "HMH App", "sequence": 1})
        cls.env["ir.ui.menu"].create(
            {"name": "HMH Entry", "parent_id": cls.app.id, "action": f"ir.actions.act_window,{cls.action.id}"}
        )
        # A top-level app only members of a dedicated group can open.
        cls.secret_group = cls.env["res.groups"].create({"name": "HMH Secret"})
        cls.secret_app = cls.env["ir.ui.menu"].create(
            {"name": "HMH Secret App", "groups_id": [Command.link(cls.secret_group.id)]}
        )
        cls.env["ir.ui.menu"].create(
            {
                "name": "HMH Secret Entry",
                "parent_id": cls.secret_app.id,
                "action": f"ir.actions.act_window,{cls.action.id}",
            }
        )
        (cls.user | cls.colleague | cls.manager)._home_menu_sync_apps()

    def _apps_of(self, user):
        """Top-level menus ``user`` can open (what the home screen offers)."""
        return self.env["ir.ui.menu"].with_user(user).search([("parent_id", "=", False)])

    def _line(self, user, menu):
        return user.sudo().home_menu_app_ids.filtered(lambda line: line.menu_id == menu)

    def _hide(self, user, menu, as_user=None):
        as_user = as_user or user
        line = self._line(user, menu)
        user.with_user(as_user).write(
            {"home_menu_app_ids": [Command.update(line.id, {"visible": False})]}
        )
