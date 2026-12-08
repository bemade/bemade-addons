# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1804: the clinic's to-dos run on ``bemade_portal_kit_activities``.

The clinic's activity rules, REQUEST-FREE (the kit calls its hooks per user,
also outside a request: the « assigned to you » e-mail and push), on
``portal.kit``. The portal controllers (``AccessControlMixin``) delegate here
with the request's user, so one definition serves both.

Who sees what (unchanged, tasks 1577 / 1589 / 1664 / 1714):

* **scope teams**: every team for a clinic administrator (or system admin),
  the teams the user staffs otherwise;
* **« My to-dos »** (the list, the counts, the badge —
  ``_pk_activity_domain``): the to-dos assigned to the user on a patient,
  team or event of their scope (plus, but a coach-only user, the events
  they cover), or their notepad reminders; task 1804 adds the personal
  to-dos (the kit's « New to-do » from the list, on a partner) assigned to
  them;
* **open / act** (the card, done, delete, edit — ``_pk_activity_view_domain`` /
  ``_pk_activity_can_act``): an administrator everything; a coach-only user
  the to-dos assigned to or created by them in their scope; anyone else the
  to-dos assigned to them or in their scope (covered events included);
* **assignable** (``_pk_activity_assignable_users``): every therapist and
  coach for a therapist or administrator, the staff of their own teams for a
  coach, themself for anyone else.

Every hook answers the kit's default (``super()``) for a user outside the
clinic's app.
"""
from odoo import api, models
from odoo.tools.translate import LazyTranslate

from .sc_app_nav import SC_APP

_lt = LazyTranslate(__name__)

ACTIVITY_MODELS = ('sports.patient', 'sports.team', 'sports.event')
GROUP_PORTAL_TP = 'bemade_sports_clinic.group_portal_treatment_professional'
GROUP_INTERNAL_TP = 'bemade_sports_clinic.group_sports_clinic_treatment_professional'
GROUP_COACH = 'bemade_sports_clinic.group_portal_team_coach'
GROUP_CLINIC_ADMIN = 'bemade_sports_clinic.group_sports_clinic_admin'

# The record an activity is on → (portal URL pattern, pk_icon key).
RECORD_LINKS = {
    'sports.patient': ('/my/player?player_id=%s', 'players'),
    'sports.team': ('/my/team?team_id=%s', 'teams'),
    'sports.event': ('/my/event/%s', 'calendar'),
    'sports.patient.injury': ('/my/player?player_id=%s&tab=injuries&injury=%s#injury-%s', 'injury'),
    'sports.quick.note': ('/my/notepad#note-%s', 'note'),
}


class SportsClinicActivityScope(models.AbstractModel):
    _inherit = 'portal.kit'

    # ------------------------------------------------------------------
    # Who is who (request-free)
    # ------------------------------------------------------------------
    @api.model
    def _sc_is_app_for(self, user):
        """Is ``user`` in the clinic's app (an app role of the clinic)? A user
        without an app role (an office user, the backend's) keeps the kit's
        defaults — never the default-app fallback of a request."""
        if not user or user._is_public():
            return False
        return self._pk_app(user) == SC_APP

    @api.model
    def _sc_activity_is_admin(self, user):
        """Clinic administrator or system administrator (task 1577)."""
        return user.has_group(GROUP_CLINIC_ADMIN) or user.has_group('base.group_system')

    @api.model
    def _sc_activity_is_tp(self, user):
        """Portal or internal treatment professional."""
        return user.has_group(GROUP_PORTAL_TP) or user.has_group(GROUP_INTERNAL_TP)

    @api.model
    def _sc_activity_coach_only(self, user):
        """A portal coach who is neither a therapist nor an administrator
        (task 1589)."""
        return (user.has_group(GROUP_COACH)
                and not self._sc_activity_is_tp(user)
                and not self._sc_activity_is_admin(user))

    # ------------------------------------------------------------------
    # Scope
    # ------------------------------------------------------------------
    @api.model
    def _sc_activity_scope_teams(self, user):
        """The teams whose to-dos ``user`` lists / acts on, as ``user``:
        every team for an administrator (the staffed ones first), the
        staffed teams otherwise (task 1577 review)."""
        Teams = self.env['sports.team'].with_user(user)
        # The user's own staff rows (sudo: read for the ids only), their
        # teams as the user.
        staffed = Teams.browse(user.sudo().partner_id.team_staff_rel_ids.team_id.ids)
        if self._sc_activity_is_admin(user):
            staffed_ids = set(staffed.ids)
            return Teams.search([], order='name').sorted(key=lambda team: team.id not in staffed_ids)
        return staffed

    @api.model
    def _sc_activity_cover_user(self, user):
        """Task 1714: the user whose covered events widen the lists — the
        user, unless a coach-only user."""
        return None if self._sc_activity_coach_only(user) else user

    @api.model
    def _sc_activity_team_access_domain(self, scope_teams, cover_user=None):
        """The to-dos on the patients, teams and events of ``scope_teams``
        (task 1409: no injury branch); with ``cover_user``, also every to-do
        on an event they cover and the ones assigned to them on any event
        (task 1714). The id lists are read as the teams' user."""
        covered = []
        if cover_user is not None:
            covered = [
                '&', '&',
                ('res_model', '=', 'sports.event'),
                ('res_id', '!=', False),
                ('res_id', 'in', cover_user.sudo().sc_assigned_event_ids.ids or [0]),
                '&', '&',
                ('res_model', '=', 'sports.event'),
                ('res_id', '!=', False),
                ('user_id', '=', cover_user.id),
            ]
        return ['|', '|'] * bool(covered) + covered + [
            '|', '|',
            '&', '&',
            ('res_model', '=', 'sports.patient'),
            ('res_id', '!=', False),
            ('res_id', 'in', scope_teams.mapped('patient_ids.id') or [0]),
            '&', '&',
            ('res_model', '=', 'sports.team'),
            ('res_id', '!=', False),
            ('res_id', 'in', scope_teams.ids or [0]),
            '&', '&',
            ('res_model', '=', 'sports.event'),
            ('res_id', '!=', False),
            ('res_id', 'in', scope_teams.mapped('event_ids.id') or [0]),
        ]

    @api.model
    def _sc_activity_quick_note_domain(self, user):
        """Task 1664: the notepad reminders assigned to ``user``."""
        return ['&', '&', ('res_model', '=', 'sports.quick.note'),
                ('res_id', '!=', False), ('user_id', '=', user.id)]

    @api.model
    def _sc_activity_personal_domain(self, user):
        """Task 1804: the personal to-dos (the kit's « New to-do » from the
        list: on a partner) assigned to ``user``."""
        return ['&', '&', ('res_model', '=', 'res.partner'),
                ('res_id', '!=', False), ('user_id', '=', user.id)]

    @api.model
    def _sc_my_activities_domain(self, user, extra=None):
        """« My to-dos »: assigned to ``user`` AND in their team scope (with
        their covered events), OR their notepad reminders, OR their personal
        to-dos — AND ``extra``. The list, its counts, the badge, the
        dashboard's « À faire »."""
        mine = ['&', ('user_id', '=', user.id)] + self._sc_activity_team_access_domain(
            self._sc_activity_scope_teams(user), self._sc_activity_cover_user(user))
        domain = ['|', '|'] + mine + self._sc_activity_quick_note_domain(user) \
            + self._sc_activity_personal_domain(user)
        extra = list(extra or [])
        if extra:
            domain = ['&'] * len(extra) + extra + domain
        return domain

    @api.model
    def _sc_activity_view_domain(self, user):
        """The to-dos ``user`` may open and act on (task 1589's rule as a
        domain): everything for an administrator; for a coach-only user the
        ones assigned to or created by them in their scope; for anyone else
        the ones assigned to them or in their scope (covered events
        included). « My to-dos » is always inside it."""
        if self._sc_activity_is_admin(user):
            return []
        scope = self._sc_activity_scope_teams(user)
        if self._sc_activity_coach_only(user):
            return ['|', '|', '&', '|', ('user_id', '=', user.id), ('create_uid', '=', user.id)] \
                + self._sc_activity_team_access_domain(scope, None) \
                + self._sc_activity_quick_note_domain(user) + self._sc_activity_personal_domain(user)
        return ['|', ('user_id', '=', user.id)] + self._sc_activity_team_access_domain(scope, user)

    @api.model
    def _sc_activity_in_scope(self, activity, user, covered=True):
        """Is ``activity``'s patient / team / event in ``user``'s scope (an
        event they cover too, with ``covered``)?"""
        activity = activity.sudo()
        if activity.res_model not in ACTIVITY_MODELS or not activity.res_id:
            return False
        record = self.env[activity.res_model].sudo().browse(activity.res_id).exists()
        if not record:
            return False
        if covered and activity.res_model == 'sports.event' and user in record.assigned_staff_ids:
            return True
        teams = self._sc_activity_scope_teams(user)
        if activity.res_model == 'sports.team':
            return bool(set(teams.ids) & set(record.ids))
        return bool(set(teams.ids) & set(record.team_ids.ids))

    @api.model
    def _sc_activity_act_access(self, activity, user):
        """May ``user`` open and act on ``activity`` (edit, finish, delete,
        reschedule, reassign, its attachments)? Task 1589."""
        activity = activity.sudo().exists()
        if not activity:
            return False
        if self._sc_activity_is_admin(user):
            return True
        if self._sc_activity_coach_only(user):
            return ((activity.user_id == user or activity.create_uid == user)
                    and self._sc_activity_in_scope(activity, user, covered=False))
        if activity.user_id == user:
            return True
        return self._sc_activity_in_scope(activity, user)

    # ------------------------------------------------------------------
    # Assignees (task 1402 / 1426 / 1500)
    # ------------------------------------------------------------------
    @api.model
    def _sc_activity_all_assignable(self):
        """Every active therapist (portal or internal) and coach, by name.
        sudo: the portal rules on res.users would narrow it to the caller's
        commercial partner; ``all_group_ids`` keeps the implied groups."""
        groups = [self.env.ref(xmlid).id for xmlid in (GROUP_PORTAL_TP, GROUP_INTERNAL_TP, GROUP_COACH)]
        return self.env['res.users'].sudo().search(
            [('all_group_ids', 'in', groups), ('active', '=', True)], order='name')

    @api.model
    def _sc_activity_assignable_for(self, user):
        """The users ``user`` may assign a to-do to (task 1500): all
        therapists and coaches for a therapist or a system admin; the staff of
        their own teams (and themself) for a coach; themself otherwise."""
        user = user.sudo()
        if self._sc_activity_is_tp(user) or user.has_group('base.group_system'):
            return self._sc_activity_all_assignable()
        Users = self.env['res.users'].sudo()
        if not user.has_group(GROUP_COACH):
            return Users.browse(user.id)
        Staff = self.env['sports.team.staff'].sudo()
        own_teams = Staff.search([('partner_id', '=', user.partner_id.id)]).team_id
        partners = Staff.search([('team_id', 'in', own_teams.ids)]).partner_id
        partners |= own_teams.head_coach_id | own_teams.head_therapist_id
        return Users.search([
            '&', ('active', '=', True),
            '|', ('id', '=', user.id), ('partner_id', 'in', partners.ids),
        ], order='name')

    # ------------------------------------------------------------------
    # Records (request-free forms of the portal's _check_access_to_*)
    # ------------------------------------------------------------------
    @api.model
    def _sc_user_may_open(self, user, record):
        """May ``user`` open ``record``'s page in the app (a patient, team,
        event, injury or quick note)? The portal pages' own gates, as
        ``user`` (their record rules included)."""
        record = record.exists()
        if not record:
            return False
        model = record._name
        mine = record.with_user(user)
        if not mine.has_access('read'):
            return False
        if model == 'sports.quick.note':
            return record.sudo().user_id == user
        if self._sc_activity_is_admin(user):
            return True
        staffed = user.sudo().partner_id.team_staff_rel_ids.team_id
        record = record.sudo()
        if model == 'sports.patient':
            return bool(staffed & record.team_ids)
        if model == 'sports.patient.injury':
            return bool(staffed & record.patient_id.team_ids)
        if model == 'sports.team':
            return record in staffed or user.has_group(GROUP_PORTAL_TP)
        if model == 'sports.event':
            if user.has_group('base.group_system') or self._sc_activity_is_tp(user):
                return True
            return user.has_group(GROUP_COACH) and bool(staffed & record.team_ids)
        return False

    # ------------------------------------------------------------------
    # The kit's to-do hooks (bemade_portal_kit_activities)
    # ------------------------------------------------------------------
    @api.model
    def _pk_activity_domain(self, user):
        if not self._sc_is_app_for(user):
            return super()._pk_activity_domain(user)
        return self._sc_my_activities_domain(user)

    @api.model
    def _pk_activity_view_domain(self, user):
        """The card / done / delete / postpone / files / e-mail gate (the
        kit's ``pk_activity_get`` reads it): in the clinic's app, the to-dos
        ``user`` may open (``_sc_activity_view_domain``) — wider than « My
        to-dos » (a therapist opens a colleague's to-do on their team's
        player, as before). Task 1807: the kit's hook (1.7) replaces the
        clinic's own ``pk_activity_get`` override."""
        if not self._sc_is_app_for(user):
            return super()._pk_activity_view_domain(user)
        return self._sc_activity_view_domain(user)

    @api.model
    def _pk_activity_can_act(self, activity):
        """Task 1589: the one act rule, in the clinic's app."""
        user = self.env.user
        if not self._sc_is_app_for(user):
            return super()._pk_activity_can_act(activity)
        return bool(self._sc_activity_act_access(activity, user))

    @api.model
    def _pk_activity_assignable_users(self, activity):
        """Task 1500: the per-actor assignee rule, in the clinic's app; the
        current assignee stays a choice on an existing to-do."""
        user = self.env.user
        if not self._sc_is_app_for(user):
            return super()._pk_activity_assignable_users(activity)
        users = self._sc_activity_assignable_for(user)
        if activity and activity.sudo().user_id:
            users |= activity.sudo().user_id
        return users

    @api.model
    def _sc_activity_link_to(self, user, record, plain_label=None):
        """``{'url', 'label', 'icon', 'model'}`` of ``record`` (a player,
        team, event, injury or notepad note) for ``user``: its page (an
        injury's open card, a reminder's note) when ``user`` may open it,
        else ``plain_label`` as plain text (task 1595's gate: ``url``
        False), or None without a label."""
        record = record.sudo().exists()
        if not record or record._name not in RECORD_LINKS:
            return None
        model = record._name
        pattern, icon = RECORD_LINKS[model]
        if not self._sc_user_may_open(user, record):
            return {'url': False, 'label': plain_label, 'icon': icon, 'model': model} if plain_label else None
        if model == 'sports.patient.injury':
            url = pattern % (record.patient_id.id, record.id, record.id)
            label = record.diagnosis or record.display_name
        else:
            url = pattern % record.id
            if model == 'sports.patient':
                label = record._portal_list_name(with_jersey=False)
            elif model == 'sports.quick.note':
                label = self.env._("Notepad")
            else:
                label = record.display_name
        return {'url': url, 'label': label, 'icon': icon, 'model': model}

    @api.model
    def _pk_activity_record_link(self, activity):
        """The card's « linked to »: the player / team / event page (an
        injury's open card, a notepad reminder's note) when the viewer may
        open it, else its name as plain text (task 1595: the to-do's own
        res_name, already visible to them, never a link). ``model`` names
        the record's kind (``data-pk-row-link``)."""
        user = self.env.user
        if not self._sc_is_app_for(user):
            return super()._pk_activity_record_link(activity)
        act = activity.sudo()
        if act.res_model not in RECORD_LINKS or not act.res_id:
            return super()._pk_activity_record_link(activity)
        return self._sc_activity_link_to(user, self.env[act.res_model].browse(act.res_id), act.res_name or '')

    @api.model
    def _pk_activity_record_links(self, activity):
        """Task 1807 (kit 1.7's hook): the card's linked records — the
        record the to-do is on (``_pk_activity_record_link``), then the
        injury it is ABOUT (task 1409's ``injury_id``) when that is another
        record and the viewer may open it. An injury the viewer may not
        open is not named at all (its diagnosis is medical data)."""
        user = self.env.user
        if not self._sc_is_app_for(user):
            return super()._pk_activity_record_links(activity)
        links = list(super()._pk_activity_record_links(activity))
        act = activity.sudo()
        injury = act.injury_id
        if injury and not (act.res_model == 'sports.patient.injury' and act.res_id == injury.id):
            link = self._sc_activity_link_to(user, injury)
            if link and link['url']:
                links.append(link)
        return links

    @api.model
    def _pk_activity_create_on(self, user, model, res_id):
        """A new to-do of ``user``: on a patient, team or event they may
        open (task 1409: never on an injury: the patient), or — no model — a
        personal one (the kit's default)."""
        if not model or not self._sc_is_app_for(user):
            return super()._pk_activity_create_on(user, model, res_id)
        if model not in ACTIVITY_MODELS:
            return None
        record = self.env[model].sudo().browse(res_id).exists()
        if not record or not self._sc_user_may_open(user, record):
            return None
        return record
