"""Task 1231 — roles and the parent visibility rule (#1821).

Acceptance criteria:

* UC-A1 A player account holds the roles ``player`` + ``client`` and lands in
  the client app (``fitcrew_client``); a parent account ``parent`` +
  ``client``. Neither gets a staff-app entry; both get « Consents ».
* UC-A2 Under 14 a parent sees the child; 14–17 only while the athlete's
  ``parents`` consent is given (at once when it is recorded / withdrawn);
  18 and over never.
* UC-A3 The rule follows birthdays: the daily cron moves the access on the
  14th / 18th birthday (``sc_parent_access_on``).
* UC-A4 A player account sees only its own file; a parent of two children
  (siblings on two teams) sees both.
"""
from dateutil.relativedelta import relativedelta

from odoo.tests import tagged

from odoo.addons.bemade_sports_clinic.models.sc_app_nav import SC_APP, SC_CLIENT_APP
from odoo.addons.bemade_sports_clinic.models.sc_family import sc_parent_access_on

from .family_common_1231 import Family1231Common


@tagged('post_install', '-at_install', 'bsc_1231')
class TestFamilyAccess1231(Family1231Common):

    # -- UC-A1 -----------------------------------------------------------
    def test_roles_and_app(self):
        player = self._player_account(self.player, 'fm.player@example.com')
        parent = self._parent_account(self.kid_mother | self.sib_mother, 'cn.mother@example.com')
        kit = self.env['portal.kit']
        self.assertEqual(player._sc_app_roles(), frozenset({'player', 'client'}))
        self.assertEqual(parent._sc_app_roles(), frozenset({'parent', 'client'}))
        self.assertEqual(kit._pk_app(player), SC_CLIENT_APP)
        self.assertEqual(kit._pk_app(parent), SC_CLIENT_APP)
        tabs = [e['key'] for e in kit.pk_visible_nav(player._sc_app_roles(), 'tab', {}, app=SC_CLIENT_APP)]
        self.assertIn('family_consents', tabs)
        self.assertIn('home', tabs)
        staff_tabs = [e['key'] for e in kit.pk_visible_nav(player._sc_app_roles(), 'tab', {}, app=SC_APP)]
        self.assertEqual(staff_tabs, [])
        # A plain client has no « Consents ».
        plain_tabs = [e['key'] for e in kit.pk_visible_nav(self.plain._sc_app_roles(), 'tab', {}, app=SC_CLIENT_APP)]
        self.assertNotIn('family_consents', plain_tabs)

    # -- UC-A2 -----------------------------------------------------------
    def test_parent_rule_by_age_and_consent(self):
        self.assertTrue(self.kid_mother.sc_parent_access)          # 10
        self.assertFalse(self.teen_mother.sc_parent_access)        # 15, no consent
        self.assertFalse(self.adult_father.sc_parent_access)       # 18
        record = self._consent_parents(self.teen, 'given')
        self.assertTrue(self.teen_mother.sc_parent_access)         # at once
        self.env['sports.consent.withdrawal'].create({
            'record_id': record.id, 'purpose_id': self.purposes['parents'].id})
        self.assertFalse(self.teen_mother.sc_parent_access)        # at once
        self._consent_parents(self.teen, 'refused')
        self.assertFalse(self.teen_mother.sc_parent_access)

    def test_parent_account_sees_by_rule(self):
        parent = self._parent_account(self.teen_mother, 'fm.teenmother@example.com')
        self.assertFalse(parent._sc_family_player_ids())
        self._consent_parents(self.teen, 'given')
        self.assertEqual(parent._sc_family_player_ids(), self.teen)

    # -- UC-A3 -----------------------------------------------------------
    def test_rule_dates(self):
        dob = self.today - relativedelta(years=14)
        self.assertTrue(sc_parent_access_on(dob, self.today - relativedelta(days=1), False))
        self.assertFalse(sc_parent_access_on(dob, self.today, False))
        self.assertTrue(sc_parent_access_on(dob, self.today, True))
        dob18 = self.today - relativedelta(years=18)
        self.assertTrue(sc_parent_access_on(dob18, self.today - relativedelta(days=1), True))
        self.assertFalse(sc_parent_access_on(dob18, self.today, True))
        self.assertFalse(sc_parent_access_on(False, self.today, True))

    def test_cron_follows_birthday(self):
        self.assertTrue(self.kid_mother.sc_parent_access)
        # Kid Three turns 14 « tomorrow »: the cron run on that day removes it.
        self.kid.date_of_birth = self.today - relativedelta(years=14) + relativedelta(days=1)
        self.assertTrue(self.kid_mother.sc_parent_access)
        self.kid_mother._sc_refresh_parent_access(self.today + relativedelta(days=1))
        self.assertFalse(self.kid_mother.sc_parent_access)
        self.env['sports.patient.contact']._cron_sc_family_access()
        self.assertTrue(self.kid_mother.sc_parent_access)

    def test_dob_change_recomputes(self):
        self.kid.date_of_birth = self.today - relativedelta(years=19)
        self.assertFalse(self.kid_mother.sc_parent_access)

    # -- UC-A4 -----------------------------------------------------------
    def test_identity_scope(self):
        player = self._player_account(self.player, 'fm.player@example.com')
        parent = self._parent_account(self.kid_mother | self.sib_mother, 'cn.mother@example.com')
        self.assertEqual(player._sc_family_player_ids(), self.player)
        self.assertEqual(set(parent._sc_family_player_ids().ids), {self.kid.id, self.sib.id})
        self.assertEqual(parent._sc_family_relation(self.kid), 'parent')
        self.assertFalse(parent._sc_family_relation(self.player))
        self.assertFalse(player._sc_family_relation(self.kid))
