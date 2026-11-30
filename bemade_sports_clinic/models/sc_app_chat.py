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
no text), and no separate kit digest that day:

* ``sc_chat_digest_rows(user)``: the rows the kit's digest would build for
  ``user`` (conversations with unread messages whose kind is in « digest »
  mode, closed-channel rule included). It relies on the kit's internals
  ``_pk_chat_mail_members``, ``_pk_chat_user``, ``_pk_chat_digest_count``,
  ``_pk_chat_member_kinds``, ``_pk_chat_comments``, ``_pk_chat_title``,
  ``_pk_chat_author_for`` and ``_pk_chat_url`` (kit chat 1.5);
* once the summary is SENT, every chat member of the user gets
  ``pk_digest_date`` = today (the kit's own « done today » mark): the kit's
  digest skips the user for the day;
* until the clinic has decided for the day, the kit's digest cron
  (``_pk_chat_cron_digest``) leaves out the users the summary will be
  sent to (``res.users._sc_morning_summary_holds``), through the members
  list it reads (``_pk_chat_mail_members``, filtered only inside that
  cron). A user whose summary is off, a client, an empty briefing that is
  suppressed, or a user past the summary's window: the kit's digest,
  unchanged.

Toolkit item (filed by the coordinator): a kit hook by which a consumer
claims a user's digest rows for its own e-mail would replace both
overrides.
"""
import pytz

from odoo import api, fields, models

from odoo.addons.bemade_portal_kit_chat.models.pk_chat_data import pk_chat_tz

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
COACH_GROUP = 'bemade_sports_clinic.group_portal_team_coach'
# Context key: the team ids whose channel spec is wanted (a targeted sync).
CTX_TEAM_IDS = 'sc_chat_team_ids'
# Context key: set while the kit's digest cron runs (its « now »).
CTX_DIGEST_NOW = 'sc_chat_digest_now'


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
        return coaches | therapists

    @api.model
    def _sc_chat_client_contacts(self, user):
        """The staff of the client's bookings: none in the clinic (it does
        not know the appointment module); ``bemade_sports_clinic_bookings``
        answers."""
        return self.env['res.partner']

    @api.model
    def _sc_chat_family_contacts(self, user):
        """#1231: parents -> their child's team staff, adult players -> their
        team staff. Those roles have no group yet: nobody."""
        return self.env['res.partner']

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
    def _sc_chat_user_members(self, user, members=None):
        """``user``'s chat members as the kit's digest groups them."""
        members = self._pk_chat_mail_members() if members is None else members
        return members.filtered(lambda m: self._pk_chat_user(m) == user)

    @api.model
    def sc_chat_digest_rows(self, user, members=None):
        """``[{title, count, author, url}]``: the kit's digest rows for
        ``user`` (no excerpt, no text), in the user's language."""
        kit = self.sudo().with_context(lang=user.lang)
        rows = []
        for member in kit._sc_chat_user_members(user, members):
            count = kit._pk_chat_digest_count(member)
            if count <= 0:
                continue
            if not any(user._pk_notification_mode(kind) == 'digest' for kind in kit._pk_chat_member_kinds(member)):
                continue
            channel = member.channel_id.sudo()
            before_close = [('id', '<=', channel.pk_closed_message_id.id or 0)] if channel.pk_closed else []
            last = kit._pk_chat_comments(channel, before_close, limit=1)
            rows.append({
                'title': kit._pk_chat_title(member),
                'count': count,
                'author': kit._pk_chat_author_for(member, last.author_id)[0] if last else '',
                'url': kit._pk_chat_url(channel),
            })
        return rows

    @api.model
    def sc_chat_digest_done(self, user, now, members=None):
        """The summary carried the chat digest: every chat member of
        ``user`` is marked done today (the kit's ``pk_digest_date``, in the
        kit's time zone for the user), so the kit's digest skips them."""
        today = pytz.utc.localize(now).astimezone(pk_chat_tz(self.env, user)).date()
        self.sudo()._sc_chat_user_members(user, members).write({'pk_digest_date': today})

    @api.model
    def _pk_chat_cron_digest(self, now=None):
        now = now or fields.Datetime.now()
        return super(SportsClinicChat, self.with_context(**{CTX_DIGEST_NOW: now}))._pk_chat_cron_digest(now=now)

    @api.model
    def _pk_chat_mail_members(self):
        members = super()._pk_chat_mail_members()
        now = self.env.context.get(CTX_DIGEST_NOW)
        if not now or not members:
            return members
        held = self.env['res.users'].sudo()._sc_morning_summary_holds(
            members.partner_id.user_ids.filtered('active'), now)
        if not held:
            return members
        return members.filtered(lambda m: self._pk_chat_user(m) not in held)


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
