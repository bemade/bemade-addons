"""Task 1816 — the consent engine: holder, dates, immutability, withdrawal.

Acceptance criteria:

* UC-1 Holder by age at the capture date: 13 years 364 days → parent or
  guardian (relationship required); 14 → the athlete. Any other holder is
  refused. No date of birth → no consent can be recorded.
* UC-2 ``consent_ok(code, on_date)`` is evaluated at the date asked: false
  before the capture, true after, false once the season is over.
* UC-3 Season: valid until the day before the organization's next renewal
  day (1 August by default); a capture within 60 days of it runs to the
  following one; the organization's own day is used.
* UC-4 ``parents`` is asked only from 14 to 17, and lapses on the 18th
  birthday.
* UC-5 A consent is immutable (write / delete refused); a correction is a
  new consent, which wins from its date.
* UC-6 A withdrawal applies at once (and only from its date), for one
  purpose or for all.
* UC-7 ``consent_state``: missing → valid / partial → to renew; the team
  counter counts the players to collect.
"""
from datetime import date, datetime

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .consent_common_1816 import Consent1816Common

ALL_GIVEN = {'care': 'given', 'coaches': 'given', 'parents': 'given', 'school': 'given'}


@tagged('post_install', '-at_install', 'bsc_1816')
class TestConsentRules1816(Consent1816Common):

    # -- UC-1 ---------------------------------------------------------------
    def test_holder_by_age(self):
        kid = self.env['sports.patient'].create({
            'first_name': 'Quorin', 'last_name': 'Vasp', 'date_of_birth': '2012-10-01',
            'team_ids': [(6, 0, [self.team_a.id])]})
        # 13 years 364 days on 2026-09-30.
        self.assertEqual(kid._sc_consent_holder_type(date(2026, 9, 30)), 'parent_guardian')
        self.assertEqual(kid._sc_consent_holder_type(date(2026, 10, 1)), 'athlete')
        with self.assertRaises(ValidationError):
            self._consent(kid, '2026-09-30 12:00:00', {'care': 'given'}, holder_type='athlete')
        with self.assertRaises(ValidationError):
            self._consent(kid, '2026-09-30 12:00:00', {'care': 'given'},
                          holder_relationship=False)
        rec = self._consent(kid, '2026-09-30 12:00:00', {'care': 'given'})
        self.assertEqual(rec.holder_type, 'parent_guardian')
        self.assertEqual(rec.age_at_capture, 13)
        with self.assertRaises(ValidationError):
            self._consent(kid, '2026-10-01 12:00:00', {'care': 'given'}, holder_type='parent_guardian')
        self.assertEqual(self._consent(kid, '2026-10-01 12:00:00', {'care': 'given'}).holder_type, 'athlete')

    def test_missing_dob_refused(self):
        nodob = self.env['sports.patient'].create({'first_name': 'Ulmo', 'last_name': 'Treck'})
        self.assertIsNone(nodob._sc_consent_holder_type())
        with self.assertRaises(ValidationError):
            self._consent(nodob, '2026-12-01 12:00:00', {'care': 'given'}, holder_type='athlete')

    # -- UC-2 / UC-3 --------------------------------------------------------
    def test_consent_ok_per_date_and_season(self):
        rec = self._consent(self.player, '2026-09-10 12:00:00', ALL_GIVEN)
        self.assertEqual(rec.valid_until, date(2027, 7, 31))
        self.assertFalse(self.player.consent_ok('care', date(2026, 9, 9)))
        self.assertTrue(self.player.consent_ok('care', date(2026, 9, 10)))
        self.assertTrue(self.player.consent_ok('care', date(2027, 7, 31)))
        self.assertFalse(self.player.consent_ok('care', date(2027, 8, 1)))
        self.assertEqual(self.player._sc_consent_status('care', date(2027, 8, 1)), 'expired')

    def test_renewal_window_and_org_day(self):
        # 47 days before 1 August: runs to the following season.
        rec = self._consent(self.player, '2026-06-15 12:00:00', {'care': 'given'})
        self.assertEqual(rec.valid_until, date(2027, 7, 31))
        # 61 days before: this season only.
        rec = self._consent(self.player, '2026-06-01 12:00:00', {'care': 'given'})
        self.assertEqual(rec.valid_until, date(2026, 7, 31))
        self.org.write({'consent_renewal_month': 9, 'consent_renewal_day': 1})
        rec = self._consent(self.player, '2026-10-01 12:00:00', {'care': 'given'})
        self.assertEqual(rec.valid_until, date(2027, 8, 31))
        with self.assertRaises(ValidationError):
            self.org.write({'consent_renewal_month': 13})

    # -- UC-4 ---------------------------------------------------------------
    def test_parents_purpose_ages(self):
        asked = self.player._sc_consent_purposes_asked(self.version, date(2026, 12, 14))
        self.assertIn('parents', asked.mapped('code'))
        young = self.env['sports.patient'].create({
            'first_name': 'Brisk', 'last_name': 'Omel', 'date_of_birth': '2015-01-01'})
        self.assertNotIn('parents', young._sc_consent_purposes_asked(self.version, date(2026, 12, 14)).mapped('code'))
        with self.assertRaises(ValidationError):
            self._consent(young, '2026-12-01 12:00:00', {'care': 'given', 'parents': 'given'})
        # 17 at capture; the purpose lapses on the 18th birthday.
        older = self.env['sports.patient'].create({
            'first_name': 'Tavik', 'last_name': 'Rune', 'date_of_birth': '2009-01-20',
            'team_ids': [(6, 0, [self.team_a.id])]})
        self._consent(older, '2026-12-01 12:00:00', {'care': 'given', 'parents': 'given'})
        self.assertTrue(older.consent_ok('parents', date(2027, 1, 19)))
        self.assertFalse(older.consent_ok('parents', date(2027, 1, 20)))
        self.assertTrue(older.consent_ok('care', date(2027, 1, 20)))

    # -- UC-5 ---------------------------------------------------------------
    @mute_logger('odoo.sql_db')
    def test_immutable_and_correction(self):
        rec = self._consent(self.player, '2026-09-10 12:00:00', ALL_GIVEN)
        Record = self.env['sports.consent.record'].with_user(self.tp)
        with self.assertRaises(UserError):
            Record.browse(rec.id).write({'holder_name': 'Other'})
        with self.assertRaises(UserError):
            rec.line_ids[:1].with_user(self.tp).write({'decision': 'refused'})
        with self.assertRaises(UserError):
            Record.browse(rec.id).unlink()
        self._consent(self.player, '2026-10-01 12:00:00', dict(ALL_GIVEN, coaches='refused'))
        self.assertTrue(self.player.consent_ok('coaches', date(2026, 9, 20)))
        self.assertEqual(self.player._sc_consent_status('coaches', date(2026, 10, 2)), 'refused')

    # -- UC-6 ---------------------------------------------------------------
    def test_withdrawal(self):
        rec = self._consent(self.player, '2026-09-10 12:00:00', ALL_GIVEN)
        Withdrawal = self.env['sports.consent.withdrawal']
        Withdrawal.with_user(self.tp).create({
            'record_id': rec.id, 'purpose_id': self.purposes['school'].id,
            'date': datetime(2026, 11, 1, 12)})
        self.assertTrue(self.player.consent_ok('school', date(2026, 10, 31)))
        self.assertEqual(self.player._sc_consent_status('school', date(2026, 11, 1)), 'withdrawn')
        self.assertTrue(self.player.consent_ok('care', date(2026, 11, 1)))
        Withdrawal.create({'record_id': rec.id, 'date': datetime(2026, 11, 5, 12)})
        self.assertFalse(self.player.consent_ok('care', date(2026, 11, 5)))
        with self.assertRaises(UserError):
            rec.withdrawal_ids[:1].write({'note': 'x'})

    # -- UC-7 ---------------------------------------------------------------
    def test_state_and_team_counter(self):
        today = date.today()
        self.assertEqual(self.player._sc_consent_state_on(today), 'missing')
        before = self.team_a._sc_consent_to_collect_count()
        self.assertGreaterEqual(before, 1)
        self._consent(self.player, datetime.now(), dict(ALL_GIVEN, school='refused'))
        self.assertEqual(self.player._sc_consent_state_on(today), 'partial')
        self.assertEqual(self.team_a._sc_consent_to_collect_count(), before - 1)
        self._consent(self.player, datetime.now(), ALL_GIVEN)
        self.assertEqual(self.player.with_user(self.tp).consent_state, 'valid')
        self.assertEqual(self.player._sc_consent_state_on(date(today.year + 3, 1, 1)), 'to_renew')
