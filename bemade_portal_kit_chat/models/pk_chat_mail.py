# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5516: the chat's e-mails, driven by each user's notification
preferences (kit 1.17).

* « each » (cron every 5 minutes): for each member of a chat / group, the
  comment messages newer than ``max(seen, already e-mailed, the unread
  separator)``, not their own, older than ``PK_CHAT_MAIL_DELAY`` (10
  minutes; a conversation read in the meantime is not mailed), that the
  member's mode for the message's kind is « each » for: ONE e-mail per
  conversation, then ``pk_emailed_message_id`` moves past them.
* « digest » (cron hourly): at 07:00 in the user's time (or the first run
  after), once per day (``pk_digest_date``), one e-mail listing every
  unread conversation of a kind in « digest » mode; nothing when nothing
  is unread.
* « off »: nothing.
* Task 5546: a message sent to the member's phone (Web Push, up to
  ``pk_pushed_message_id``) is not « each » e-mailed; the digest ignores the
  phone (owner decision).
* Task 5566: in a closed managed channel, a message newer than the closing
  (``pk_closed_message_id``) is neither e-mailed nor counted in a digest;
  the ones before it keep their normal e-mail and digest.
* Task 5520: a reader sees another reader's name as the alias
  (``_pk_chat_author_for``), in each e-mail and in the digest.
* Task 5590 (version 1.6): a consumer's own e-mail can carry the digest.
  ``_pk_chat_digest_held(user, now)`` (hook, default False) skips the user
  on this run without marking them (asked again next run);
  ``pk_chat_digest_rows(user, text=True)`` the rows the digest would list
  (``text=False``: no excerpt); ``pk_chat_digest_done(user, now)`` marks
  the user's local today (``pk_digest_date``); the template
  ``pk_chat_digest_section`` is the rows table the digest e-mail embeds.
  Contract: hold while your send is pending, ``done`` after it, release
  if you will not send. A user held forever and never marked done gets
  no chat digest: the consumer's responsibility.

