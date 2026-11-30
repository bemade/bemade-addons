# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1796: shared SYNTHETIC people for the chat tests (no test method:
imported by the test modules only).

Two teams: A (coach Cora, head coach Hugo, therapist Tess, head therapist
Hana) and B (coach Ben, therapist Theo). Oscar is the Fit Crew office (an
internal clinic administrator), Cleo a client (a portal user without a
clinic role), Nina a staff row without an account."""
from odoo import Command

from odoo.addons.bemade_sports_clinic.models.sc_app_chat import sc_team_key

SWITCH = 'bemade_portal_kit.enabled'


def chat_people(cls):
    env = cls.env
    env['ir.config_parameter'].sudo().set_param(SWITCH, 'True')
    portal = env.ref('base.group_portal').id
    coach_g = env.ref('bemade_sports_clinic.group_portal_team_coach').id
    tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
    admin_g = env.ref('bemade_sports_clinic.group_sports_clinic_admin').id

    def user(login, name, groups, **extra):
        return env['res.users'].with_context(no_reset_password=True, mail_create_nolog=True).create(dict({
            'name': name, 'login': login, 'password': login + '-pw-1796',
            'email': login + '@example.com', 'lang': 'en_US', 'tz': 'America/Toronto',
            'group_ids': [Command.set(groups)],
        }, **extra))

    cls.org = env['res.partner'].create({'name': 'SC1796 Org', 'is_company': True})
    cls.team_a = env['sports.team'].create({'name': 'SC1796 Team A', 'parent_id': cls.org.id})
    cls.team_b = env['sports.team'].create({'name': 'SC1796 Team B', 'parent_id': cls.org.id})
    cls.team_empty = env['sports.team'].create({'name': 'SC1796 Team Empty', 'parent_id': cls.org.id})

    cls.cora = user('sc1796.cora', 'Cora Coachtest', [portal, coach_g])
    cls.hugo = user('sc1796.hugo', 'Hugo Headcoachtest', [portal, coach_g])
    cls.tess = user('sc1796.tess', 'Tess Therapisttest', [portal, tp_g])
    cls.hana = user('sc1796.hana', 'Hana Headtherapisttest', [portal, tp_g])
    cls.ben = user('sc1796.ben', 'Ben Coachtest', [portal, coach_g])
    cls.theo = user('sc1796.theo', 'Theo Therapisttest', [portal, tp_g])
    cls.oscar = user('sc1796.oscar', 'Oscar Officetest', [env.ref('base.group_user').id, admin_g])
    cls.cleo = user('sc1796.cleo', 'Cleo Clienttest', [portal])
    cls.nina = env['res.partner'].create({'name': 'Nina Noaccounttest'})

    Staff = env['sports.team.staff']
    for team, partner, role in (
            (cls.team_a, cls.cora.partner_id, 'coach'),
            (cls.team_a, cls.hugo.partner_id, 'head_coach'),
            (cls.team_a, cls.tess.partner_id, 'therapist'),
            (cls.team_a, cls.hana.partner_id, 'head_therapist'),
            (cls.team_a, cls.nina, 'therapist'),
            (cls.team_b, cls.ben.partner_id, 'coach'),
            (cls.team_b, cls.theo.partner_id, 'therapist')):
        Staff.create({'team_id': team.id, 'partner_id': partner.id, 'role': role})


def team_channel(env, team):
    return env['discuss.channel'].sudo().with_context(active_test=False).search(
        [('pk_managed_key', '=', sc_team_key(team.id))])


def channel_members(channel):
    return {member.partner_id: member.pk_role for member in channel.sudo().channel_member_ids}
