"""An administrator rescues a user; a non-administrator cannot touch others.

Acceptance criteria covered:

10. A non-administrator cannot read another user's hidden set (it reads as
    empty) and cannot change it (AccessError), nor "show all" for them.
11. A user manager (Access Rights) can read and change any user's hidden set
    from the user form, see it as a column in the users list, and "show all"
    for them.
12. Any change to a user's hidden set is pushed to that user's open sessions
    (bus notification on the target user's channel).
"""
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import Form, tagged
from odoo.tools.misc import mute_logger

from .common import HomeMenuHideCase


@tagged("post_install", "-at_install")
class TestAdminRescue(HomeMenuHideCase):
    @mute_logger("odoo.addons.base.models.ir_rule", "odoo.models", "odoo.addons.base.models.ir_model")
    def test_non_admin_cannot_read_or_change_others(self):
        self._hide(self.colleague, self.app)
        line = self._line(self.colleague, self.app)
        as_user = self.colleague.with_user(self.user)
        self.env.invalidate_all()  # an RPC starts from an empty cache
        values = as_user.read(["home_menu_app_ids", "home_menu_hidden_ids"])[0]
        self.assertFalse(values["home_menu_app_ids"])
        self.assertFalse(values["home_menu_hidden_ids"])
        self.env.invalidate_all()
        self.assertFalse(
            self.env["res.users.home.menu.app"]
            .with_user(self.user)
            .search([("user_id", "=", self.colleague.id)])
        )
        with self.assertRaises(AccessError):
            line.with_user(self.user).write({"visible": True})
        with self.assertRaises(AccessError):
            as_user.write({"home_menu_app_ids": [Command.update(line.id, {"visible": True})]})
        with self.assertRaises(AccessError):
            as_user.action_home_menu_show_all()
        self.assertEqual(self.colleague._home_menu_hidden_menu_ids(), [self.app.id])

    def test_admin_changes_from_user_form(self):
        # hr's part of the user form reads employee_ids. A module that makes
        # that field HR-only (employee_portal does) stops an admin without HR
        # rights from opening any user's form, with or without this addon.
        # That is not what this test is about, so the admin is an HR officer.
        hr_officer = self.env.ref("hr.group_hr_user", raise_if_not_found=False)
        if hr_officer:
            self.manager.groups_id = [Command.link(hr_officer.id)]
        form = Form(self.user.with_user(self.manager), view="base.view_users_form")
        index = form.home_menu_app_ids.ids.index(self._line(self.user, self.app).id)
        with form.home_menu_app_ids.edit(index) as line:
            line.visible = False
        form.save()
        self.assertEqual(self.user._home_menu_hidden_menu_ids(), [self.app.id])
        self.assertEqual(self.user.with_user(self.manager).home_menu_hidden_ids, self.app)

    def test_admin_show_all(self):
        self._hide(self.user, self.app)
        self.user.with_user(self.manager).action_home_menu_show_all()
        self.assertFalse(self.user._home_menu_hidden_menu_ids())

    def test_users_list_has_hidden_column(self):
        arch = self.env["res.users"].with_user(self.manager).get_view(
            self.env.ref("base.view_users_tree").id, "list"
        )["arch"]
        self.assertIn('name="home_menu_hidden_ids"', arch)

    def test_change_is_pushed_to_target(self):
        sent = []
        Bus = type(self.env["bus.bus"])
        with patch.object(Bus, "_sendone", autospec=True, side_effect=lambda bus, *a: sent.append(a)):
            self._hide(self.user, self.app, as_user=self.manager)
        sent = [a for a in sent if a[1] == "web_enterprise_home_menu_hide/hidden"]
        self.assertEqual(len(sent), 1)
        channel, _type, message = sent[0]
        self.assertEqual(channel, self.user.partner_id)
        self.assertEqual(message, {"hidden_menu_ids": [self.app.id]})
