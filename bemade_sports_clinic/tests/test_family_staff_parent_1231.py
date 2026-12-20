"""Task 1231 (owner review 2026-12-19) — staff members who are parents.

Acceptance criteria:

* UC-SP1 A staff account (here a coach of team A) may be invited as the
  parent of a child (« Sib Six », 8, team B): the invitation adds the parent
  role, the account keeps its staff groups and stays in the STAFF app.
* UC-SP2 The staff app shows « My family » (nav) to an account holding a
  family role only; a staff member without one never sees it.
* UC-SP3 « My family » (``/my/family``) holds the family home (status,
  current step, to-dos, consents) of that account's children, with the
  child switcher; « Consents » opens in the staff app and the holder (a
  parent of an under-14) gives the consent there, self-served.
* UC-SP4 The family view never widens through the staff access: the coach
  still cannot read the child (another team) through the ORM, and the
  family pages carry no clinical content. The staff ORM access stays (the
  sports.* strip applies only to family-ONLY accounts).
* UC-SP5 Chat: the staff-parent keeps their staff contacts and gets the
  family contacts (the child's team therapists).
* UC-SP6 Revoking the parent role leaves the staff account active, with its
  staff groups.
* UC-SP7 A family-only account opening ``/my/family`` lands on its home.
"""
from odoo.tests import tagged

from odoo.addons.bemade_sports_clinic.models.sc_app_nav import SC_APP

from .consent_common_1816 import SIGNATURE
from .family_common_1231 import Family1231Common

COACH_GROUP = 'bemade_sports_clinic.group_portal_team_coach'
PARENT_GROUP = 'bemade_sports_clinic.group_portal_parent'


