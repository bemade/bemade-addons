"""Task 1231 — the chat for player and parent accounts.

Acceptance criteria:

* UC-C1 A player / parent account may start a chat with the therapists
  (therapist / head therapist) of its players' teams and the office; never
  a coach, never another team's therapist.
* UC-C2 A parent who no longer sees the child (age / consent rule) loses
  that child's therapists.
* UC-C3 A therapist may start a chat with the player / parent accounts of
  their teams' players.
"""
from odoo.tests import tagged

from .family_common_1231 import Family1231Common


@tagged('post_install', '-at_install', 'bsc_1231')
class TestFamilyChat1231(Family1231Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        portal = cls.env.ref('base.group_portal').id
        tp_g = cls.env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
        cls.tp_b = cls.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'FM TP B', 'login': 'fm.tpb@example.com', 'password': 'fm-tpb-pw',
            'group_ids': [(6, 0, [portal, tp_g])]})
        cls.env['sports.team.staff'].create({
            'team_id': cls.team_b.id, 'partner_id': cls.tp_b.partner_id.id, 'role': 'therapist'})

    def _contacts(self, user):
        return self.env['portal.kit'].with_user(user).pk_chat_contacts(user)

    def test_player_contacts(self):  # UC-C1
        player = self._player_account(self.player, 'fm.player@example.com')
        contacts = self._contacts(player)
        self.assertIn(self.tp.partner_id, contacts)
        self.assertIn(self.head.partner_id, contacts)
        self.assertNotIn(self.coach.partner_id, contacts)
        self.assertNotIn(self.tp_b.partner_id, contacts)

    def test_parent_of_siblings(self):  # UC-C1
        parent = self._parent_account(self.kid_mother | self.sib_mother, 'cn.mother@example.com')
        contacts = self._contacts(parent)
        self.assertIn(self.tp.partner_id, contacts)
        self.assertIn(self.tp_b.partner_id, contacts)
        self.assertNotIn(self.coach.partner_id, contacts)

    def test_parent_without_access(self):  # UC-C2
        parent = self._parent_account(self.teen_mother, 'fm.teenmother@example.com')
        self.assertNotIn(self.tp.partner_id, self._contacts(parent))
        self._consent_parents(self.teen, 'given')
        self.assertIn(self.tp.partner_id, self._contacts(parent))

    def test_therapist_sees_family(self):  # UC-C3
        player = self._player_account(self.player, 'fm.player@example.com')
        parent = self._parent_account(self.kid_mother, 'cn.mother@example.com')
        contacts = self._contacts(self.tp)
        self.assertIn(player.partner_id, contacts)
        self.assertIn(parent.partner_id, contacts)
        self.assertNotIn(player.partner_id, self._contacts(self.coach))
