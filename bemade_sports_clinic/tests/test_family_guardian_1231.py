"""Task 1231 (owner review 2026-12-19) — the « guardian » contact type.

Acceptance criteria:

* UC-G1 ``sports.patient.contact.contact_type`` offers « Legal guardian »
  (``guardian``).
* UC-G2 #1836: a guardian contact of an athlete under 14 receives the
  personal consent link like a mother / father (recipient list and bulk
  send); an « other » contact never does.
* UC-G3 #1231: a guardian contact gets ``sc_parent_access`` by the age
  rule, is a parent candidate of the « Portal access » card, may be invited
  and sees the child; an « other » contact never gets access, even linked
  to an account. Changing a contact's type recomputes its access.
* UC-G4 #1231 claim: a personal link sent to a guardian creates a parent
  account.
"""
from odoo import fields
from odoo.tests import tagged

from .family_common_1231 import Family1231Common


@tagged('post_install', '-at_install', 'bsc_1231')
class TestFamilyGuardian1231(Family1231Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.kid_guardian = cls.env['sports.patient.contact'].create({
            'patient_id': cls.kid.id, 'name': 'GD Guardian', 'contact_type': 'guardian',
            'email': 'gd.guardian@example.com'})

    # -- UC-G1 -----------------------------------------------------------
    def test_selection(self):
        field = self.env['sports.patient.contact']._fields['contact_type']
        self.assertEqual(dict(field._description_selection(self.env))['guardian'], 'Legal guardian')

    # -- UC-G2 -----------------------------------------------------------
    def test_link_recipients(self):
        keys = [key for key, _label, _email in self.env['sports.consent.link']._sc_recipients(self.kid)]
        self.assertIn('contact_%s' % self.kid_guardian.id, keys)
        self.assertIn('contact_%s' % self.kid_mother.id, keys)
        self.assertNotIn('contact_%s' % self.kid_other.id, keys)
        link, _token = self._personal_link(self.kid, 'contact_%s' % self.kid_guardian.id)
        self.assertEqual(link.contact_id, self.kid_guardian)

    def test_bulk_send_reaches_guardian(self):
        self.kid_mother.unlink()
        targets = dict((p, key) for p, key in self.team_a._sc_consent_bulk_targets())
        self.assertEqual(targets.get(self.kid), 'contact_%s' % self.kid_guardian.id)
        self.kid_guardian.contact_type = 'other'
        targets = dict((p, key) for p, key in self.team_a._sc_consent_bulk_targets())
        self.assertNotIn(self.kid, targets)

    # -- UC-G3 -----------------------------------------------------------
    def test_parent_access_and_invite(self):
        self.assertTrue(self.kid_guardian.sc_parent_access)
        self.assertFalse(self.kid_other.sc_parent_access)
        keys = [row['key'] for row in self.kid._sc_family_candidates() if row['kind'] == 'parent']
        self.assertIn('contact_%s' % self.kid_guardian.id, keys)
        self.assertNotIn('contact_%s' % self.kid_other.id, keys)
        user, _url = self.env['sc.family.portal']._sc_invite(
            self.kid, 'contact_%s' % self.kid_guardian.id, 'copy', self.tp)
        self.assertTrue(user.has_group('bemade_sports_clinic.group_portal_parent'))
        self.assertEqual(user._sc_family_player_ids(), self.kid)

    def test_other_never_gets_access(self):
        user, _url = self.env['sc.family.portal']._sc_invite(
            self.kid, 'contact_%s' % self.kid_guardian.id, 'copy', self.tp)
        self.kid_guardian.contact_type = 'other'
        self.assertFalse(self.kid_guardian.sc_parent_access)
        self.assertFalse(user._sc_family_player_ids())
        self.kid_guardian.contact_type = 'guardian'
        self.assertTrue(self.kid_guardian.sc_parent_access)
        self.assertEqual(user._sc_family_player_ids(), self.kid)

    # -- UC-G4 -----------------------------------------------------------
    def test_claim_target_guardian(self):
        link, _token = self._personal_link(self.kid, 'contact_%s' % self.kid_guardian.id)
        # The consent the guardian submitted through the link.
        record = self._consent(self.kid, fields.Datetime.now(), {'care': 'given'},
                               holder_type='parent_guardian', channel='individual_link')
        link.sudo().record_id = record
        kind, target = self.env['sc.family.portal']._sc_claim_target(link)
        self.assertEqual(kind, 'parent')
        self.assertEqual(target, self.kid_guardian)
