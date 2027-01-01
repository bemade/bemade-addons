# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Tasks 1813 / 1810 — portal record rules scoped to the user's teams, joined
on ``user.id``.

* 1813: the two portal partner rules were ``[(1, '=', 1)]`` (every portal
  coach / therapist read AND wrote every partner, coaches created them). They
  become team-scoped READ rules, plus two new WRITE rules (own partner + the
  teams' players). The therapists' mail.message / ir.attachment rules are
  scoped to their teams too.
* 1810: every rule domain built from ``user.….mapped(...)`` froze the user's
  team / player / event lists per worker (``ir.rule`` caches the evaluated
  domain); they now join on ``user.id``.

``security/sports_clinic_portal_rules.xml`` is ``noupdate``: an upgrade
creates the new write rules but never rewrites the existing ones, so this
script applies ``RULES`` to every database. The other files are plain data
(the XML reload already applies them); they are listed so the script is the
one place that states the expected rules. Also removes the duplicate partner
ACL of the former ``security/partner_access.xml`` (noupdate, so not removed by
the upgrade). Idempotent; logs what it changed.

Keep ``RULES`` identical to the XML (a test compares them).
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

PERMS = ('perm_read', 'perm_write', 'perm_create', 'perm_unlink')

PARTNER_READ = """['|', '|', '|', '|', '|',
    ('id', '=', user.partner_id.id),
    ('patient_ids.team_ids.staff_ids.user_ids', 'in', user.id),
    ('team_staff_rel_ids.team_id.staff_ids.user_ids', 'in', user.id),
    ('owned_team_ids.staff_ids.user_ids', 'in', user.id),
    ('is_venue', '=', True),
    ('sc_organization_event_ids.assigned_staff_ids', 'in', user.id)]"""

PARTNER_WRITE = """['|',
    ('id', '=', user.partner_id.id),
    ('patient_ids.team_ids.staff_ids.user_ids', 'in', user.id)]"""

# xmlid -> (domain, (read, write, create, unlink))
RULES = {
    # 1813 — partners (noupdate)
    'bemade_sports_clinic.portal_treatment_professional_partner_access': (
        PARTNER_READ, (True, False, False, False)),
    'bemade_sports_clinic.portal_team_coach_partner_access': (
        PARTNER_READ, (True, False, False, False)),
    'bemade_sports_clinic.portal_treatment_professional_partner_write': (
        PARTNER_WRITE, (False, True, False, False)),
    'bemade_sports_clinic.portal_team_coach_partner_write': (
        PARTNER_WRITE, (False, True, False, False)),
    # 1810 — coach: teams sharing a player (noupdate)
    'bemade_sports_clinic.portal_team_coach_team_read_shared_patients': (
        "[('patient_ids.team_ids.staff_ids.user_ids', 'in', user.id)]",
        (True, False, False, False)),
    # 1810 — coach events
    'bemade_sports_clinic.sports_event_rule_portal_team_coach': (
        "[('team_ids.staff_ids.user_ids', 'in', user.id)]",
        (True, False, False, False)),
    # 1810 — to-dos
    'bemade_sports_clinic.mail_activity_portal_treatment_professional_rule': (
        """[
    '|', '|',
    ('sc_direct_user_ids', 'in', user.id),
    '&', ('res_model', '=', 'sports.event'), ('user_id', '=', user.id),
    ('sc_team_ids.staff_ids.user_ids', 'in', user.id)
]""", (True, True, True, True)),
    'bemade_sports_clinic.mail_activity_portal_team_coach_rule': (
        """[
    '&',
    '|', ('user_id', '=', user.id), ('create_uid', '=', user.id),
    ('sc_team_ids.staff_ids.user_ids', 'in', user.id)
]""", (True, False, False, False)),
    # 1813 — therapists' messages and attachments
    'bemade_sports_clinic.mail_message_portal_treatment_professional_rule': (
        """[
    '&',
    ('model', 'in', ['sports.patient', 'sports.patient.injury', 'sports.team', 'sports.event']),
    '|',
    ('sc_team_ids.staff_ids.user_ids', 'in', user.id),
    ('sc_direct_user_ids', 'in', user.id)
]""", (True, True, True, False)),
    'bemade_sports_clinic.ir_attachment_portal_treatment_professional_rule': (
        """[
    '&',
    ('res_model', 'in', ['sports.patient', 'sports.patient.injury', 'sports.team', 'mail.activity']),
    '|',
    ('sc_team_ids.staff_ids.user_ids', 'in', user.id),
    ('sc_direct_user_ids', 'in', user.id)
]""", (True, True, True, True)),
    # 1810 — followers, players, injuries
    'bemade_sports_clinic.mail_followers_portal_treatment_professional_rule': (
        """[
    '&',
    ('res_model', 'in', ['sports.patient', 'sports.patient.injury', 'sports.team']),
    ('sc_team_ids.staff_ids.user_ids', 'in', user.id)
]""", (True, True, True, False)),
    'bemade_sports_clinic.sports_patient_portal_treatment_professional_rule': (
        "[('team_ids.staff_ids.user_ids', 'in', user.id)]", (True, True, True, False)),
    'bemade_sports_clinic.sports_patient_injury_portal_treatment_professional_rule': (
        "[('patient_id.team_ids.staff_ids.user_ids', 'in', user.id)]", (True, True, True, False)),
}

OLD_PARTNER_ACL = 'bemade_sports_clinic.access_res_partner_portal_treatment_professional'


def _normalized(domain):
    return ''.join((domain or '').split())


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    for xmlid, (domain, perms) in RULES.items():
        rule = env.ref(xmlid, raise_if_not_found=False)
        if not rule:
            _logger.warning("Task 1813: rule %s not found — skipped.", xmlid)
            continue
        vals = {}
        if _normalized(rule.domain_force) != _normalized(domain):
            vals['domain_force'] = domain
        for perm, expected in zip(PERMS, perms):
            if rule[perm] != expected:
                vals[perm] = expected
        if vals:
            rule.write(vals)
            _logger.info("Task 1813: rule %s (%s) updated: %s.", xmlid, rule.id, ', '.join(sorted(vals)))
    acl = env.ref(OLD_PARTNER_ACL, raise_if_not_found=False)
    if acl:
        acl.unlink()
        _logger.info("Task 1813: duplicate partner ACL %s removed.", OLD_PARTNER_ACL)
    module, name = OLD_PARTNER_ACL.split('.')
    env['ir.model.data'].search([('module', '=', module), ('name', '=', name)]).unlink()