@tagged('post_install', '-at_install', 'bsc_1231')
class TestFamilyStaffParent1231(Family1231Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        # The coach of team A is Sib Six's mother (team B).
        cls.sib_mother.email = cls.coach.login
        portal = env.ref('base.group_portal').id
        tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
        cls.tp_b = env['res.users'].with_context(no_reset_password=True).create({
            'name': 'SP TP B', 'login': 'sp.tpb@example.com', 'password': 'sp-tpb-pw',
            'group_ids': [(6, 0, [portal, tp_g])]})
        env['sports.team.staff'].create({
            'team_id': cls.team_b.id, 'partner_id': cls.tp_b.partner_id.id, 'role': 'therapist'})
        cls.sib_injury = env['sports.patient.injury'].create({
            'patient_id': cls.sib.id, 'diagnosis': 'SP1231 sib synthetic diagnosis'})

    def setUp(self):
        super().setUp()
        self.env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.enabled', 'True')

    def _invite_coach(self):
        user, _url = self.env['sc.family.portal']._sc_invite(
            self.sib, 'contact_%s' % self.sib_mother.id, 'copy', self.tp)
        return user

    # -- UC-SP1 ----------------------------------------------------------
    def test_staff_invited_as_parent(self):
        user = self._invite_coach()
        self.assertEqual(user, self.coach)
        self.assertTrue(user.has_group(PARENT_GROUP))
        self.assertTrue(user.has_group(COACH_GROUP))
        self.assertEqual(self.sib_mother.partner_id, self.coach.partner_id)
        self.assertIn('parent', user._sc_app_roles())
        self.assertIn('coach', user._sc_app_roles())
        self.assertEqual(self.env['portal.kit']._pk_app(user), SC_APP)
        self.assertEqual(user._sc_family_player_ids(), self.sib)

    # -- UC-SP2 ----------------------------------------------------------
    def test_staff_nav_family_entry(self):
        kit = self.env['portal.kit']

        def keys(user):
            roles = user._sc_app_roles()
            return {e['key'] for placement in ('tab', 'rail', 'plus')
                    for e in kit.pk_visible_nav(roles, placement, {}, app=SC_APP)}
        self.assertNotIn('family', keys(self.coach))
        self._invite_coach()
        self.coach.invalidate_recordset()
        self.assertIn('family', keys(self.coach))

    # -- UC-SP3 ----------------------------------------------------------
    def test_family_pages_in_staff_app(self):
        self._invite_coach()
        self.authenticate(self.coach.login, 'pc-coach')
        html = self.url_open('/my/family').text
        self.assertIn('data-pk-section="family.status"', html)
        self.assertIn('data-pk-section="family.step"', html)
        self.assertIn('data-pk-section="family.todo"', html)
        self.assertIn('data-sc-action="family.consents"', html)
        self.assertIn('Sib', html)
        html = self.url_open('/my/family/consents?player=%s' % self.sib.id).text
        self.assertIn('data-pk-section="family.consents"', html)
        self.assertIn('data-sc-action="family.consent.give"', html)
        page = self.url_open('/my/family/consents/%s/give' % self.sib.id).text
        csrf = self._any_csrf('/my/family/consents?player=%s' % self.sib.id)
        version = self.env.ref('bemade_sports_clinic.consent_form_v1')
        data = {'csrf_token': csrf, 'version_id': version.id, 'signature': SIGNATURE,
                'holder_name': 'SP Coach Parent', 'holder_relationship': 'Mother', 'ajax': '1'}
        for purpose in self.sib._sc_consent_purposes_asked(version):
            data['purpose_%s' % purpose.id] = '1'
        self.assertIn('o_sc_consent', page)
        resp = self.url_open('/my/family/consents/%s/save' % self.sib.id, data=data)
        self.assertTrue(resp.json().get('ok'), resp.text[:300])
        record = self.env['sports.consent.record'].search([('patient_id', '=', self.sib.id)])
        self.assertEqual(record.channel, 'portal')
        self.assertEqual(record.recorded_by_id, self.coach)

    # -- UC-SP4 ----------------------------------------------------------
    def test_never_widens(self):
        self._invite_coach()
        Patient = self.env['sports.patient'].with_user(self.coach)
        self.assertFalse(Patient.search([('id', '=', self.sib.id)]))
        self.assertFalse(self.env['sports.patient.injury'].with_user(self.coach).search(
            [('id', '=', self.sib_injury.id)]))
        # The staff access stays.
        self.assertTrue(Patient.search([('id', '=', self.player.id)]))
        self.assertFalse(self.coach._sc_is_family_only())
        self.authenticate(self.coach.login, 'pc-coach')
        for url in ('/my/family', '/my/family/consents?player=%s' % self.sib.id):
            html = self.url_open(url).text
            self.assertNotIn('SP1231 sib synthetic diagnosis', html)
        # The staff player page of the child stays refused.
        resp = self.url_open('/my/player?player_id=%s' % self.sib.id)
        self.assertNotIn('SP1231 sib synthetic diagnosis', resp.text)

    # -- UC-SP5 ----------------------------------------------------------
    def test_chat_staff_and_family_contacts(self):
        kit = self.env['portal.kit']
        before = kit.with_user(self.coach).pk_chat_contacts(self.coach)
        self.assertIn(self.tp.partner_id, before)
        self.assertNotIn(self.tp_b.partner_id, before)
        self._invite_coach()
        after = kit.with_user(self.coach).pk_chat_contacts(self.coach)
        self.assertIn(self.tp.partner_id, after)
        self.assertIn(self.tp_b.partner_id, after)

    # -- UC-SP6 ----------------------------------------------------------
    def test_revoke_keeps_staff(self):
        user = self._invite_coach()
        self.env['sc.family.portal']._sc_revoke(self.sib, user, self.tp)
        self.assertTrue(user.active)
        self.assertFalse(user.has_group(PARENT_GROUP))
        self.assertTrue(user.has_group(COACH_GROUP))

    # -- UC-SP7 ----------------------------------------------------------
    def test_family_only_redirected(self):
        parent = self._parent_account(self.kid_mother, 'cn.mother@example.com')
        self._login(parent)
        resp = self.url_open('/my/family', allow_redirects=False)
        self.assertIn(resp.status_code, (302, 303))
        self.assertIn('/my/home', resp.headers.get('Location', ''))
