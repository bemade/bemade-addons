"""Task 1800 — a player removal request clears when the player leaves the
requested team, by any path. Synthetic fixtures only.

Acceptance criteria (owner rule 2026-11-29):

* AC-1 A player who leaves the team a removal was requested for, by ANY
  route (``patient.write`` of ``team_ids``, ``team.write`` of
  ``patient_ids``, the team deleted, the official removal), no longer has
  the request: ``pending_removal`` and ``pending_removal_team_id`` are
  cleared, the open « Player Removal Request » to-dos are closed with
  « Closed: the player is no longer on the team. », and a chatter note
  names the team.
* AC-2 No to-do is ever raised against a different team: a request whose
  team the player has already left (a stale row) is cleared by the cron,
  never re-routed to the player's first remaining team.
* AC-3 A to-do marked done by hand while the player is still on the
  requested team comes back (the cron raises one new to-do, to that team's
  head therapist).
* AC-4 The official removal from ANOTHER team leaves the request (and its
  to-do) in place. ``clear_pending=False`` no longer creates a request.
* AC-5 A request always names its team: the database refuses
  ``pending_removal`` without ``pending_removal_team_id``.
* AC-6 Migration 19.0.2.2.2: a legacy request without a team gets the
  player's team when the player has exactly one; otherwise the flag is
  cleared and its to-dos are closed with a note. Counts are logged.
"""
import importlib.util
import os
from unittest.mock import patch

from psycopg2 import IntegrityError

from odoo import Command
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import mute_logger

SUMMARY = 'Player Removal Request'
CONSTRAINT = 'sports_patient_pending_removal_has_team'


