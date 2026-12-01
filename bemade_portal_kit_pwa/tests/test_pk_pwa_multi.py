# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5586: several apps, one installed app — two synthetic apps
(« north », the staff app; « south », sharing north's installed app) and
« west » (its own installed app).

Acceptance criteria:

* UC-M1 ``pwa: {'share': 'north'}``: south's manifest URL, manifest id,
  start URL, name, icons and offline style are north's (one installed
  identity), without overriding any kit method; a south page links north's
  manifest.
* UC-M2 The registry refuses a ``share`` naming an unknown app, or an app
  that itself shares (no chains), with a clear error.
* UC-M3 The manifest's shortcuts follow the signed-in user: logged out, the
  requested app's; a north user, north's; a south user on the shared
  manifest URL, south's; a user without an app, the requested app's.
  A shortcut callable takes ``(kit)`` or ``(kit, user)``.
* UC-M4 A manifest fetched signed in is ``Cache-Control: private,
  no-cache``; logged out, ``no-cache`` (as before).
* UC-M5 The page's ``<link rel="manifest">`` carries
  ``crossorigin="use-credentials"`` (the browser sends the session cookie).
* UC-M6 The offline page's wording is app-neutral (the same page serves
  every app of the site).
Synthetic users and apps only.
"""
import json

from lxml import html as lxml_html

from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_extra_roles, pk_frontend_langs, pk_hooks

from .common import pk_pwa_shell

ROLES = {
    'n_member': {'groups': (), 'app': 'north'},
    's_member': {'groups': (), 'app': 'south'},
    'w_member': {'groups': (), 'app': 'west'},
}
HOLDERS = {'pk_m_north': {'n_member'}, 'pk_m_south': {'s_member'}, 'pk_m_west': {'w_member'},
           'pk_m_nobody': set()}
NORTH_SHORTCUTS = [{'name': 'North One', 'url': '/my/n1'}]
APPS = {
    'north': {'sequence': 10, 'brand': {'name': 'North Brand'}, 'pwa': {
        'start_url': '/my/north', 'manifest_id': '/my/north-app',
        'shortcuts': lambda kit: NORTH_SHORTCUTS,
        'offline_style': {'accent': '#aa0000'}}},
    'south': {'sequence': 20, 'brand': {'name': 'South Brand'}, 'pwa': {
        'share': 'north',
        'shortcuts': lambda kit, user: [{'name': 'South for %s' % user.login, 'url': '/my/s1'}]}},
    'west': {'sequence': 30, 'pwa': {
        'start_url': '/my/west', 'shortcuts': [{'name': 'West One', 'url': '/my/w1'}]}},
}


def _shell(case, apps=APPS):
    for ctx in (pk_pwa_shell(case.env, roles=ROLES),
                pk_hooks(case.env, _pk_apps=lambda _orig: apps),
                pk_extra_roles(case.env, lambda user: frozenset(HOLDERS.get(user.login, ())))):
        ctx.__enter__()
        case.addCleanup(ctx.__exit__, None, None, None)
    case.env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.default_app', False)


@tagged('post_install', '-at_install')
class TestPkPwaShareRegistry(TransactionCase):

    def setUp(self):
        super().setUp()
        _shell(self)
        self.kit = self.env['portal.kit']

    # ------------------------------------------------------------ UC-M1
    def test_share_gives_the_targets_identity(self):
        north, south = self.kit._pk_pwa('north'), self.kit._pk_pwa('south')
        for key in ('id', 'start_url', 'manifest_url', 'name', 'short_name', 'icons',
                    'background_color', 'theme_color'):
            self.assertEqual(south[key], north[key], key)
        self.assertEqual((south['id'], south['start_url'], south['manifest_url'], south['name']),
                         ('/my/north-app', '/my/north', '/my/app.webmanifest', 'North Brand'))
        self.assertEqual(south['app'], 'south', 'the app itself, for its own shortcuts')
        self.assertEqual(self.kit._pk_pwa_offline_style(south)['accent'], '#aa0000')
        self.assertEqual(self.kit._pk_pwa_manifest_url('south'), '/my/app.webmanifest')
        self.assertEqual(self.kit._pk_pwa_start_url('south'), '/my/north')
        self.assertEqual(self.kit._pk_pwa_manifest_id('south'), '/my/north-app')
        # West keeps its own.
        west = self.kit._pk_pwa('west')
        self.assertEqual((west['manifest_url'], west['start_url']), ('/my/app/west.webmanifest', '/my/west'))

    def test_share_of_a_non_default_app(self):
        self.env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.default_app', 'west')
        self.assertEqual(self.kit._pk_pwa('south')['manifest_url'], '/my/app/north.webmanifest')

    # ------------------------------------------------------------ UC-M2
    def test_share_errors(self):
        for apps, message in (
                (dict(APPS, south={'pwa': {'share': 'nowhere'}}), 'nowhere'),
                (dict(APPS, west={'pwa': {'share': 'south'}}), 'south'),
                (dict(APPS, south={'pwa': {'share': 'south'}}), 'south')):
            with pk_hooks(self.env, _pk_apps=lambda _orig, apps=apps: apps):
                with self.assertRaisesRegex(ValueError, message):
                    self.kit._pk_get_apps()

    def test_shortcut_callables(self):
        user = new_test_user(self.env, login='pk_m_unit', groups='base.group_portal')
        self.assertEqual(self.kit._pk_pwa_shortcuts('north'), NORTH_SHORTCUTS)
        self.assertEqual(self.kit._pk_pwa_shortcuts('south', user=user),
                         [{'name': 'South for pk_m_unit', 'url': '/my/s1'}])
        self.assertEqual(self.kit.with_user(user)._pk_pwa_shortcuts('south')[0]['name'], 'South for pk_m_unit')
        self.assertEqual(self.kit._pk_pwa_shortcuts('west'), [{'name': 'West One', 'url': '/my/w1'}])


@tagged('post_install', '-at_install')
class TestPkPwaMultiHttp(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        for login in HOLDERS:
            new_test_user(cls.env, login=login, groups='base.group_portal', lang='en_US')

    def setUp(self):
        super().setUp()
        _shell(self)

    def _manifest(self, url):
        resp = self.url_open(url, allow_redirects=False)
        self.assertEqual(resp.status_code, 200, url)
        return json.loads(resp.text), resp.headers.get('Cache-Control')

    # ------------------------------------------------------------ UC-M3/M4
    def test_shortcuts_follow_the_signed_in_user(self):
        manifest, cache = self._manifest('/my/app.webmanifest')
        self.assertEqual(manifest['shortcuts'], NORTH_SHORTCUTS)
        self.assertEqual(cache, 'no-cache')
        manifest, _cache = self._manifest('/my/app/west.webmanifest')
        self.assertEqual(manifest['shortcuts'], [{'name': 'West One', 'url': '/my/w1'}])

        self.authenticate('pk_m_north', 'pk_m_north')
        manifest, cache = self._manifest('/my/app.webmanifest')
        self.assertEqual(manifest['shortcuts'], NORTH_SHORTCUTS)
        self.assertEqual(cache, 'private, no-cache')

        self.authenticate('pk_m_south', 'pk_m_south')
        manifest, cache = self._manifest('/my/app.webmanifest')
        self.assertEqual((manifest['id'], manifest['start_url']), ('/my/north-app', '/my/north'),
                         'the shared identity')
        self.assertEqual(manifest['shortcuts'], [{'name': 'South for pk_m_south', 'url': '/my/s1'}])
        self.assertEqual(cache, 'private, no-cache')

        self.authenticate('pk_m_nobody', 'pk_m_nobody')
        manifest, cache = self._manifest('/my/app.webmanifest')
        self.assertEqual(manifest['shortcuts'], NORTH_SHORTCUTS, 'no app: the requested app')
        self.assertEqual(cache, 'private, no-cache')

    def test_no_shortcuts_key_for_a_user_without_any(self):
        apps = dict(APPS, south={'sequence': 20, 'pwa': {'share': 'north'}})
        with pk_hooks(self.env, _pk_apps=lambda _orig: apps):
            self.authenticate('pk_m_south', 'pk_m_south')
            manifest, _cache = self._manifest('/my/app.webmanifest')
            self.assertNotIn('shortcuts', manifest)

    # ------------------------------------------------------------ UC-M1/M5
    def test_head_links_the_shared_manifest_with_credentials(self):
        for login, href in (('pk_m_north', '/my/app.webmanifest'), ('pk_m_south', '/my/app.webmanifest'),
                            ('pk_m_west', '/my/app/west.webmanifest')):
            self.authenticate(login, login)
            resp = self.url_open('/my/app/more')
            self.assertEqual(resp.status_code, 200, login)
            tree = lxml_html.document_fromstring(resp.text)
            links = tree.xpath('//head/link[@rel="manifest"]')
            self.assertEqual([link.get('href') for link in links], [href], login)
            self.assertEqual(links[0].get('crossorigin'), 'use-credentials', login)

    # ------------------------------------------------------------ UC-M6
    def test_offline_page_is_app_neutral(self):
        tree = lxml_html.document_fromstring(self.url_open('/my/app/offline').text)
        main = ' '.join(tree.xpath('//main')[0].text_content().split())
        self.assertIn('You are offline', main)
        self.assertIn('Try again', main)
        for word in ('North', 'South', 'West', 'Brand'):
            self.assertNotIn(word, main)
