"""Task 1810 (folded into 1813) — record rules must not freeze the user's
lists. Synthetic fixtures only.

``ir.rule._compute_domain`` caches the evaluated domain per user. A domain
built from ``user.….mapped(...)`` therefore kept the team / player / event
lists of the FIRST access until the cache was cleared (a server restart):
a player added to a staffed team afterwards showed none of their to-dos.

Acceptance criteria:

* UC-1 After a first access (cache warm), a player newly added to a team the
  therapist staffs shows their to-dos and followers to the therapist, and the
  coach's to-do on that player to the coach — no cache clear.
* UC-2 An event newly created for a coach's team is visible to the coach
  after a first access.
* UC-3 A team newly sharing a player with the coach's team is readable by the
  coach after a first access.
"""
from datetime import datetime, timedelta

from odoo import Command
from odoo.tests import tagged

from .portal_cov_common import PortalCovCommon


@tagged('post_install', '-at_install', 'bsc_1810')
class TestRuleCache1810(PortalCovCommon):

    def _warm(self, user, model):
        """A first access, so the user's rule domain is cached."""
        self.env[model].with_user(user).search([])

    def test_uc1_new_player_activities_and_followers(self):
        for model in ('mail.activity', 'mail.followers', 'sports.patient'):
            self._warm(self.tp, model)
        for model in ('mail.activity', 'sports.patient'):
            self._warm(self.coach, model)
        todo = self.env.ref('mail.mail_activity_data_todo')
        player = self.env['sports.patient'].create({'first_name': 'Late', 'last_name': 'Joiner'})
        player.team_ids = [Command.link(self.team_a.id)]
        model_id = self.env['ir.model']._get('sports.patient').id
        act_tp = self.env['mail.activity'].create({
            'res_model_id': model_id, 'res_id': player.id, 'activity_type_id': todo.id,
            'summary': 'Late TP task', 'user_id': self.tp.id,
        })
        act_coach = self.env['mail.activity'].create({
            'res_model_id': model_id, 'res_id': player.id, 'activity_type_id': todo.id,
            'summary': 'Late coach task', 'user_id': self.coach.id,
        })
        player.message_subscribe(partner_ids=self.tp.partner_id.ids)
        follower = player.message_follower_ids.filtered(
            lambda f: f.partner_id == self.tp.partner_id)

        Activity_tp = self.env['mail.activity'].with_user(self.tp)
        self.assertEqual(Activity_tp.search([('res_id', '=', player.id),
                                             ('res_model', '=', 'sports.patient')]),
                         (act_tp | act_coach).with_user(self.tp))
        self.assertEqual(
            self.env['mail.followers'].with_user(self.tp).search([('id', '=', follower.id)]).ids,
            follower.ids)
        self.assertEqual(
            self.env['mail.activity'].with_user(self.coach).search(
                [('res_id', '=', player.id), ('res_model', '=', 'sports.patient')]).ids,
            act_coach.ids)

    def test_uc2_new_event_for_coach(self):
        self._warm(self.coach, 'sports.event')
        start = datetime(2026, 4, 4, 18, 0)
        event = self.env['sports.event'].create({
            'name': 'Late Event', 'event_type': 'practice',
            'team_ids': [Command.set([self.team_a.id])],
            'date_start': start, 'date_end': start + timedelta(hours=1),
            'state': 'confirmed',
        })
        self.assertTrue(self.env['sports.event'].with_user(self.coach).search(
            [('id', '=', event.id)]))

    def test_uc3_team_sharing_a_player(self):
        self._warm(self.coach, 'sports.team')
        team_x = self.env['sports.team'].create({'name': 'Late Team X'})
        self.assertFalse(self.env['sports.team'].with_user(self.coach).search(
            [('id', '=', team_x.id)]))
        self.player.team_ids = [Command.link(team_x.id)]
        self.assertTrue(self.env['sports.team'].with_user(self.coach).search(
            [('id', '=', team_x.id)]))
