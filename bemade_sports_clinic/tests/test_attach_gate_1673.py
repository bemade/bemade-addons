"""Task 1673 — one gate for adding an existing player to a team.

Acceptance criteria:

* UC-1 ``sports.patient._sc_may_attach(team)``: a therapist staffed as
  therapist / head therapist on the target team adds DIRECTLY a player of the
  same organization (``same_org``) or a player they created (``created``);
  a player of another organization or of a team without organization is a
  ``request``; a non-therapist role on the target team (doctor, coach) is
  ``deny``; a clinic / system admin is always ``direct``.
* UC-2 ``POST /my/team/<id>/player/add`` applies the gate: ``existing_id``
  of a same-organization player links it; of another organization's player
  creates a request and links nothing; WITHOUT ``existing_id`` a name never
  links a guessed player (``first_name=a`` links nothing).
* UC-3 ``POST /my/player/<id>/add_to_team`` applies the same gate.
* UC-4 Over JSON-RPC (``/web/dataset/call_kw``) a portal therapist cannot add
  team membership, from the team side or the player side; removing is not
  blocked by this guard; a forged context key does not help.
* UC-5 The player save (``/my/player/save``) refuses ticking a team where the
  therapist is staffed with a non-therapist role.
* UC-6 Every attach is logged on the player and on the team (who, which
  team, how).
"""
import json

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .attach_common_1673 import Attach1673Common


