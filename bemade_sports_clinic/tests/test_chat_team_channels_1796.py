# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1796 — one staff channel per team (``_pk_chat_managed_channels``).
Synthetic people only (``chat_common_1796``).

Acceptance criteria:

* UC-T1 A team with staff who have an account has a channel (key
  ``sc_team_<id>``, the team's name, a group channel) whose members are its
  coaches, head coach, therapists and head therapist with an account, all
  posters. Staff without an account are left out; a team without such
  staff has no channel.
* UC-T2 Adding a staff row adds the member; deleting it removes them;
  changing a row's role to « other » removes them; moving a row to another
  team moves the member.
* UC-T3 Temporary coverage (``source`` temp / event) is a poster while its
  row exists, and leaves with it.
* UC-T4 A team that loses all its staff keeps its channel CLOSED, with its
  last members; staff coming back reopen it.
* UC-T5 Renaming the team renames its channel.
* UC-T6 The kit's full sync keeps the same channels (idempotent), and
  posts no « joined » message.
* UC-T7 The office is not a member of a team's channel unless team staff.
"""
from odoo.tests import TransactionCase, tagged

from odoo.addons.bemade_sports_clinic.tests.chat_common_1796 import (
    channel_members, chat_people, team_channel)


@tagged('post_install', '-at_install')
class TestChatTeamChannels1796(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chat_people(cls)

    def test_channel_created_with_staff(self):  # UC-T1
        channel = team_channel(self.env, self.team_a)
        self.assertEqual(len(channel), 1)
        self.assertEqual(channel.name, 'SC1796 Team A')
        self.assertEqual(channel.channel_type, 'group')
        self.assertEqual(channel_members(channel), {
            p: 'poster' for p in (self.cora | self.hugo | self.tess | self.hana).partner_id})
        self.assertNotIn(self.nina, channel_members(channel))
        self.assertFalse(team_channel(self.env, self.team_empty))

    def test_member_follows_staff(self):  # UC-T2
        row = self.env['sports.team.staff'].create({
            'team_id': self.team_b.id, 'partner_id': self.tess.partner_id.id, 'role': 'therapist'})
        self.assertIn(self.tess.partner_id, channel_members(team_channel(self.env, self.team_b)))
        row.role = 'other'
        self.assertNotIn(self.tess.partner_id, channel_members(team_channel(self.env, self.team_b)))
        row.role = 'therapist'
        row.unlink()
        self.assertNotIn(self.tess.partner_id, channel_members(team_channel(self.env, self.team_b)))
        self.assertIn(self.tess.partner_id, channel_members(team_channel(self.env, self.team_a)))

    def test_member_moves_team(self):  # UC-T2
        row = self.env['sports.team.staff'].search([
            ('team_id', '=', self.team_b.id), ('partner_id', '=', self.theo.partner_id.id)])
        row.team_id = self.team_empty
        self.assertEqual(channel_members(team_channel(self.env, self.team_empty)),
                         {self.theo.partner_id: 'poster'})
        self.assertNotIn(self.theo.partner_id, channel_members(team_channel(self.env, self.team_b)))

    def test_temporary_coverage(self):  # UC-T3
        row = self.env['sports.team.staff'].create({
            'team_id': self.team_a.id, 'partner_id': self.theo.partner_id.id, 'role': 'therapist',
            'source': 'event', 'is_auto_created': True})
        self.assertEqual(channel_members(team_channel(self.env, self.team_a)).get(self.theo.partner_id), 'poster')
        row.unlink()
        self.assertNotIn(self.theo.partner_id, channel_members(team_channel(self.env, self.team_a)))

    def test_emptied_team_closes(self):  # UC-T4
        self.team_b.staff_ids.unlink()
        channel = team_channel(self.env, self.team_b)
        self.assertTrue(channel.active)
        self.assertTrue(channel.pk_closed)
        self.assertEqual(set(channel_members(channel)), set((self.ben | self.theo).partner_id))
        self.env['sports.team.staff'].create({
            'team_id': self.team_b.id, 'partner_id': self.ben.partner_id.id, 'role': 'coach'})
        channel = team_channel(self.env, self.team_b)
        self.assertFalse(channel.pk_closed)
        self.assertEqual(channel_members(channel), {self.ben.partner_id: 'poster'})

    def test_rename(self):  # UC-T5
        self.team_a.name = 'SC1796 Team A renamed'
        self.assertEqual(team_channel(self.env, self.team_a).name, 'SC1796 Team A renamed')

    def test_full_sync_idempotent_and_silent(self):  # UC-T6
        channel = team_channel(self.env, self.team_a)
        before = channel_members(channel)
        self.env['portal.kit']._pk_chat_sync()
        self.assertEqual(team_channel(self.env, self.team_a), channel)
        self.assertEqual(channel_members(channel), before)
        self.assertFalse(self.env['mail.message'].sudo().search_count([
            ('model', '=', 'discuss.channel'), ('res_id', '=', channel.id)]))

    def test_office_not_member(self):  # UC-T7
        for team in (self.team_a, self.team_b):
            self.assertNotIn(self.oscar.partner_id, channel_members(team_channel(self.env, team)))
