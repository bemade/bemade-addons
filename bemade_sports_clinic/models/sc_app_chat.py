# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1796 — Fit Crew's policy on the kit's chat (``bemade_portal_kit_chat``).

The chat is on in both Fit Crew apps (``'chat': True`` in ``_pk_apps``:
``sc_app_roles.py`` and ``sc_client_app.py``). This file holds the clinic's
answers to the kit's hooks.

Who may START a direct chat (``_pk_chat_contacts``)
--------------------------------------------------
The union of these rules (the kit removes the user's own partner). Only the
start of a chat is gated: an existing chat stays usable after a role
change (the kit's design).

* a coach (a coach / head coach staff row) -> the therapists and the head
  therapist of the coach's teams (permanent rows: ``source`` manual / org);
* a therapist (the therapist groups, or a therapist / head therapist staff
  row) -> the coaches of their teams (permanent rows) and every other
  therapist (the users of the therapist groups);
* a client -> the staff of the appointments they booked
  (``bemade_sports_clinic_bookings``, which knows the appointment module);
* everyone (staff and clients) -> the Fit Crew office: the active internal
  users of the clinic administrator group;
* parents, adult players: nothing yet (#1231 gives those roles a group).

Fit Crew staff (internal users) keep vanilla Discuss and message anyone.
Computed from groups and staff rows (sudo reads, partners only), never
through ``_pk_roles()`` (it resolves the roles from these same rows).

One staff channel per team (``_pk_chat_managed_channels``)
---------------------------------------------------------
Key ``sc_team_<id>``, named after the team, app ``fitcrew``. Members: the
team's coaches, head coach, therapists and head therapist WITH an active
account, all ``poster`` — temporary coverage included (``source`` temp /
event) for as long as its row exists. A team without such staff gets no
channel; a team that had one and lost all its staff (or was archived) keeps
it CLOSED, with its last members, readable and read-only.

The staff rows sync their team's channel when they are created, edited or
deleted, and a team when it is renamed (``sports_team.py``); the kit's
nightly sync is the backstop (a partner who gets an account, …).

No message text outside the app (owner 2026-11-28: health information is
allowed in a chat, with a reminder)
---------------------------------------------------------------------------
* the chat e-mails (« each » and the digest) of a Fit Crew user carry the
  author and the link, never the text (``_pk_chat_send``);
* the phone notification of a Fit Crew conversation says « New message »
  instead of the text (``discuss.channel._notify_by_web_push_prepare_payload``);
* the chat window and the conversation page show « Pour les détails
  médicaux, utilisez la fiche du joueur. » (``views/sc_chat_templates.xml``).

One morning e-mail (task 1796 round 2, owner 2026-11-29)
-------------------------------------------------------
A staff user who receives the clinic's morning summary that day
(``res.users._cron_send_morning_digests``) gets the kit's chat digest rows
in it, as a « Conversations non lues / Unread conversations » section
(hard-coded FR / EN like the summary; title, count, author, link;
no text), and no separate kit digest that day. Task 1802: through the
kit's public digest API (kit chat 1.6, toolkit #5590), no kit internals:

* ``_pk_chat_digest_held(user, now)`` (the kit's hook): True while the
  summary is still due for ``user`` today
  (``res.users._sc_morning_summary_holds``: eligible, summary not « off »,
  not decided for the user's local day, before the send time + the grace).
  The kit's hourly digest cron skips a held user without marking them and
  asks again on its next run;
* the summary reads the rows with ``pk_chat_digest_rows(user, text=False)``
  and, once SENT, calls ``pk_chat_digest_done(user, now)``: the kit's
  digest skips the user for the day;
* a user whose summary is off, a client, an empty briefing that is
  suppressed, or a user past the summary's window is not held: the kit's
  digest, unchanged. The section keeps the clinic's own bilingual markup
  (the kit's ``pk_chat_digest_section`` has no FR / EN pairs).
"""
from odoo import api, models

from .sc_app_nav import SC_APP, SC_CLIENT_APP
from .sc_app_roles import _TP_GROUPS

SC_CHAT_APPS = (SC_APP, SC_CLIENT_APP)
SC_TEAM_KEY = 'sc_team_%s'
SC_TEAM_KEY_PREFIX = 'sc_team_'
COACH_ROLES = ('coach', 'head_coach')
THERAPIST_ROLES = ('therapist', 'head_therapist')
CHANNEL_ROLES = COACH_ROLES + THERAPIST_ROLES
PERMANENT_SOURCES = ('manual', 'org')
OFFICE_GROUP = 'bemade_sports_clinic.group_sports_clinic_admin'
FAMILY_PLAYER_GROUP = 'bemade_sports_clinic.group_portal_player'
FAMILY_PARENT_GROUP = 'bemade_sports_clinic.group_portal_parent'
COACH_GROUP = 'bemade_sports_clinic.group_portal_team_coach'
# Context key: the team ids whose channel spec is wanted (a targeted sync).
CTX_TEAM_IDS = 'sc_chat_team_ids'


def sc_team_key(team_id):
    return SC_TEAM_KEY % team_id


class SportsClinicChat(models.AbstractModel):
    _inherit = 'portal.kit'

    # -----------------------------------------------------------------------
    # Contacts
    # -----------------------------------------------------------------------
    @api.model
    def _sc_chat_has_account(self, partners):
        """The partners of ``partners`` with an active, non-public user."""
        return partners.sudo().filtered(
            lambda p: any(user.active and not user._is_public() for user in p.user_ids))

    @api.model
    def _sc_chat_group_users(self, xmlids, internal_only=False):
        """The active users of the groups ``xmlids`` (sudo)."""
        users = self.env['res.users'].sudo()
        for xmlid in xmlids:
            group = self.env.ref(xmlid, raise_if_not_found=False)
            if group:
                users |= group.sudo().with_context(active_test=True).all_user_ids
        users = users.filtered('active')
        if internal_only:
            users = users.filtered(lambda u: not u.share)
        return users

    @api.model
    def _sc_chat_staff_rows(self, partner, roles, sources=None):
        """``partner``'s staff rows holding one of ``roles`` (sudo)."""
        domain = [('partner_id', '=', partner.id), ('role', 'in', roles)]
        if sources:
            domain.append(('source', 'in', sources))
        return self.env['sports.team.staff'].sudo().search(domain)

    @api.model
    def _sc_chat_team_staff(self, teams, roles, sources=PERMANENT_SOURCES):
        """The partners (with an account) holding one of ``roles`` on
        ``teams`` (permanent rows by default)."""
        if not teams:
            return self.env['res.partner']
        rows = self.env['sports.team.staff'].sudo().search([
            ('team_id', 'in', teams.ids), ('role', 'in', roles), ('source', 'in', sources)])
        return self._sc_chat_has_account(rows.partner_id)

    @api.model
    def _sc_chat_is_therapist(self, user):
        user = user.sudo()
        return (any(user.has_group(xmlid) for xmlid in _TP_GROUPS)
                or bool(self._sc_chat_staff_rows(user.partner_id, THERAPIST_ROLES)))

    @api.model
    def _sc_chat_is_staff(self, user):
        user = user.sudo()
        return (self._sc_chat_is_therapist(user) or user.has_group(COACH_GROUP)
                or user.has_group(OFFICE_GROUP)
                or bool(self._sc_chat_staff_rows(user.partner_id, CHANNEL_ROLES + ('doctor',))))

    @api.model
    def _sc_chat_is_client(self, user):
        """A portal user who holds no clinic staff role (the client app's
        rule, ``res.users._sc_is_client``, without the role registry)."""
        user = user.sudo()
        return user.share and not user._is_public() and not self._sc_chat_is_staff(user)

    @api.model
    def _sc_chat_office(self):
        """The Fit Crew office: the active internal clinic administrators."""
        return self._sc_chat_group_users((OFFICE_GROUP,), internal_only=True).partner_id

    @api.model
    def _sc_chat_coach_contacts(self, user):
        rows = self._sc_chat_staff_rows(user.partner_id, COACH_ROLES)
        return self._sc_chat_team_staff(rows.team_id, THERAPIST_ROLES)

    @api.model
    def _sc_chat_therapist_contacts(self, user):
        rows = self._sc_chat_staff_rows(user.partner_id, THERAPIST_ROLES)
        coaches = self._sc_chat_team_staff(rows.team_id, COACH_ROLES)
        therapists = self._sc_chat_group_users(_TP_GROUPS).partner_id
        # Task 1231: the player / parent accounts of their teams' players.
        return coaches | therapists | self._sc_chat_family_partners(rows.team_id)

    @api.model
    def _sc_chat_client_contacts(self, user):
        """The staff of the client's bookings: none in the clinic (it does
        not know the appointment module); ``bemade_sports_clinic_bookings``
        answers."""
        return self.env['res.partner']

    @api.model
    def _sc_chat_family_contacts(self, user):
        """Task 1231: a player / parent account -> the therapists (therapist
        or head therapist, permanent rows) of the teams of the players it
        sees today (``res.users._sc_family_player_ids``: the age / consent
        rule). Never a coach."""
        if not user.share or not (user.has_group(FAMILY_PLAYER_GROUP) or user.has_group(FAMILY_PARENT_GROUP)):
            return self.env['res.partner']
        players = user._sc_family_player_ids()
        return self._sc_chat_team_staff(players.team_ids.filtered(self._sc_chat_team_active), THERAPIST_ROLES)

    @api.model
    def _sc_chat_family_partners(self, teams):
        """Task 1231: the family accounts (player / parent, today's rule) of
        the active players of ``teams`` — a therapist's contacts."""
        players = self.env['sports.patient'].sudo().search([('team_ids', 'in', teams.ids)]) if teams else None
        if not players:
            return self.env['res.partner']
        partners = players.partner_id.filtered(
            lambda p: any(u.active and u.share and u.has_group(FAMILY_PLAYER_GROUP) for u in p.user_ids))
        contacts = players.contact_ids.filtered(lambda c: c.partner_id and c.sc_parent_access)
        partners |= contacts.partner_id.filtered(
            lambda p: any(u.active and u.share and u.has_group(FAMILY_PARENT_GROUP) for u in p.user_ids))
        return partners

    @api.model
    def _pk_chat_contacts(self, user):
        contacts = super()._pk_chat_contacts(user)
        if not user or user._is_public():
            return contacts
        user = user.sudo()
        is_staff = self._sc_chat_is_staff(user)
        is_client = not is_staff and self._sc_chat_is_client(user)
        if not (is_staff or is_client):
            return contacts
        partners = self.env['res.partner'].sudo()
        if self._sc_chat_staff_rows(user.partner_id, COACH_ROLES):
            partners |= self._sc_chat_coach_contacts(user)
        if self._sc_chat_is_therapist(user):
            partners |= self._sc_chat_therapist_contacts(user)
        if is_client:
            partners |= self._sc_chat_client_contacts(user)
        partners |= self._sc_chat_family_contacts(user)
        partners |= self._sc_chat_office()
        return (contacts | partners.with_env(contacts.env)).filtered(lambda p: p != user.partner_id)

    # -----------------------------------------------------------------------
    # Team channels
    # -----------------------------------------------------------------------
    @api.model
    def _sc_chat_team_members(self, team):
        """``{partner_id: 'poster'}``: the team's coaches and therapists
        with an account, temporary coverage included."""
        rows = team.sudo().staff_ids.filtered(lambda row: row.role in CHANNEL_ROLES)
        return {partner.id: 'poster' for partner in self._sc_chat_has_account(rows.partner_id)}

    @api.model
    def _pk_chat_managed_channels(self):
        specs = list(super()._pk_chat_managed_channels())
        Team = self.env['sports.team'].sudo().with_context(active_test=False)
        team_ids = self.env.context.get(CTX_TEAM_IDS)
        domain = [('id', 'in', list(team_ids))] if team_ids is not None else []
        channels = self.env['discuss.channel'].sudo().with_context(active_test=False).search(
            [('pk_managed_key', '=like', SC_TEAM_KEY_PREFIX + '%')])
        existing = {channel.pk_managed_key: channel for channel in channels}
        for team in Team.search(domain):
            key = sc_team_key(team.id)
            name = team.name or key
            members = self._sc_chat_team_members(team) if self._sc_chat_team_active(team) else {}
            if members:
                specs.append({'key': key, 'name': name, 'app': SC_APP, 'members': members})
            elif key in existing:
                # Emptied (or archived) team: the channel stays, closed, with
                # its last members (its history stays readable).
                channel = existing[key]
                kept = {member.partner_id.id: member.pk_role or 'poster'
                        for member in channel.channel_member_ids if member.partner_id}
                specs.append({'key': key, 'name': name, 'app': SC_APP, 'members': kept,
                              'closed': True})
        return specs

    @api.model
    def _sc_chat_team_active(self, team):
        return team.active if 'active' in team._fields else True

    @api.model
    def _sc_chat_sync_teams(self, teams):
        """Sync the channels of ``teams`` (sudo; silent, idempotent)."""
        team_ids = [tid for tid in set(teams.ids) if tid]
        if not team_ids:
            return True
        kit = self.sudo().with_context(**{CTX_TEAM_IDS: tuple(team_ids)})
        for team_id in team_ids:
            kit._pk_chat_sync(sc_team_key(team_id))
        return True

    # -----------------------------------------------------------------------
    # No message text outside the app
    # -----------------------------------------------------------------------
    @api.model
    def _sc_chat_hides_text_for(self, user):
        """A Fit Crew user's chat e-mails carry no message text."""
        return bool(user) and self._pk_app(user) in SC_CHAT_APPS

    @api.model
    def _pk_chat_send(self, user, subject, template, values, record_name):
        if self._sc_chat_hides_text_for(user):
            values = dict(values)
            if 'messages' in values:
                values['messages'] = [dict(msg, text='') for msg in values['messages']]
            if 'rows' in values:
                env = self.with_context(lang=user.lang).env
                values['rows'] = [dict(row, excerpt=env._("New message") if row.get('count') == 1
                                       else env._("New messages")) for row in values['rows']]
            values['sc_chat_no_text'] = True
        return super()._pk_chat_send(user, subject, template, values, record_name)

    # -----------------------------------------------------------------------
    # One morning e-mail: the chat digest inside the clinic's summary
    # -----------------------------------------------------------------------
    @api.model
    def _pk_chat_digest_held(self, user, now):
        """Task 1802: the kit's digest waits while the morning summary is
        still due for ``user`` today: the summary will carry the rows."""
        return super()._pk_chat_digest_held(user, now) or bool(
            self.env['res.users'].sudo()._sc_morning_summary_holds(user, now))


class DiscussChannel(models.Model):
    _inherit = 'discuss.channel'

    def _sc_chat_is_fitcrew(self):
        """A Fit Crew conversation: a team channel, or a chat / group one of
        whose members is in a Fit Crew app."""
        self.ensure_one()
        if (self.pk_managed_key or '').startswith(SC_TEAM_KEY_PREFIX):
            return True
        kit = self.env['portal.kit']
        users = self.sudo().channel_member_ids.partner_id.user_ids.filtered('active')
        return any(kit._pk_app(user) in SC_CHAT_APPS for user in users)

    def _notify_by_web_push_prepare_payload(self, message, msg_vals=False, force_record_name=False):
        payload = super()._notify_by_web_push_prepare_payload(
            message, msg_vals=msg_vals, force_record_name=force_record_name)
        if self.channel_type in ('chat', 'group') and self._sc_chat_is_fitcrew():
            payload.setdefault('options', {})['body'] = self.env._("New message")
        return payload
