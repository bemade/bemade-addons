"""A user hides and shows their own home-screen apps.

Acceptance criteria covered:

1. Any internal user can open their own preferences and see the "Home Screen"
   tab listing the top-level apps they can open, each with a show/hide toggle
   (Form smoke on the preferences view, as a non-administrator).
2. Hiding an app affects that user only: another user's hidden set is unchanged.
3. The hidden set is stored server-side per user and is delivered to the web
   client in the session info (so it survives log-out and browsers).
6. Hiding or showing apps changes no access: the menus the user can load are
   identical before and after.
7. "Show all" empties the hidden set in one call.
9. An app the user gains access to later is listed and shown by default; an
   app they lose access to leaves the list.
13. Hidden entries for menus that are deleted are dropped without error.
Security: a user's own-record write cannot reach another user's entries.
"""
from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import Form, tagged
from odoo.tools.misc import mute_logger

from .common import HomeMenuHideCase


@tagged("post_install", "-at_install")
class TestOwnHiddenApps(HomeMenuHideCase):
    def test_lists_accessible_apps_all_shown(self):
        lines = self.user.home_menu_app_ids
        self.assertEqual(lines.menu_id, self._apps_of(self.user))
        self.assertIn(self.app, lines.menu_id)
        self.assertTrue(all(lines.mapped("visible")))
        self.assertFalse(self.user._home_menu_hidden_menu_ids())

    def test_preferences_form_toggle(self):
        form = Form(
            self.user.with_user(self.user), view="base.view_users_form_simple_modif"
        )
        index = form.home_menu_app_ids.ids.index(self._line(self.user, self.app).id)
        with form.home_menu_app_ids.edit(index) as line:
            line.visible = False
        form.save()
        self.assertEqual(self.user._home_menu_hidden_menu_ids(), [self.app.id])

    def test_hide_affects_only_me(self):
        self._hide(self.user, self.app)
        self.assertEqual(self.user._home_menu_hidden_menu_ids(), [self.app.id])
        self.assertFalse(self.colleague._home_menu_hidden_menu_ids())

    def test_session_info_carries_hidden_set(self):
        self._hide(self.user, self.app)
        hidden = self.env["ir.http"].with_user(self.user)._home_menu_session_info()
        self.assertEqual(hidden, {"home_menu_hidden_menu_ids": [self.app.id]})

    def test_access_unchanged(self):
        Menu = self.env["ir.ui.menu"].with_user(self.user)
        groups_before = self.user.groups_id
        before = Menu.load_menus(False)
        self._hide(self.user, self.app)
        self.env.registry.clear_cache()
        self.assertEqual(Menu.load_menus(False), before)
        self.assertEqual(self.user.groups_id, groups_before)

    def test_show_all(self):
        self._hide(self.user, self.app)
        other = (self.user.home_menu_app_ids.menu_id - self.app)[:1]
        if other:
            self._hide(self.user, other)
        self.user.with_user(self.user).action_home_menu_show_all()
        self.assertFalse(self.user._home_menu_hidden_menu_ids())

    def test_gained_app_shown_by_default(self):
        self.assertNotIn(self.secret_app, self.user.home_menu_app_ids.menu_id)
        self.user.write({"groups_id": [Command.link(self.secret_group.id)]})
        line = self._line(self.user, self.secret_app)
        self.assertTrue(line)
        self.assertTrue(line.visible)

    def test_lost_app_leaves_the_list(self):
        self.user.write({"groups_id": [Command.link(self.secret_group.id)]})
        self._hide(self.user, self.secret_app)
        self.user.write({"groups_id": [Command.unlink(self.secret_group.id)]})
        self.assertNotIn(self.secret_app, self.user.home_menu_app_ids.menu_id)
        self.assertIn(self.app, self.user.home_menu_app_ids.menu_id)
        self.assertFalse(self.user._home_menu_hidden_menu_ids())
        # Regained later, it comes back shown.
        self.user.write({"groups_id": [Command.link(self.secret_group.id)]})
        self.assertTrue(self._line(self.user, self.secret_app).visible)

    def test_deleted_menu_ignored(self):
        self._hide(self.user, self.app)
        self.app.child_id.unlink()
        self.app.unlink()
        self.assertFalse(self.user._home_menu_hidden_menu_ids())
        self.user._home_menu_sync_apps()

    @mute_logger("odoo.addons.base.models.ir_rule", "odoo.models")
    def test_cannot_reach_others_entries_through_own_record(self):
        theirs = self._line(self.colleague, self.app)
        own = self._line(self.user, self.app)
        forged = [
            [Command.update(theirs.id, {"visible": False})],
            [Command.update(own.id, {"user_id": self.colleague.id})],
            [Command.create({"menu_id": self.app.id})],
            [Command.unlink(own.id)],
        ]
        for commands in forged:
            with self.subTest(commands=commands), self.assertRaises(AccessError):
                self.user.with_user(self.user).write({"home_menu_app_ids": commands})
        self.assertTrue(theirs.visible)
        self.assertEqual(own.user_id, self.user)
