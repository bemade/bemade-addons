"""Task 1673 — the team addition request.

Acceptance criteria:

* UC-1 A therapist adding another organization's player creates ONE pending
  request (a second try reuses it), posts on the target team, and gives the
  head therapist of the player's team a To-Do on the player. The requester
  still cannot open the player.
* UC-2 The head therapist approves (``POST /my/team-attach-request/<id>/
  approve``): the player is on the team, the To-Do is done, the requester is
  notified and can now open the file; the attach is logged with the request.
* UC-3 Refuse with a reason: nothing linked, the requester is notified with
  the reason.
* UC-4 The requester (or a therapist of an unrelated team) cannot decide.
* UC-5 No therapist on the player's teams: the To-Do goes to the clinic admin
  (``base.user_admin``).
* UC-6 The approver's home « To do » shows the request line with Approve /
  Refuse; the requester's add panel shows « Request sent » for that row.
"""
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .attach_common_1673 import Attach1673Common


@tagged('post_install', '-at_install', 'bsc_1673')
class TestAttachRequest1673(Attach1673Common):

    def _request_c(self):
        self._login_tp()
        self._post('/my/player/%s/add_to_team' % self.player_c.id, team_id=self.team_a.id)
        return self._requests(self.player_c, self.team_a)

    # -- UC-1 ---------------------------------------------------------------
    def test_request_created_once(self):
        req = self._request_c()
        self.assertEqual(len(req), 1)
        self._post('/my/player/%s/add_to_team' % self.player_c.id, team_id=self.team_a.id)
        self.assertEqual(self._requests(self.player_c, self.team_a), req)
        self.assertEqual(req.requested_by_id, self.tp)
        self.assertEqual(req.approver_id, self.head_c)
        activity = req.activity_id
        self.assertEqual((activity.res_model, activity.res_id, activity.user_id),
                         ('sports.patient', self.player_c.id, self.head_c))
        self.assertTrue(self._messages(self.team_a.sudo(), 'Zorvex|Quillam'))
        self.assertEqual(self.url_open('/my/player?player_id=%s' % self.player_c.id).status_code, 403)

    # -- UC-2 ---------------------------------------------------------------
    def test_approve(self):
        req = self._request_c()
        activity = req.activity_id
        self._login_head_c()
        self._post('/my/team-attach-request/%s/approve' % req.id)
        req.invalidate_recordset()
        self.assertEqual(req.state, 'approved')
        self.assertEqual(req.decided_by_id, self.head_c)
        self.player_c.invalidate_recordset(['team_ids'])
        self.assertIn(self.team_a, self.player_c.team_ids)
        activity.invalidate_recordset()
        self.assertFalse(activity.active)
        self.assertTrue(self._messages(self.player_c.sudo(), '#%s' % req.id))
        notified = self.env['mail.message'].search([('partner_ids', 'in', self.tp.partner_id.id),
                                                     ('body', 'ilike', 'approved')])
        self.assertTrue(notified)
        self._login_tp()
        self.assertEqual(self.url_open('/my/player?player_id=%s' % self.player_c.id).status_code, 200)

    # -- UC-3 ---------------------------------------------------------------
    def test_refuse(self):
        req = self._request_c()
        self._login_head_c()
        self._post('/my/team-attach-request/%s/refuse' % req.id, reason='Not our athlete')
        req.invalidate_recordset()
        self.assertEqual(req.state, 'refused')
        self.player_c.invalidate_recordset(['team_ids'])
        self.assertNotIn(self.team_a, self.player_c.team_ids)
        notified = self.env['mail.message'].search([('partner_ids', 'in', self.tp.partner_id.id),
                                                     ('body', 'ilike', 'Not our athlete')])
        self.assertTrue(notified)

    # -- UC-4 ---------------------------------------------------------------
    @mute_logger('odoo.http')
    def test_requester_cannot_decide(self):
        req = self._request_c()
        self._post('/my/team-attach-request/%s/approve' % req.id)
        req.invalidate_recordset()
        self.assertEqual(req.state, 'pending')
        self.authenticate('pc.tp@example.com', 'pc-tp')
        self.assertFalse(req.with_user(self.tp)._sc_may_decide())
        self.assertFalse(req.with_user(self.tp_doc)._sc_may_decide())
        self.assertTrue(req.with_user(self.head_c)._sc_may_decide())

    # -- UC-5 ---------------------------------------------------------------
    def test_no_therapist_goes_to_admin(self):
        self._login_tp()
        self._post('/my/player/%s/add_to_team' % self.player_n.id, team_id=self.team_a.id)
        req = self._requests(self.player_n, self.team_a)
        self.assertEqual(req.approver_id, self.env.ref('base.user_admin'))

    # -- UC-6 ---------------------------------------------------------------
    def test_dashboard_line(self):
        self.env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.enabled', 'True')
        req = self._request_c()
        self._login_head_c()
        html = self.url_open('/my/home').text
        self.assertIn('data-sc-todo="attach"', html)
        self.assertIn('/my/team-attach-request/%s/approve' % req.id, html)
        self.assertIn('/my/team-attach-request/%s/refuse' % req.id, html)

    def test_add_panel_request_sent(self):
        self._request_c()
        html = self.url_open('/my/app/player-check?first=Zorvex&last=Quillam&team_ids=%s'
                             % self.team_a.id).text
        self.assertIn('data-sc-check-requested="1"', html)