Kinds: a direct chat's messages are ``chat.direct``; in a group a message
without parent is ``chat.announcement``, a reply ``chat.reply`` (a poster
or normal member hears every reply; a reader the replies to a message they
replied to or wrote).
"""
import logging
from datetime import timedelta

import pytz

from odoo import api, fields, models

from .discuss_channel import PK_CHAT_TYPES
from .portal_kit import KIND_ANNOUNCEMENT, KIND_DIRECT, KIND_REPLY
from .pk_chat_data import pk_chat_excerpt, pk_chat_tz

_logger = logging.getLogger(__name__)

PK_CHAT_MAIL_DELAY = timedelta(minutes=10)
PK_CHAT_DIGEST_HOUR = 7


class PortalKit(models.AbstractModel):
    _inherit = 'portal.kit'

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @api.model
    def _pk_chat_mail_members(self):
        """Every member (sudo) of an active chat / group whose partner has
        an active user."""
        return self.env['discuss.channel.member'].sudo().search([
            ('channel_id.channel_type', 'in', PK_CHAT_TYPES),
            ('channel_id.active', '=', True),
            ('partner_id.user_ids.active', '=', True),
        ])

    @api.model
    def _pk_chat_user(self, member):
        return member.partner_id.user_ids.filtered('active')[:1]

    @api.model
    def _pk_chat_kind(self, member, message):
        """The kind of ``message`` for ``member``, or None when the member
        is not told about it (a reader and someone else's thread)."""
        if member.channel_id.channel_type == 'chat':
            return KIND_DIRECT
        if not message.parent_id:
            return KIND_ANNOUNCEMENT
        if member.pk_role != 'reader':
            return KIND_REPLY
        parent = message.parent_id
        partner = member.partner_id
        if parent.author_id == partner:
            return KIND_REPLY
        mine = self.env['mail.message'].sudo().search_count([
            ('model', '=', 'discuss.channel'), ('res_id', '=', member.channel_id.id),
            ('parent_id', '=', parent.id), ('author_id', '=', partner.id)], limit=1)
        return KIND_REPLY if mine else None

    @api.model
    def _pk_chat_floor(self, member):
        return max(member.seen_message_id.id or 0, member.pk_emailed_message_id.id or 0,
                   (member.new_message_separator or 1) - 1)

    @api.model
    def _pk_chat_url(self, channel=None):
        base = self.env['ir.config_parameter'].sudo().get_param('web.base.url') or ''
        path = '/my/app/conversations' + ('/%s' % channel.id if channel else '')
        return base.rstrip('/') + path

    @api.model
    def _pk_chat_send(self, user, subject, template, values, record_name):
        """One e-mail to ``user``: ``template`` (QWeb) in the light layout,
        in the user's language. A plain ``mail.mail`` (internal users who
        chose a mode get an e-mail too, not an inbox notice)."""
        env = self.with_context(lang=user.lang).env
        body = env['ir.qweb']._render(template, dict(values, user=user))
        company = user.company_id or env.company
        html = env['mail.render.mixin']._render_encapsulate('mail.mail_notification_light', body, add_context={
            'company': company,
            'model_description': env._("conversation"),
            'record_name': record_name,
        })
        email_from = company.partner_id.email_formatted or env['ir.mail_server']._get_default_from_address()
        return env['mail.mail'].sudo().create({
            'subject': subject,
            'body_html': html,
            'email_from': email_from,
            'recipient_ids': [(4, user.partner_id.id)],
            'auto_delete': True,
        })

    # ------------------------------------------------------------------
    # « each »
    # ------------------------------------------------------------------
    @api.model
    def _pk_chat_cron_each(self, now=None):
        now = now or fields.Datetime.now()
        cutoff = now - PK_CHAT_MAIL_DELAY
        sent = 0
        for member in self._pk_chat_mail_members():
            user = self._pk_chat_user(member)
            if not user:
                continue
            channel = member.channel_id
            messages = self._pk_chat_comments(channel, [
                ('id', '>', self._pk_chat_floor(member)), ('date', '<=', cutoff)], order='id asc')
            if not messages:
                continue
            pushed = member.pk_pushed_message_id.id or 0
            mail = messages.filtered(
                lambda m: m.author_id != member.partner_id
                and m.id > pushed  # task 5546: on the phone already
                and not channel._pk_chat_after_close(m)  # task 5566
                and (kind := self._pk_chat_kind(member, m))
                and user._pk_notification_mode(kind) == 'each')
            if mail:
                with self.env.cr.savepoint():
                    self._pk_chat_mail_each(user, member, mail)
                sent += 1
            member.pk_emailed_message_id = messages[-1]
        return sent

    @api.model
    def _pk_chat_mail_each(self, user, member, messages):
        env = self.with_context(lang=user.lang).env
        kit = env['portal.kit']
        title = kit._pk_chat_title(member)
        subject = env._("New messages: %s", title) if len(messages) > 1 else env._("New message: %s", title)
        return self._pk_chat_send(user, subject, 'bemade_portal_kit_chat.pk_chat_mail_each', {
            'title': title,
            'messages': [{'author': kit._pk_chat_author_for(member, m.author_id)[0],
                          'text': pk_chat_excerpt(m.body, 600),
                          'reply_to': kit._pk_chat_author_for(member, m.parent_id.author_id)[0]
                          if m.parent_id else ''} for m in messages],
            'url': self._pk_chat_url(member.channel_id),
        }, title)

    # ------------------------------------------------------------------
    # « digest »
    # ------------------------------------------------------------------
    @api.model
    def _pk_chat_member_kinds(self, member):
        if member.channel_id.channel_type == 'chat':
            return (KIND_DIRECT,)
        return (KIND_ANNOUNCEMENT, KIND_REPLY)

    @api.model
    def _pk_chat_digest_count(self, member):
        """The member's unread messages for the digest: all of them, but in
        a closed channel only those up to the closing (task 5566)."""
        channel = member.channel_id.sudo()
        if not channel.pk_closed or member.message_unread_counter <= 0:
            return member.message_unread_counter
        return self.env['mail.message'].sudo().search_count([
            ('model', '=', 'discuss.channel'), ('res_id', '=', channel.id),
            ('message_type', 'not in', ('notification', 'user_notification')),
            ('id', '>=', member.new_message_separator or 0),
            ('id', '<=', channel.pk_closed_message_id.id or 0)])

    @api.model
    def _pk_chat_digest_held(self, user, now):
        """Hook (task 5590): True when a consumer carries ``user``'s digest
        in its own e-mail today, or has not decided yet: the kit's digest
        cron skips the user on this run WITHOUT marking them, and asks
        again on the next hourly run. ``now``: the run's naive UTC time.
        Default: False (the kit sends its digest)."""
        return False

    @api.model
    def _pk_chat_user_members(self, user, members=None):
        """``user``'s members (sudo) among ``members`` (default: every
        member the e-mails consider), as the digest groups them."""
        members = self._pk_chat_mail_members() if members is None else members
        return members.filtered(lambda m: m.partner_id == user.partner_id and self._pk_chat_user(m) == user)

    @api.model
    def _pk_chat_local_date(self, user, now):
        return pytz.utc.localize(now).astimezone(pk_chat_tz(self.env, user)).date()

    @api.model
    def _pk_chat_digest_rows(self, user, members, text=True):
        kit = self.sudo().with_context(lang=user.lang)
        rows = []
        for member in members:
            count = kit._pk_chat_digest_count(member)
            if count <= 0:
                continue
            if not any(user._pk_notification_mode(kind) == 'digest' for kind in kit._pk_chat_member_kinds(member)):
                continue
            channel = member.channel_id.sudo()
            before_close = [('id', '<=', channel.pk_closed_message_id.id or 0)] if channel.pk_closed else []
            last = kit._pk_chat_comments(channel, before_close, limit=1)
            row = {
                'title': kit._pk_chat_title(member),
                'count': count,
                'author': kit._pk_chat_author_for(member, last.author_id)[0],
                'url': kit._pk_chat_url(member.channel_id),
            }
            if text:
                row['excerpt'] = pk_chat_excerpt(last.body)
            rows.append(row)
        return rows

    @api.model
    def pk_chat_digest_rows(self, user, text=True):
        """Public (task 5590): ``[{title, count, author, excerpt, url}]``,
        exactly the rows the kit's digest would list for ``user`` now, in
        the user's language: the conversations with unread messages whose
        kind is in « digest » mode, closed-channel rule (5566) and reader
        alias (5520) applied. ``text=False`` leaves out ``excerpt`` (no
        message text). ``[]``: nothing to list."""
        return self._pk_chat_digest_rows(user, self._pk_chat_user_members(user), text=text)

    @api.model
    def pk_chat_digest_done(self, user, now=None):
        """Public (task 5590): ``user``'s digest is done for their local
        today (``now`` naive UTC, default now; the user's tz, else the
        company's): the kit's digest skips them that day. A consumer calls
        it once its own e-mail has carried the rows."""
        today = self._pk_chat_local_date(user, now or fields.Datetime.now())
        self._pk_chat_user_members(user).write({'pk_digest_date': today})

    @api.model
    def _pk_chat_cron_digest(self, now=None):
        now = now or fields.Datetime.now()
        sent = 0
        members_by_user = {}
        for member in self._pk_chat_mail_members():
            user = self._pk_chat_user(member)
            if user:
                members_by_user.setdefault(user, self.env['discuss.channel.member'].sudo())
                members_by_user[user] |= member
        for user, members in members_by_user.items():
            tz = pk_chat_tz(self.env, user)
            local = pytz.utc.localize(now).astimezone(tz)
            if local.hour < PK_CHAT_DIGEST_HOUR:
                continue
            if self._pk_chat_digest_held(user, now):  # task 5590: a consumer carries it
                continue
            today = local.date()
            if any(member.pk_digest_date == today for member in members):
                continue
            rows = self._pk_chat_digest_rows(user, members)
            members.write({'pk_digest_date': today})
            if not rows:
                continue
            env = self.with_context(lang=user.lang).env
            with self.env.cr.savepoint():
                self._pk_chat_send(user, env._("Your unread conversations"), 'bemade_portal_kit_chat.pk_chat_mail_digest', {
                    'rows': rows, 'url': self._pk_chat_url(),
                }, env._("Your conversations"))
            sent += 1
        return sent
