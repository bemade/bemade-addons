"""Task 1231 (owner UAT 2026-12-22) — the « Portal access » card follows a
contact save at once, without a reload. Synthetic fixtures only.

Acceptance criteria:

* UC-R1 A contact save (the save-as-you-go app shell, ``/my/app/save``)
  answers the player page's « Portal access » card and the « Send the form »
  card (#1836 recipients) in its ``refresh`` patterns, and the player page
  carries both as read fragments (``data-pk-fragment``).
* UC-R2 The fresh fragment follows the relationship: a mother contact set to
  « Other » leaves the card; set back to « Mother », it is listed again.
* UC-R3 In a browser (phone width, static/tests/tours/
  sc_family_portal_refresh_1231_tours.js): « Other » removes the row and the
  form recipient at once, « Mother » brings them back, and an « Other »
  contact turned « Legal guardian » appears — no reload.
"""
from odoo import fields
from odoo.tests import tagged

from odoo.addons.bemade_portal_kit.tools.fragments import PK_FRAGMENTS_HEADER

from .family_common_1231 import Family1231Common


class FamilyPortalRefreshCommon(Family1231Common):

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.enabled', 'True')

    def _kid_url(self):
        return '/my/player?player_id=%s&tab=info' % self.kid.id


@tagged('post_install', '-at_install', 'bsc_1231')
class TestFamilyPortalRefresh1231(FamilyPortalRefreshCommon):

    def _save(self, record, field, value):
        record.invalidate_recordset()
        return self.url_open('/my/app/save/%s/%s' % (record._name, record.id), data={
            'field': field, 'value': value,
            'write_date': fields.Datetime.to_string(record.sudo().write_date),
            'csrf_token': self._csrf(),
        }, allow_redirects=False)

    def _fragment(self, key):
        resp = self.url_open(self._kid_url(), headers={PK_FRAGMENTS_HEADER: key})
        self.assertEqual(resp.status_code, 200, resp.text)
        return resp.json()['fragments'].get(key) or ''

    # -- UC-R1 -----------------------------------------------------------
    def test_contact_save_refreshes_the_cards(self):
        self._login_tp()
        portal_key = 'sports.patient:%s:family-portal' % self.kid.id
        links_key = 'sports.patient:%s:consent-links' % self.kid.id
        html = self.url_open(self._kid_url()).text
        self.assertIn('data-pk-fragment="%s"' % portal_key, html)
        self.assertIn('data-pk-fragment="%s"' % links_key, html)
        resp = self._save(self.kid_mother, 'contact_type', 'other')
        self.assertEqual(resp.status_code, 200, resp.text)
        refresh = resp.json().get('refresh') or []
        self.assertIn(portal_key, refresh)
        self.assertIn(links_key, refresh)

    # -- UC-R2 -----------------------------------------------------------
    def test_fragment_follows_the_relationship(self):
        self._login_tp()
        portal_key = 'sports.patient:%s:family-portal' % self.kid.id
        links_key = 'sports.patient:%s:consent-links' % self.kid.id
        candidate = 'data-sc-family-candidate="contact_%s"' % self.kid_mother.id
        option = 'value="contact_%s"' % self.kid_mother.id
        self.assertIn(candidate, self._fragment(portal_key))
        self.assertIn(option, self._fragment(links_key))
        self.assertEqual(self._save(self.kid_mother, 'contact_type', 'other').status_code, 200)
        self.assertNotIn(candidate, self._fragment(portal_key))
        self.assertNotIn(option, self._fragment(links_key))
        self.assertEqual(self._save(self.kid_mother, 'contact_type', 'mother').status_code, 200)
        self.assertIn(candidate, self._fragment(portal_key))
        self.assertIn(option, self._fragment(links_key))


class FamilyPortalRefreshTours:

    def test_relationship_refresh(self):
        self.start_tour(self._kid_url(), 'sc_1231_family_portal_refresh', login='pc.tp@example.com')
        self.kid_mother.invalidate_recordset()
        self.kid_other.invalidate_recordset()
        self.assertEqual(self.kid_mother.contact_type, 'mother')
        self.assertEqual(self.kid_other.contact_type, 'guardian')


@tagged('post_install', '-at_install', 'bsc_1231')
class TestFamilyPortalRefreshToursPhone1231(FamilyPortalRefreshTours, FamilyPortalRefreshCommon):
    allow_inherited_tests_method = True
    browser_size = '390x844'
