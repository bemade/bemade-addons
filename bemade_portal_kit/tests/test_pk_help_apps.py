# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5586: the help home per app — three synthetic apps in one database.

Acceptance criteria:

* UC-HA1 An app's ``help_home`` (``_pk_apps()``) is that app's help home:
  ``pk_help_home(app)`` answers it, and ``pk_help_for`` falls back to it
  for a page without an article; the user menu's « Help » and « More »'s
  « User guide » open it.
* UC-HA2 ``help_home: False``: the app has no help at all: no home, no
  « ? » (even on a page whose key has an article), no « Help » in the user
  menu, no « User guide » in « More ».
* UC-HA3 An app without the key reads the site-wide parameter
  (``bemade_portal_kit.help_home_url``), as before task 5586; so does
  ``pk_help_home()`` without an app for the default app.
Synthetic users, apps and URLs only.
"""
from lxml import html as lxml_html

from odoo.tests import HttpCase, new_test_user, tagged

from .common import pk_extra_roles, pk_frontend_langs, pk_hooks, pk_kit_shell

ROLES = {
    'n_member': {'groups': (), 'app': 'north'},
    's_member': {'groups': (), 'app': 'south'},
    'e_member': {'groups': (), 'app': 'east'},
}
HOLDERS = {'pk_ha_north': {'n_member'}, 'pk_ha_south': {'s_member'}, 'pk_ha_east': {'e_member'}}
APPS = {
    'north': {'sequence': 10, 'help_home': '/pk/north-help'},
    'south': {'sequence': 20, 'help_home': False},
    'east': {'sequence': 30},
}
SITE_HOME = '/pk/site-help'


@tagged('post_install', '-at_install')
class TestPkHelpApps(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        for login in HOLDERS:
            new_test_user(cls.env, login=login, groups='base.group_portal', lang='en_US')

    def setUp(self):
        super().setUp()
        for ctx in (pk_kit_shell(self.env, roles=ROLES),
                    pk_hooks(self.env, _pk_apps=lambda _orig: APPS),
                    pk_extra_roles(self.env, lambda user: frozenset(HOLDERS.get(user.login, ())))):
            ctx.__enter__()
            self.addCleanup(ctx.__exit__, None, None, None)
        self.params = self.env['ir.config_parameter'].sudo()
        self.params.set_param('bemade_portal_kit.default_app', False)
        self.params.set_param('bemade_portal_kit.help_home_url', SITE_HOME)
        self.Help = self.env['portal.kit.help']
        self.Help.with_context(active_test=False).search([]).unlink()
        # « More »'s help key is its page key (pk_kit_shell): an article for it.
        self.Help.create({'key': 'pk_app_more', 'url': '/pk/article-home'})
        self.Help.create({'key': 'pk_app_settings', 'url': '/pk/article-settings'})
        self.kit = self.env['portal.kit']

    # ------------------------------------------------------------ UC-HA1/2/3
    def test_help_home_per_app(self):
        self.assertEqual(self.kit.pk_help_home('north'), '/pk/north-help')
        self.assertEqual(self.kit.pk_help_home('south'), '')
        self.assertEqual(self.kit.pk_help_home('east'), SITE_HOME)
        # No app given: the current (default) app, north.
        self.assertEqual(self.kit.pk_help_home(), '/pk/north-help')
        self.params.set_param('bemade_portal_kit.default_app', 'east')
        self.assertEqual(self.kit.pk_help_home(), SITE_HOME)

    def test_help_for_per_app(self):
        north = self.Help.pk_help_for('nothing', app='north')
        self.assertEqual((north['url'], north['home']), ('/pk/north-help', '/pk/north-help'))
        self.assertEqual(self.Help.pk_help_for('pk_app_settings', app='north')['url'], '/pk/article-settings')
        south = self.Help.pk_help_for('pk_app_settings', app='south')
        self.assertEqual((south['url'], south['home'], south['map_json']), (False, False, '{}'))
        east = self.Help.pk_help_for('nothing', app='east')
        self.assertEqual((east['url'], east['home']), (SITE_HOME, SITE_HOME))
        self.assertEqual(self.Help.pk_help_links(app='south'), {'home': False, 'map': {}})

    def _more(self, login):
        self.authenticate(login, login)
        resp = self.url_open('/my/app/more')
        self.assertEqual(resp.status_code, 200, login)
        return lxml_html.document_fromstring(resp.text)

    def test_pages_draw_the_viewers_help(self):
        for login, home in (('pk_ha_north', '/pk/north-help'), ('pk_ha_east', SITE_HOME)):
            tree = self._more(login)
            self.assertEqual(tree.xpath('//a[@data-pk-help="1"]/@href'), ['/pk/article-home'], login)
            self.assertEqual(tree.xpath('//a[@data-pk-help="1"]/@data-pk-help-home'), [home], login)
            # The user menu's « Help » and « More »'s « User guide ».
            self.assertEqual(sorted(set(tree.xpath('//a[@data-pk-help-home-link="1"]/@href'))), [home], login)
            self.assertEqual(len(tree.xpath('//a[@data-pk-help-home-link="1"]')), 2, login)
        tree = self._more('pk_ha_south')
        self.assertFalse(tree.xpath('//a[@data-pk-help="1"]'), 'no « ? »')
        self.assertFalse(tree.xpath('//a[@data-pk-help-home-link="1"]'), 'no « Help », no « User guide »')
        self.assertFalse(tree.xpath('//*[@data-pk-section="more.guide"]'))
