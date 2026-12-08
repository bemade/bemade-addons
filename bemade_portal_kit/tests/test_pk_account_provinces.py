# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5734 (kit 1.28): Canada's provinces in French on « My account ».

* UC-PA1 « My account » for an fr_CA app user with a New Brunswick address
  shows « Nouveau-Brunswick » in the region line, and the province select
  lists the French names (Odoo's order, by code), the user's selected.
* UC-PA2 The core's ``/my/address/country_info/<Canada>`` (the list the
  core reloads after a change of country) answers French names to that
  user, English to an en_US user.
* UC-PA3 In a real browser at phone width (tour ``pk_account_provinces_5734``):
  the region line and province list in French; the country changed to the
  United States then back to Canada, the reloaded list is French.
Synthetic users only.
"""
from lxml import html as lxml_html

from odoo.tests import HttpCase, new_test_user, tagged

from .common import pk_frontend_langs, pk_kit_shell

ROLES = {'member': {'groups': ('base.group_portal',)}}


@tagged('post_install', '-at_install')
class TestPkAccountProvinces(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # en_US the frontend default (a consumer's site may default to French),
        # fr_CA one of the website languages (website-aware render rule).
        pk_frontend_langs(cls.env, 'en_US', ('fr_CA',))
        cls.env['ir.module.module'].search(
            [('name', '=', 'bemade_country_state_translate')],
        )._update_translations(['fr_CA'])
        cls.canada = cls.env.ref('base.ca')
        cls.nb = cls.env.ref('base.state_ca_nb')
        cls.fr_user = new_test_user(cls.env, login='pk_5734_fr', groups='base.group_portal', lang='fr_CA')
        cls.en_user = new_test_user(cls.env, login='pk_5734_en', groups='base.group_portal', lang='en_US')
        for user in (cls.fr_user, cls.en_user):
            user.partner_id.write({
                'email': '%s@example.com' % user.login,
                'street': '1 Synthetic Street',
                'city': 'Testville',
                'zip': 'E1A 0A1',
                'country_id': cls.canada.id,
                'state_id': cls.nb.id,
            })

    def setUp(self):
        super().setUp()
        shell = pk_kit_shell(self.env, roles=ROLES)
        shell.__enter__()
        self.addCleanup(shell.__exit__, None, None, None)

    def _login(self, user):
        self.authenticate(user.login, user.login)
        # The page language: the profile's (the language guard), and the
        # frontend cookie when ``website`` is installed.
        self.opener.cookies.set('frontend_lang', user.lang)

    # ------------------------------------------------------------- UC-PA1
    def test_account_page_in_french(self):
        self._login(self.fr_user)
        response = self.url_open('/my/account')
        self.assertEqual(response.status_code, 200)
        tree = lxml_html.document_fromstring(response.text)
        lines = [' '.join(span.text_content().split())
                 for span in tree.xpath('//address[hasclass("o_pk_account_address_lines")]/span')]
        self.assertIn('Nouveau-Brunswick, Canada', lines)
        options = tree.xpath('//select[@id="o_state_id"]/option[@value!=""]')
        labels = [option.text_content().strip() for option in options]
        self.assertIn('Nouveau-Brunswick', labels)
        self.assertIn('Île-du-Prince-Édouard', labels)
        self.assertIn('Terre-Neuve-et-Labrador', labels)
        self.assertNotIn('New Brunswick', labels)
        expected = self.canada.state_ids.sorted(lambda s: (s.code, s.id))
        self.assertEqual([int(option.get('value')) for option in options], expected.ids, "Odoo's order (by code)")
        selected = tree.xpath('//select[@id="o_state_id"]/option[@selected]')
        self.assertEqual([option.get('value') for option in selected], [str(self.nb.id)])

    def test_account_page_in_english(self):
        self._login(self.en_user)
        tree = lxml_html.document_fromstring(self.url_open('/my/account').text)
        labels = [option.text_content().strip()
                  for option in tree.xpath('//select[@id="o_state_id"]/option[@value!=""]')]
        self.assertIn('New Brunswick', labels)
        self.assertNotIn('Nouveau-Brunswick', labels)

    # ------------------------------------------------------------- UC-PA2
    def _country_info(self, user):
        self._login(user)
        result = self.make_jsonrpc_request(
            '/my/address/country_info/%s' % self.canada.id, {'address_type': 'billing'},
        )
        return {state_id: name for state_id, name, _code in result['states']}

    def test_country_info_reload_in_french(self):
        states = self._country_info(self.fr_user)
        self.assertEqual(states[self.nb.id], 'Nouveau-Brunswick')
        self.assertEqual(states[self.env.ref('base.state_ca_qc').id], 'Québec')
        states = self._country_info(self.en_user)
        self.assertEqual(states[self.nb.id], 'New Brunswick')

    # ------------------------------------------------------------- UC-PA3
    def test_tour_phone(self):
        self.browser_size = '390x844'
        self.touch_enabled = True
        self.start_tour('/my/account', 'pk_account_provinces_5734', login=self.fr_user.login)
