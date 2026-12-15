"""Task 1816 — shared fixtures (synthetic only: this repository is public).

On top of PortalCovCommon (« PC Org »: team A + team B; the TP is a
therapist on team A, the coach a coach on team A; « Pat One » on team A with
an active injury « Sprain »; « Pat Two » on team B):

* « Pat One » born 2011-03-10 (15 on 2026-12-14), a training recommendation
  and a predicted return date;
* ``coach_b``: a coach of team B only.
"""
import base64

from odoo import Command, fields

from .portal_cov_common import PortalCovCommon

# A 1x1 PNG (a « signature »).
PNG_1PX = base64.b64decode(
    'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==')
SIGNATURE = 'data:image/png;base64,' + base64.b64encode(PNG_1PX).decode()


class Consent1816Common(PortalCovCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.player.write({
            'date_of_birth': '2011-03-10',
            'training_recommendation': 'CN1816 no sprinting',
            'match_status': 'no', 'practice_status': 'no',
        })
        portal = env.ref('base.group_portal').id
        coach_g = env.ref('bemade_sports_clinic.group_portal_team_coach').id
        cls.coach_b = env['res.users'].with_context(no_reset_password=True).create({
            'name': 'CN Coach B', 'login': 'cn.coachb@example.com', 'password': 'cn-coachb',
            'group_ids': [Command.set([portal, coach_g])],
        })
        env['sports.team.staff'].create({
            'team_id': cls.team_b.id, 'partner_id': cls.coach_b.partner_id.id, 'role': 'coach'})
        cls.purposes = {p.code: p for p in env['sports.consent.purpose'].search([])}
        cls.version = env.ref('bemade_sports_clinic.consent_form_v1')

    def _consent(self, patient, given_at, decisions, holder_type=None, user=None, **extra):
        """Record a consent: ``decisions`` = {code: 'given' | 'refused'}."""
        given_at = fields.Datetime.to_datetime(given_at)
        holder_type = holder_type or patient._sc_consent_holder_type(given_at.date())
        vals = {
            'patient_id': patient.id,
            'form_version_id': self.version.id,
            'given_at': given_at,
            'holder_type': holder_type,
            'holder_name': 'CN Holder',
            'holder_relationship': 'mother' if holder_type == 'parent_guardian' else False,
            'channel': 'verbal_attested',
            'line_ids': [Command.create({'purpose_id': self.purposes[code].id, 'decision': decision})
                         for code, decision in decisions.items()],
        }
        vals.update(extra)
        Record = self.env['sports.consent.record']
        if user:
            Record = Record.with_user(user)
        return Record.create(vals)