@tagged('post_install', '-at_install', 'bsc_1673')
class TestAttachGate1673(Attach1673Common):

    # -- UC-1 ---------------------------------------------------------------
    def test_gate_verdicts(self):
        Patient = self.env['sports.patient']
        gate = lambda player, team, user: player.with_user(user)._sc_may_attach(team)  # noqa: E731
        self.assertEqual(gate(self.player_b, self.team_a, self.tp), ('direct', 'same_org'))
        self.assertEqual(gate(self.player_c, self.team_a, self.tp), ('request', 'other_org'))
        self.assertEqual(gate(self.player_n, self.team_a, self.tp), ('request', 'other_org'))
        self.assertEqual(gate(self.player_b, self.team_a, self.tp_doc), ('deny', 'role'))
        self.assertEqual(gate(self.player_b, self.team_a, self.coach), ('deny', 'role'))
        self.assertEqual(gate(self.player_b, self.team_d, self.tp), ('deny', 'role'))
        self.assertEqual(gate(self.player_c, self.team_a, self.env.ref('base.user_admin')),
                         ('direct', 'admin'))
        mine = Patient.with_user(self.tp).create_portal_patient(
            {'first_name': 'Krell', 'last_name': 'Ostavar'}).sudo()
        mine.team_ids = [Command.set([self.team_c.id])]
        self.assertEqual(gate(mine, self.team_a, self.tp), ('direct', 'created'))

    def test_team_without_organization_never_direct(self):
        """Team N has no organization: a second team-N-less player there is
        still a request, even for a target team without organization."""
        self.env['sports.team.staff'].create({
            'team_id': self.team_n.id, 'partner_id': self.head_c.partner_id.id, 'role': 'therapist'})
        other = self.env['sports.team'].create({'name': 'AT Team N2'})
        self.env['sports.team.staff'].create({
            'team_id': other.id, 'partner_id': self.tp.partner_id.id, 'role': 'therapist'})
        self.assertEqual(self.player_n.with_user(self.tp)._sc_may_attach(other), ('request', 'other_org'))

    # -- UC-2 ---------------------------------------------------------------
    def test_add_route_same_org_links(self):
        self._login_tp()
        self._post('/my/team/%s/player/add' % self.team_a.id, existing_id=self.player_b.id, sc_inline='1')
        self.player_b.invalidate_recordset(['team_ids'])
        self.assertIn(self.team_a, self.player_b.team_ids)

    def test_add_route_other_org_requests(self):
        self._login_tp()
        resp = self._post('/my/team/%s/player/add' % self.team_a.id, existing_id=self.player_c.id,
                          sc_inline='1')
        self.player_c.invalidate_recordset(['team_ids'])
        self.assertNotIn(self.team_a, self.player_c.team_ids)
        self.assertEqual(self._requests(self.player_c, self.team_a).state, 'pending')
        self.assertIn('success=attach_requested', resp.url)
        # The requester still cannot open the file.
        self.assertEqual(self.url_open('/my/player?player_id=%s' % self.player_c.id).status_code, 403)

    def test_add_route_role_denied(self):
        self._login_tp_doc()
        self._post('/my/team/%s/player/add' % self.team_a.id, existing_id=self.player_b.id, sc_inline='1')
        self.player_b.invalidate_recordset(['team_ids'])
        self.assertNotIn(self.team_a, self.player_b.team_ids)
        self.assertFalse(self._requests(self.player_b, self.team_a))

    def test_no_fuzzy_link(self):
        self._login_tp()
        before = {p.id: set(p.team_ids.ids) for p in self.env['sports.patient'].search([])}
        self._post('/my/team/%s/player/add' % self.team_a.id, first_name='a')
        self._post('/my/team/%s/player/add' % self.team_a.id, first_name='Zorvex', last_name='Quillam')
        self.env['sports.patient'].invalidate_model(['team_ids'])
        after = {p.id: set(p.team_ids.ids) for p in self.env['sports.patient'].search([])
                 if p.id in before}
        self.assertEqual(before, after, "no existing player may be linked from a name guess")

    # -- UC-3 ---------------------------------------------------------------
    def test_add_to_team_route_gate(self):
        self._login_tp()
        self._post('/my/player/%s/add_to_team' % self.player_c.id, team_id=self.team_a.id)
        self.player_c.invalidate_recordset(['team_ids'])
        self.assertNotIn(self.team_a, self.player_c.team_ids)
        self.assertEqual(self._requests(self.player_c, self.team_a).state, 'pending')
        self._post('/my/player/%s/add_to_team' % self.player_b.id, team_id=self.team_a.id)
        self.player_b.invalidate_recordset(['team_ids'])
        self.assertIn(self.team_a, self.player_b.team_ids)

    def test_add_to_team_route_role_denied(self):
        """Team D: the TP is a « doctor » there."""
        self._login_tp()
        self._post('/my/player/%s/add_to_team' % self.player_b.id, team_id=self.team_d.id)
        self.player_b.invalidate_recordset(['team_ids'])
        self.assertNotIn(self.team_d, self.player_b.team_ids)

    # -- UC-4 ---------------------------------------------------------------
    def _call_kw(self, model, method, args, kwargs=None):
        resp = self.url_open(
            '/web/dataset/call_kw/%s/%s' % (model, method),
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {
                'model': model, 'method': method, 'args': args, 'kwargs': kwargs or {}}}),
            headers={'Content-Type': 'application/json'})
        return resp.json()

    @mute_logger('odoo.http')
    def test_rpc_team_write_refused(self):
        self._login_tp()
        answer = self._call_kw('sports.team', 'write',
                               [[self.team_a.id], {'patient_ids': [[4, self.player_c.id]]}])
        self.assertIn('error', answer)
        self.player_c.invalidate_recordset(['team_ids'])
        self.assertNotIn(self.team_a, self.player_c.team_ids)

    @mute_logger('odoo.http')
    def test_rpc_patient_write_refused(self):
        self._login_tp()
        answer = self._call_kw('sports.patient', 'write',
                               [[self.player.id], {'team_ids': [[4, self.team_c.id]]}],
                               {'context': {'sc_attach_token': True}})
        self.assertIn('error', answer)
        self.player.invalidate_recordset(['team_ids'])
        self.assertNotIn(self.team_c, self.player.team_ids)

    def test_orm_guard(self):
        with self.assertRaises(AccessError), mute_logger('odoo.sql_db'):
            self.team_a.with_user(self.tp).write({'patient_ids': [Command.link(self.player_c.id)]})
        with self.assertRaises(AccessError):
            self.player.with_user(self.tp).write({'team_ids': [Command.link(self.team_b.id)]})
        # Internal users (back office) are not concerned by the portal guard.
        self.player.write({'team_ids': [Command.link(self.team_b.id)]})
        self.assertIn(self.team_b, self.player.team_ids)

    # -- UC-5 ---------------------------------------------------------------
    def test_player_save_role_checked(self):
        self._login_tp()
        self._post('/my/player/save', patient_id=self.player.id, first_name='Pat', last_name='One',
                   team_ids=[str(self.team_a.id), str(self.team_d.id)])
        self.player.invalidate_recordset(['team_ids'])
        self.assertNotIn(self.team_d, self.player.team_ids)
        self.assertIn(self.team_a, self.player.team_ids)

    # -- UC-6 ---------------------------------------------------------------
    def test_attach_is_logged(self):
        self._login_tp()
        self._post('/my/player/%s/add_to_team' % self.player_b.id, team_id=self.team_a.id)
        self.assertTrue(self._messages(self.player_b.sudo(), 'PC Team A.*PC TP'))
        self.assertTrue(self._messages(self.team_a.sudo(), 'Pat.*PC TP'))
