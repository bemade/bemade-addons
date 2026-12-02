# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5585 (experiment): the slim shell, the phone performance floor.

A kit app page no longer carries the website / portal frontend: its layout
is ``bemade_portal_kit.pk_slim_layout`` (on ``web.layout``, NOT a copy of
``web.frontend_layout``, which ``website`` and ``portal`` extend in place)
and its assets are the kit's own bundles.

* UC-S1 A page on ``pk_app_layout`` (the kit's style guide) is drawn on the
  slim layout: no ``web.assets_frontend`` (CSS or JS) at all, only
  ``bemade_portal_kit.assets_shell`` (render-blocking CSS, lazy JS: loaded
  after « load ») and ``bemade_portal_kit.assets_shell_minimal``
  (deferred); no
  Google Fonts (``fonts.googleapis`` / ``fonts.gstatic``), no website
  translations route, no staff frontend→backend bar; ONE viewport meta (the
  app's, ``viewport-fit=cover``); the kit's skip link is the body's first
  element; the session info names the kit's translations route; the
  favicon is the website's when there is one (brand ``favicon``).
* UC-S2 The shell's compiled CSS imports no web font (no ``@import`` of an
  off-site URL) and holds both Bootstrap (the consumers' classes) and the
  kit's styles.
* UC-S3 The shell's JS bundle holds the module loader (minimal bundle),
  OWL, the public interactions and the kit's scripts; NOT jQuery, the
  legacy public widgets, Bootstrap's JS, nor any website / portal script.
* UC-S4 ``/my/app/translations`` serves the shell's modules only (``web``,
  the kit, and each installed module that registers files in the shell
  bundle), with the kit's French, and the core's hash protocol (the same
  hash back: no terms).
* UC-S5 ``ir.http._pk_shell_translation_modules()`` lists those modules,
  never ``website``.
Synthetic users and content only.
"""
import json
import re

from lxml import html as lxml_html

from odoo.fields import Command
from odoo.modules.module import get_manifest
from odoo.tests import HttpCase, tagged

KIT = 'bemade_portal_kit'
SESSION_RE = re.compile(r'odoo\.__session_info__\s*=\s*(\{.*?\});\s*\n', re.S)


@tagged('post_install', '-at_install')
class TestPkSlimShell(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'PK Slim Staff', 'login': 'pk_slim_staff', 'password': 'pk_slim_staff_pw',
            'group_ids': [Command.set([cls.env.ref('base.group_user').id])],
        })

    def _page(self):
        self.authenticate('pk_slim_staff', 'pk_slim_staff_pw')
        resp = self.url_open('/pk/styleguide')
        self.assertEqual(resp.status_code, 200)
        return resp.text, lxml_html.document_fromstring(resp.text)

    # ------------------------------------------------------------- UC-S1
    def test_slim_layout_head_and_body(self):
        text, tree = self._page()
        self.assertTrue(tree.xpath('//div[contains(concat(" ", @class, " "), " o_pk_app ")]'))
        self.assertNotIn('web.assets_frontend', text)
        sheets = tree.xpath('//link[@rel="stylesheet"]/@href')
        self.assertTrue(sheets)
        self.assertTrue(all(f'{KIT}.assets_shell' in href for href in sheets), sheets)
        # The minimal bundle deferred; the shell's JS lazy (data-src: core's
        # lazy loader fetches it after « load »).
        minimal = tree.xpath('//script[contains(@src, "%s.assets_shell_minimal")]' % KIT)
        self.assertEqual(len(minimal), 1)
        self.assertIsNotNone(minimal[0].get('defer'))
        lazy = [src for src in tree.xpath('//script/@data-src') if re.search(rf'{KIT}\.assets_shell(\.min)?\.js', src)]
        self.assertEqual(len(lazy), 1)
        self.assertFalse([src for src in tree.xpath('//script/@src')
                          if re.search(rf'{KIT}\.assets_shell(\.min)?\.js', src)])
        for marker in ('fonts.googleapis', 'fonts.gstatic', '/website/translations', 'o_frontend_to_backend_nav'):
            self.assertNotIn(marker, text)
        viewports = tree.xpath('//meta[@name="viewport"]/@content')
        self.assertEqual(len(viewports), 1)
        self.assertIn('viewport-fit=cover', viewports[0])
        first = tree.xpath('//body/*[1]')[0]
        self.assertIn('o_pk_skip_link', first.get('class'))
        # The site's favicon (website's layout set it; web.layout's default
        # is Odoo's).
        icons = tree.xpath('//link[@rel="shortcut icon"]/@href')
        self.assertEqual(len(icons), 1)
        if 'website' in self.env:
            website = self.env['website'].get_current_website()
            self.assertEqual(icons[0], website.image_url(website, 'favicon'))
        info = json.loads(SESSION_RE.search(text).group(1))
        self.assertEqual(info['translationURL'], '/my/app/translations')
        self.assertTrue(info['uid'])

    # ------------------------------------------------------------- UC-S2
    def test_shell_css_imports_no_web_font(self):
        _text, tree = self._page()
        href = tree.xpath('//link[@rel="stylesheet"]/@href')[0]
        css = self.url_open(href)
        self.assertEqual(css.status_code, 200)
        self.assertNotIn('fonts.googleapis', css.text)
        self.assertFalse(re.search(r'@import\s+url\(\s*["\']?https?:', css.text))
        self.assertIn('.o_pk_app', css.text)
        self.assertRegex(css.text, r'\.btn\s*\{')

    # ------------------------------------------------------------- UC-S3
    def _paths(self, bundle):
        return [entry[0].lstrip('/') for entry in self.env['ir.asset']._get_asset_paths(bundle, {})]

    def test_shell_js_bundles(self):
        minimal = self._paths(f'{KIT}.assets_shell_minimal')
        self.assertIn('web/static/src/module_loader.js', minimal)
        self.assertIn('web/static/src/session.js', minimal)
        self.assertIn('web/static/src/legacy/js/public/lazyloader.js', minimal)
        self.assertIn(f'{KIT}/static/src/js/pk_back_stale.js', minimal)
        shell = self._paths(f'{KIT}.assets_shell')
        for path in ('web/static/lib/owl/owl.js', 'web/static/src/public/interaction_service.js',
                     f'{KIT}/static/src/js/pk_shell.js', f'{KIT}/static/src/shell/pk_shell_root.js'):
            self.assertIn(path, shell)
        self.assertFalse(set(minimal) & set(shell), 'a file in both bundles runs twice')
        for path in shell + minimal:
            self.assertNotIn('/lib/jquery/', path)
            self.assertNotIn('public_widget', path)
            self.assertNotIn('public_root', path)
            self.assertNotIn('bootstrap/js/', path)
            # Their SCSS variables (the helpers every frontend bundle starts
            # with) emit no rule; their scripts and stylesheets stay out.
            if path.endswith(('.js', '.xml')) or path.endswith('website.scss'):
                self.assertFalse(path.startswith(('website/', 'portal/', 'website_')), path)

    # ------------------------------------------------------------- UC-S4
    def test_translations_route(self):
        self.env['res.lang']._activate_lang('fr_CA')
        self.env['ir.module.module']._load_module_terms([KIT], ['fr_CA'], overwrite=True)
        resp = self.url_open('/my/app/translations?lang=fr_CA')
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        expected = set(self.env['ir.http']._pk_shell_translation_modules())
        self.assertLessEqual(set(body['modules']), expected)
        self.assertNotIn('website', body['modules'])
        terms = {m['id']: m['string'] for m in body['modules'][KIT]['messages']}
        self.assertEqual(terms.get('You are offline.'), 'Vous êtes hors ligne.')
        again = self.url_open('/my/app/translations?lang=fr_CA&hash=%s' % body['hash']).json()
        self.assertEqual(again['hash'], body['hash'])
        self.assertNotIn('modules', again)

    # ------------------------------------------------------------- UC-S5
    def test_translation_modules(self):
        mods = self.env['ir.http']._pk_shell_translation_modules()
        self.assertIn('web', mods)
        self.assertIn(KIT, mods)
        self.assertNotIn('website', mods)
        installed = self.env.registry._init_modules
        for module in installed:
            assets = (get_manifest(module) or {}).get('assets') or {}
            if f'{KIT}.assets_shell' in assets:
                self.assertIn(module, mods)
