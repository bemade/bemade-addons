"""Task 1673 — shared fixtures (synthetic only: this repository is public).

On top of PortalCovCommon (« PC Org »: team A + team B; the TP is a
therapist on team A; « Pat Two » is on team B, same organization):

* « AT Org 2 » with team C; « Zorvex Quillam » on team C; head therapist
  ``head_c`` (portal TP) staffed on team C;
* team N with NO organization; « Vantro Belisk » on it, nobody staffs it;
* ``tp_doc``: a portal TP staffed on team A as « doctor »;
* team D (PC Org): the TP is staffed there as « doctor » too.
"""
import re

from odoo import Command

from .portal_cov_common import PortalCovCommon


class Attach1673Common(PortalCovCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        portal = env.ref('base.group_portal').id
        tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
        new_user = env['res.users'].with_context(no_reset_password=True).create
        Staff = env['sports.team.staff']

        cls.org2 = env['res.partner'].create({'name': 'AT Org 2', 'is_company': True})
        cls.team_c = env['sports.team'].create({'name': 'AT Team C', 'parent_id': cls.org2.id})
        cls.team_n = env['sports.team'].create({'name': 'AT Team N'})
        cls.team_d = env['sports.team'].create({'name': 'AT Team D', 'parent_id': cls.org.id})

        cls.head_c = new_user({
            'name': 'AT Head C', 'login': 'at.headc@example.com', 'password': 'at-headc',
            'group_ids': [Command.set([portal, tp_g])],
        })
        Staff.create({'team_id': cls.team_c.id, 'partner_id': cls.head_c.partner_id.id,
                      'role': 'head_therapist'})
        cls.tp_doc = new_user({
            'name': 'AT TP Doc', 'login': 'at.tpdoc@example.com', 'password': 'at-tpdoc',
            'group_ids': [Command.set([portal, tp_g])],
        })
        Staff.create({'team_id': cls.team_a.id, 'partner_id': cls.tp_doc.partner_id.id, 'role': 'doctor'})
        Staff.create({'team_id': cls.team_d.id, 'partner_id': cls.tp.partner_id.id, 'role': 'doctor'})

        Patient = env['sports.patient']
        cls.player_c = Patient.create({'first_name': 'Zorvex', 'last_name': 'Quillam',
                                       'date_of_birth': '2010-04-05',
                                       'team_ids': [Command.set([cls.team_c.id])]})
        cls.player_c.write({'match_status': 'no', 'practice_status': 'no'})
        cls.player_n = Patient.create({'first_name': 'Vantro', 'last_name': 'Belisk',
                                       'team_ids': [Command.set([cls.team_n.id])]})

    def _login_head_c(self):
        self.authenticate('at.headc@example.com', 'at-headc')

    def _login_tp_doc(self):
        self.authenticate('at.tpdoc@example.com', 'at-tpdoc')

    def _requests(self, player, team):
        return self.env['sports.team.attach.request'].search([
            ('patient_id', '=', player.id), ('team_id', '=', team.id)])

    def _post(self, url, **data):
        data.setdefault('csrf_token', self._csrf())
        return self.url_open(url, data=data)

    @staticmethod
    def _messages(record, pattern):
        record.invalidate_recordset(['message_ids'])
        return [m for m in record.message_ids if re.search(pattern, m.body or '')]
