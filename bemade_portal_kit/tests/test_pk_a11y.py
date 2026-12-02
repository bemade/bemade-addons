# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5584: accessibility fixes in the kit's markup (axe / Lighthouse).

* UC-A1 (K1) No ``aria-pressed`` on a link: the page tabs carry
  ``aria-selected`` only, and the styles key the active page tab on
  ``[aria-selected="true"]`` and a segmented LINK on
  ``[aria-current="true"]`` (a segmented BUTTON keeps ``aria-pressed``).
  No kit template puts ``aria-pressed`` on an ``<a>``.
* UC-A2 (K2) One ``<main>`` per page, the content ``main#pk_content``
  (``tabindex="-1"``); the first element of the body is the kit's skip link
  (« Skip to content », visually hidden until focused) to ``#pk_content``,
  shown to every user; the portal's ``o_skip_to_content`` (to ``#wrap``) is
  gone.
* UC-A3 (K3) The accessible name starts with the visible text: the list
  header's « Add » (``aria-label`` « Add — <add_label> », ``title`` the
  full action; the bare « Add » when the action says just that) and the
  user menu (« <initials> — User menu »).
* UC-A4 (K4, K5) The compiled styles: the calendar's active button text and
  event text use the ``-fg`` tokens; the link-row title and the compact
  status-pill select are at least 24 px targets.