def _load(script):
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                        'migrations', '19.0.2.2.2', script)
    spec = importlib.util.spec_from_file_location(
        'bsc_migration_19_0_2_2_2_' + script.split('-')[0], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged('post_install', '-at_install')
class TestRemovalRequest1800(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env(context=dict(cls.env.context, lang='en_US'))
        cls.env = env
        org = env['res.partner'].create({'name': 'RQ Org 1800', 'is_company': True})
        cls.team_a = env['sports.team'].create({'name': 'RQ Team A 1800', 'parent_id': org.id})
        cls.team_b = env['sports.team'].create({'name': 'RQ Team B 1800', 'parent_id': org.id})
        Users = env['res.users'].with_context(no_reset_password=True)
        tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
        portal = env.ref('base.group_portal').id

        def _tp(login):
            return Users.create({'name': login, 'login': login, 'lang': 'en_US',
                                 'group_ids': [Command.set([portal, tp_g])]})
        cls.head_a = _tp('rq.head.a.1800')
        cls.head_b = _tp('rq.head.b.1800')
        Staff = env['sports.team.staff']
        Staff.create({'team_id': cls.team_a.id, 'partner_id': cls.head_a.partner_id.id,
                      'role': 'head_therapist'})
        Staff.create({'team_id': cls.team_b.id, 'partner_id': cls.head_b.partner_id.id,
                      'role': 'head_therapist'})
        cls.player = env['sports.patient'].create({
            'first_name': 'Rq', 'last_name': 'Player1800',
            'team_ids': [Command.set([cls.team_a.id, cls.team_b.id])]})

    # -- helpers ------------------------------------------------------------
    def _todos(self, player=None):
        return self.env['mail.activity'].search([
            ('res_model', '=', 'sports.patient'),
            ('res_id', '=', (player or self.player).id),
            ('summary', '=', SUMMARY)])

    def _cron(self):
        self.env['sports.patient']._cron_handle_pending_removals()

    def _request_a(self):
        self.player._request_team_removal(self.team_a.id, reason='Synthetic reason')
        self._cron()
        todo = self._todos()
        self.assertEqual(len(todo), 1)
        self.assertEqual(todo.user_id, self.head_a)
        return todo

    def _bodies(self, player=None):
        return ' '.join((player or self.player).sudo().message_ids.mapped('body')).replace('&#39;', "'")

    def _assert_cleared(self, todo, team_name='RQ Team A 1800'):
        self.player.invalidate_recordset()
        self.assertFalse(self.player.pending_removal)
        self.assertFalse(self.player.pending_removal_team_id)
        self.assertFalse(self._todos(), 'the open to-do is closed')
        self.assertFalse(todo.exists() and todo.active)
        bodies = self._bodies()
        self.assertIn('Closed: the player is no longer on the team.', bodies)
        self.assertIn('Removal request closed: the player is no longer on team %s.' % team_name, bodies)
        self._cron()
        self.assertFalse(self._todos(), 'the cron raises nothing on another team')

    # -- AC-1 ---------------------------------------------------------------
    def test_leave_via_patient_write(self):
        todo = self._request_a()
        self.player.write({'team_ids': [Command.unlink(self.team_a.id)]})
        self.assertEqual(self.player.team_ids, self.team_b)
        self._assert_cleared(todo)

    def test_leave_via_team_write(self):
        todo = self._request_a()
        self.team_a.write({'patient_ids': [Command.unlink(self.player.id)]})
        self._assert_cleared(todo)

    def test_requested_team_deleted(self):
        todo = self._request_a()
        self.team_a.unlink()
        self._assert_cleared(todo)

    def test_official_removal_from_requested_team(self):
        todo = self._request_a()
        self.player.remove_from_team(self.team_a.id)
        self.player.invalidate_recordset()
        self.assertFalse(self.player.pending_removal)
        self.assertFalse(self.player.pending_removal_team_id)
        self.assertFalse(self._todos())
        self.assertFalse(todo.exists() and todo.active)
        self.assertIn('Pending removal flag was cleared', self._bodies())
        self._cron()
        self.assertFalse(self._todos())

    def test_other_players_untouched(self):
        other = self.env['sports.patient'].create({
            'first_name': 'Rq', 'last_name': 'Other1800',
            'team_ids': [Command.set([self.team_a.id])]})
        other._request_team_removal(self.team_a.id)
        self._request_a()
        self.team_a.write({'patient_ids': [Command.unlink(self.player.id)]})
        self.assertTrue(other.pending_removal)
        self.assertEqual(other.pending_removal_team_id, self.team_a)

    # -- AC-2 ---------------------------------------------------------------
    def test_cron_clears_stale_request_instead_of_rerouting(self):
        todo = self._request_a()
        # A row left over from before task 1800: the player left the team
        # without any hook running (raw SQL stands in for that history).
        self.env.cr.execute(
            "DELETE FROM sports_team_patient_rel WHERE patient_id = %s AND team_id = %s",
            (self.player.id, self.team_a.id))
        self.player.invalidate_recordset()
        todo.action_done()
        self._cron()
        self.player.invalidate_recordset()
        self.assertFalse(self.player.pending_removal)
        self.assertFalse(self._todos(), 'nothing raised to team B')

    # -- AC-3 ---------------------------------------------------------------
    def test_hand_closed_todo_is_raised_again(self):
        todo = self._request_a()
        todo.action_done()
        self.assertFalse(self._todos())
        self._cron()
        again = self._todos()
        self.assertEqual(len(again), 1)
        self.assertEqual(again.user_id, self.head_a)
        self._cron()
        self.assertEqual(len(self._todos()), 1, 'raised once')
        self.assertTrue(self.player.pending_removal)

    # -- AC-4 ---------------------------------------------------------------
    def test_official_removal_from_another_team_keeps_request(self):
        todo = self._request_a()
        self.player.remove_from_team(self.team_b.id)
        self.player.invalidate_recordset()
        self.assertTrue(self.player.pending_removal)
        self.assertEqual(self.player.pending_removal_team_id, self.team_a)
        self.assertEqual(self._todos(), todo, 'the to-do stays open')
        self.assertNotIn('Pending removal flag was cleared', self._bodies())

    def test_clear_pending_false_creates_no_request(self):
        self.player.remove_from_team(self.team_a.id, clear_pending=False)
        self.player.invalidate_recordset()
        self.assertFalse(self.player.pending_removal)
        self.assertFalse(self.player.pending_removal_team_id)

    def test_clear_pending_false_keeps_request_on_other_team(self):
        self.player._request_team_removal(self.team_b.id)
        self.player.remove_from_team(self.team_a.id, clear_pending=False)
        self.player.invalidate_recordset()
        self.assertTrue(self.player.pending_removal)
        self.assertEqual(self.player.pending_removal_team_id, self.team_b)

    # -- AC-5 ---------------------------------------------------------------
    def test_constraint_refuses_request_without_team(self):
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError):
            with self.env.cr.savepoint():
                self.player.write({'pending_removal': True})
                self.player.flush_recordset()

    # -- AC-6 ---------------------------------------------------------------
    def test_migration_fixes_legacy_rows(self):
        Patient = self.env['sports.patient']
        lone = Patient.create({'first_name': 'Lo', 'last_name': 'Synthetic1800',
                               'team_ids': [Command.set([self.team_a.id])]})
        multi = self.player
        teamless = Patient.create({'first_name': 'Te', 'last_name': 'Synthetic1800'})
        healthy = Patient.create({'first_name': 'He', 'last_name': 'Synthetic1800',
                                  'team_ids': [Command.set([self.team_b.id])]})
        healthy._request_team_removal(self.team_b.id)
        self.env.flush_all()
        self.env.cr.execute('ALTER TABLE sports_patient DROP CONSTRAINT %s' % CONSTRAINT)
        self.env.cr.execute(
            "UPDATE sports_patient SET pending_removal = true, pending_removal_team_id = NULL"
            " WHERE id IN %s", (tuple((lone | multi | teamless).ids),))
        self.env.invalidate_all()
        activity_type = self.env.ref('mail.mail_activity_data_todo')
        todo = self.env['mail.activity'].create({
            'res_model_id': self.env['ir.model']._get('sports.patient').id,
            'res_id': multi.id, 'activity_type_id': activity_type.id,
            'summary': SUMMARY, 'user_id': self.head_b.id,
        })
        lone_todo = self.env['mail.activity'].create({
            'res_model_id': self.env['ir.model']._get('sports.patient').id,
            'res_id': lone.id, 'activity_type_id': activity_type.id,
            'summary': SUMMARY, 'user_id': self.head_a.id,
        })

        pre, post = _load('pre-migrate.py'), _load('post-migrate.py')
        with patch.object(pre, '_logger') as logger:
            pre.migrate(self.env.cr, '19.0.2.2.0')
        self.assertEqual(logger.info.call_args.args[1:], (1, 2))
        self.env.cr.execute(
            "SELECT count(*) FROM sports_patient WHERE pending_removal AND pending_removal_team_id IS NULL")
        self.assertEqual(self.env.cr.fetchone()[0], 0)
        # The constraint can be created on the fixed data.
        self.env.cr.execute(
            'ALTER TABLE sports_patient ADD CONSTRAINT %s'
            ' CHECK (NOT pending_removal OR pending_removal_team_id IS NOT NULL)' % CONSTRAINT)
        self.env.invalidate_all()
        with patch.object(post, '_logger') as logger:
            post.migrate(self.env.cr, '19.0.2.2.0')
        self.assertEqual(logger.info.call_args.args[1:], (2, 1))

        self.assertTrue(lone.pending_removal)
        self.assertEqual(lone.pending_removal_team_id, self.team_a)
        self.assertTrue(lone_todo.exists() and lone_todo.active, 'its to-do stays')
        for player in (multi, teamless):
            self.assertFalse(player.pending_removal)
            self.assertFalse(player.pending_removal_team_id)
            self.assertIn('Removal request closed: it did not name its team.', self._bodies(player))
        self.assertFalse(self._todos(multi))
        self.assertFalse(todo.exists() and todo.active)
        self.assertTrue(healthy.pending_removal)
        self.assertEqual(healthy.pending_removal_team_id, self.team_b)
        self.assertFalse(self.env['ir.config_parameter'].sudo().get_param(post.PARAM))
        # Idempotent: a second run finds nothing.
        with patch.object(pre, '_logger') as logger:
            pre.migrate(self.env.cr, '19.0.2.2.0')
        self.assertEqual(logger.info.call_args.args[1:], (0, 0))

    def test_migration_skipped_on_fresh_install(self):
        pre = _load('pre-migrate.py')
        with patch.object(pre, '_logger') as logger:
            pre.migrate(self.env.cr, None)
        logger.info.assert_not_called()
