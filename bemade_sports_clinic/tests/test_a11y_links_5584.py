"""Toolkit #5584 (fitcrew #1793 audit, K1/K2) — the clinic follows the kit's
accessibility conventions. Synthetic fixtures only.

Acceptance criteria covered here:

* UC-A1 No ``aria-pressed`` on a link in any clinic app template: the chip
  and segmented LINKS mark their state with ``aria-current``; buttons keep
  ``aria-pressed``.
* UC-A2 « Pas d'accès » (sc_no_access, on the kit's frontend layout) has one
  ``<main>``, the kit's skip link's target ``#pk_content``.
"""
import glob
import os

from lxml import html as lxml_html

from odoo.modules.module import get_module_path
from odoo.tests import tagged

from odoo.addons.bemade_sports_clinic.tests.test_app_shell_switch_1538 import AppShellCommon

ADDONS = ('bemade_sports_clinic', 'bemade_sports_clinic_bookings')


@tagged('post_install', '-at_install')
class TestA11yLinks5584(AppShellCommon):

    def test_no_aria_pressed_on_links(self):
        hits = []
        for addon in ADDONS:
            root = get_module_path(addon)
            if not root:
                continue
            for path in sorted(glob.glob(os.path.join(root, 'views', '*.xml'))
                               + glob.glob(os.path.join(root, 'static', 'src', 'js', '*.xml'))):
                with open(path, 'rb') as handle:
                    tree = lxml_html.fromstring(handle.read())
                for node in tree.iter('a'):
                    if any('aria-pressed' in attr for attr in node.attrib):
                        hits.append('%s:%s' % (os.path.relpath(path, root), node.sourceline))
        self.assertEqual(hits, [])

    def test_no_access_page_one_main_and_skip_target(self):
        self._login_plain()
        resp = self.url_open('/my/teams', allow_redirects=False)
        self.assertEqual(resp.status_code, 403)
        tree = lxml_html.fromstring(resp.text)
        self.assertTrue(tree.xpath('//*[@data-sc-no-access-page]'))
        self.assertEqual(tree.xpath('//main/@id'), ['pk_content'])
        self.assertEqual(tree.xpath('//a[contains(@class, "o_pk_skip_link")]/@href'), ['#pk_content'])