Synthetic values only.
"""
import re

from lxml import html as lxml_html

from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import file_open

from .common import pk_frontend_langs, pk_no_apps
from . import test_pk_components, test_pk_layout

KIT = 'bemade_portal_kit'


@tagged('post_install', '-at_install')
class TestPkA11y(TransactionCase):

    # (modules, not classes, imported: their tests run once)
    _render = test_pk_layout.TestPkLayout._render
    _render_component = test_pk_components.TestPkComponents._render

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        cls.env = cls.env(context=dict(cls.env.context, lang='en_US'))

    def setUp(self):
        super().setUp()
        no_apps = pk_no_apps(self.env)
        no_apps.__enter__()
        self.addCleanup(no_apps.__exit__, None, None, None)

    def _css(self):
        bundle = self.env['ir.qweb']._get_asset_bundle('bemade_portal_kit.assets_shell', js=False)
        self.assertFalse(bundle.css_errors, bundle.css_errors)
        return re.sub(r'\s+', ' ', bundle.css().raw.decode())

    # ------------------------------------------------------------- UC-A1
    def test_page_tabs_no_aria_pressed(self):
        tabs = [('one', 'One', '/pk/t?tab=one'), ('two', 'Two', '/pk/t?tab=two')]
        root = self._render_component('pk_page_tabs', {'tabs': tabs, 'active': 'two'})
        links = root.xpath('.//nav/a')
        self.assertEqual([a.get('aria-selected') for a in links], ['false', 'true'])
        self.assertEqual([a.get('aria-pressed') for a in links], [None, None])

    def test_no_aria_pressed_on_links_in_kit_templates(self):
        hits = []
        for name in ('pk_components', 'pk_layout', 'pk_styleguide', 'pk_app_pages'):
            with file_open(f'{KIT}/views/{name}.xml') as f:
                tree = lxml_html.fromstring(f.read().encode())
            for node in tree.iter('a'):
                if any('aria-pressed' in attr for attr in node.attrib):
                    hits.append(f'{name}.xml:{node.sourceline}')
        self.assertEqual(hits, [])

    def test_active_styles_key_on_selected_and_current(self):
        css = self._css()
        self.assertRegex(css, r'\.o_pk_page_tabs > a\[aria-selected="?true"?\]')
        self.assertRegex(css, r'\.o_pk_segmented > a\[aria-current="?true"?\]')
        self.assertRegex(css, r'\.o_pk_segmented > button\[aria-pressed="?true"?\]')
        self.assertNotRegex(css, r'\.o_pk_page_tabs > a\[aria-pressed')
        self.assertNotRegex(css, r'\.o_pk_segmented > a\[aria-pressed')

    # ------------------------------------------------------------- UC-A2
    def test_one_main_and_skip_link(self):
        tree = self._render()
        mains = tree.xpath('//main')
        self.assertEqual([m.get('id') for m in mains], ['pk_content'])
        self.assertEqual(mains[0].get('tabindex'), '-1')
        self.assertFalse(tree.xpath('//a[contains(@class, "o_skip_to_content")]'))
        skips = tree.xpath('//a[contains(concat(" ", @class, " "), " o_pk_skip_link ")]')
        self.assertEqual(len(skips), 1)
        skip = skips[0]
        self.assertEqual(skip.get('href'), '#pk_content')
        self.assertIn('visually-hidden-focusable', skip.get('class'))
        self.assertEqual(skip.text_content().strip(), 'Skip to content')
        # The first focusable element of the page.
        first = tree.xpath('//body//*[self::a[@href] or self::button or self::input[not(@type="hidden")]'
                           ' or self::select or self::textarea or self::summary][1]')
        self.assertIs(first[0], skip)

    def test_skip_link_for_internal_users_too(self):
        # The portal's link was hidden from internal users (groups).
        self.env = self.env(user=self.env.ref('base.user_admin'))
        tree = self._render()
        self.assertEqual(tree.xpath('//a[contains(@class, "o_pk_skip_link")]/@href'), ['#pk_content'])

    # ------------------------------------------------------------- UC-A3
    def test_list_header_name_starts_with_visible_text(self):
        for values, tag in (({'add_url': '/pk/t/new'}, 'a'), ({'add_sheet': 'pk_t_sheet'}, 'button'),
                            ({'add_panel': 'pk_t_panel'}, 'button')):
            root = self._render_component('pk_list_header', dict(values, add_label='Add an item'))
            add = root.xpath('.//*[contains(@class, "o_pk_list_add")]')[0]
            self.assertEqual(add.tag, tag)
            self.assertEqual(' '.join(add.text_content().split()), 'Add')
            self.assertEqual(add.get('aria-label'), 'Add — Add an item')
            self.assertEqual(add.get('title'), 'Add an item')
        # The action IS the visible word: no repeat.
        root = self._render_component('pk_list_header', {'add_label': 'Add', 'add_url': '/pk/t/new'})
        add = root.xpath('.//a[contains(@class, "o_pk_list_add")]')[0]
        self.assertIsNone(add.get('aria-label'))

    def test_user_menu_name_starts_with_initials(self):
        app = self._render({'pk_user_initials': 'TU'})
        toggle = app.xpath('//button[@data-pk-user-menu-toggle]')[0]
        self.assertEqual(toggle.get('aria-label'), 'TU — User menu')
        self.assertEqual(toggle.get('title'), 'User menu')
        self.assertEqual(toggle.xpath('.//span[@class="o_pk_avatar"]/text()'), ['TU'])
        toggle = self._render().xpath('//button[@data-pk-user-menu-toggle]')[0]
        self.assertEqual(toggle.get('aria-label'), 'User menu')

    # ------------------------------------------------------------- UC-A4
    def test_calendar_and_target_styles(self):
        css = self._css()
        cal = re.search(r'\.o_pk_app \.o_pk_calendar ?\{([^}]*)\}', css).group(1)
        self.assertIn('--fc-event-text-color: var(--pk-secondary-fg)', cal)
        active = re.search(r'\.o_pk_app \.o_pk_calendar \.fc-button-primary:not\(:disabled\)[^{,]*\.fc-button-active[^{]*\{([^}]*)\}',
                           css)
        self.assertTrue(active)
        self.assertIn('color: var(--pk-accent-fg)', active.group(1))
        row = re.search(r'\.o_pk_app \.o_pk_link_row_main ?\{([^}]*)\}', css).group(1)
        self.assertIn('padding-block: 4px', row)
        self.assertRegex(css, r'\.o_pk_link_row \.o_pk_link_row_main:empty ?\{[^}]*inset: 0')
        compact = re.search(r'\.o_pk_pill_select_compact \.o_pk_pill_select ?\{([^}]*)\}', css).group(1)
        self.assertIn('min-height: 24px', compact)
        skip = re.search(r'\.o_pk_skip_link:focus[^{]*\{([^}]*)\}', css)
        self.assertTrue(skip)
