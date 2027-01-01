# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: the « assigned to you » e-mail of a portal assignee.

Odoo's ``action_notify`` sends a portal assignee a notice without a View
button (``res.partner`` is not a ``portal.mixin``). For an assignee who is a
SHARE user in an app with the to-dos on, the kit sends its own short e-mail
instead (same subject, a button to the card in the app), or nothing when
their « To-dos assigned to me » mode is « Never ». Every other assignee goes
through ``super()``.

Task 5647: in mode « Each », the assignee's phone too (Web Push) when push
is available (``portal.kit._pk_push_available()``, the pwa addon) and their
phone switch of the kind is on: the summary, who assigned it and the due
date, never the note; a tap opens the card. The context key ``pk_activity_quiet`` (the undo's
restore) sends nothing at all.

Task 5696: the due date in the assignee's language, « 4 déc. 2026 »
(the kit's ``pk_format_date``, kit 1.25).
"""
from odoo import SUPERUSER_ID, api, fields, models
from odoo.tools import html2plaintext, is_html_empty
from odoo.tools.misc import get_lang

from odoo.addons.bemade_portal_kit.tools import pk_format_date

from .portal_kit import KIND_ASSIGNED

# The installed app's icon (bemade_portal_kit_pwa serves it; push is only
# available with that addon).
PK_PUSH_ICON = '/my/app/icon/icon-192.png'


class MailActivity(models.Model):
    _inherit = 'mail.activity'

    # Task 1874: « Completed » (the user's done to-dos). Who completed the
    # to-do and the « done » message Odoo posted (it holds the to-do's
    # files once done). Set by ``_action_done``; backfilled at 1.9.
    pk_done_user_id = fields.Many2one('res.users', string='Completed by', ondelete='set null', index=True,
                                      readonly=True, copy=False)
    pk_done_message_id = fields.Many2one('mail.message', string='Done message', ondelete='set null',
                                         readonly=True, copy=False)
    pk_done_attachment_ids = fields.Many2many('ir.attachment', string='Done files',
                                              related='pk_done_message_id.attachment_ids', readonly=True)

    def _action_done(self, feedback=False, attachment_ids=None):
        """Task 1874: record who completed each to-do and its done message.
        One activity at a time, so each message is known for sure."""
        if len(self) > 1:
            messages = self.env['mail.message']
            next_activities = self.env['mail.activity']
            for activity in self:
                done, chained = activity._action_done(feedback=feedback, attachment_ids=attachment_ids)
                messages |= done
                next_activities |= chained
            return messages, next_activities
        messages, next_activities = super()._action_done(feedback=feedback, attachment_ids=attachment_ids)
        done = self.sudo().with_context(active_test=False).exists()
        if done:
            done.with_context(mail_activity_quick_update=True).write({
                'pk_done_user_id': self.env.uid,
                'pk_done_message_id': messages[:1].id,
            })
        return messages, next_activities

    @api.model
    def _pk_done_backfill(self):
        """Task 1874 (1.9 upgrade): the done message and who completed the
        to-dos done before 1.9. Conservative: a mismatch could show a file
        on the wrong to-do.

        * The message: on the same record, of the same type, an « activity »
          message posted within a day of the done date, the closest to the
          last write; kept only when the to-do has ONE such candidate and the
          message matches no other to-do.
        * Who: that message's author (their user); without a message, the
          last writer when that write was the done (same day) and was not
          the superuser (a later upgrade rewrites old rows as it).
        Idempotent; returns how many to-dos got a completer."""
        cr = self.env.cr
        subtype = self.env.ref('mail.mt_activities', raise_if_not_found=False)
        cr.execute("""
            WITH cand AS (
                SELECT a.id AS activity_id, msg.id AS message_id
                  FROM mail_activity a
                  JOIN mail_message msg
                    ON msg.model = a.res_model AND msg.res_id = a.res_id
                   AND msg.mail_activity_type_id = a.activity_type_id
                   AND (%(subtype)s IS NULL OR msg.subtype_id = %(subtype)s)
                   AND msg.create_date::date BETWEEN a.date_done - 1 AND a.date_done + 1
                 WHERE a.active IS NOT TRUE AND a.date_done IS NOT NULL AND a.pk_done_message_id IS NULL
                   AND NOT EXISTS (SELECT 1 FROM mail_activity o WHERE o.pk_done_message_id = msg.id)
            ), uniq AS (
                SELECT activity_id, min(message_id) AS message_id
                  FROM cand
                 WHERE message_id IN (SELECT message_id FROM cand GROUP BY message_id HAVING count(*) = 1)
                 GROUP BY activity_id
                HAVING count(*) = 1
            )
            UPDATE mail_activity act
               SET pk_done_message_id = uniq.message_id
              FROM uniq
             WHERE act.id = uniq.activity_id
        """, {'subtype': subtype.id if subtype else None})
        cr.execute("""
            UPDATE mail_activity act
               SET pk_done_user_id = (
                   SELECT u.id FROM res_users u
                    WHERE u.partner_id = msg.author_id
                    ORDER BY u.active DESC, u.id LIMIT 1)
              FROM mail_message msg
             WHERE msg.id = act.pk_done_message_id
               AND act.active IS NOT TRUE AND act.pk_done_user_id IS NULL
        """)
        count = cr.rowcount
        cr.execute("""
            UPDATE mail_activity
               SET pk_done_user_id = write_uid
             WHERE active IS NOT TRUE AND date_done IS NOT NULL
               AND pk_done_user_id IS NULL AND pk_done_message_id IS NULL
               AND write_uid IS NOT NULL AND write_uid != %s
               AND write_date::date BETWEEN date_done - 1 AND date_done + 1
        """, [SUPERUSER_ID])
        count += cr.rowcount
        self.invalidate_model(['pk_done_user_id', 'pk_done_message_id'])
        return count

    def _pk_kit_notified(self):
        """The activities whose assignee the kit e-mails (or silences)."""
        kit = self.env['portal.kit'].sudo()
        kit_acts = self.browse()
        for activity in self:
            user = activity.sudo().user_id
            if not user or not user.share or not user.active or not activity.res_model:
                continue
            if not kit._pk_activities_on_for(user):
                continue
            # The card must open for them: the activity is in their domain.
            if not kit.with_user(user).pk_activity_get(activity.id, user):
                continue
            kit_acts |= activity
        return kit_acts

    def action_notify(self):
        if self.env.context.get('pk_activity_quiet'):
            return None
        kit_acts = self._pk_kit_notified()
        for activity in kit_acts:
            user = activity.sudo().user_id
            if user._pk_notification_mode(KIND_ASSIGNED) == 'each':
                activity._pk_activity_mail_assigned(user)
                activity._pk_activity_push_assigned(user)
        rest = self - kit_acts
        if rest:
            return super(MailActivity, rest).action_notify()
        return None

    def _pk_activity_assigner(self):
        """Who assigned it: the user who triggered the notice, unless the
        system did."""
        user = self.env.user
        if user._is_superuser() or user == self.env.ref('base.public_user') or (
                user.partner_id == self.env.ref('base.partner_root', raise_if_not_found=False)):
            return ''
        return user.name or ''

    def _pk_activity_mail_assigned(self, user):
        """The kit's e-mail to ``user`` for this activity (sudo
        ``mail.mail``), in their language."""
        self.ensure_one()
        assigner = self._pk_activity_assigner()
        env = self.with_context(lang=user.lang).env
        activity = self.with_env(env).sudo()
        summary = activity.summary or activity.activity_type_id.name or ''
        subject = env._('"%(activity_name)s: %(summary)s" assigned to you',
                        activity_name=activity.res_name, summary=summary)
        base = env['ir.config_parameter'].sudo().get_param('web.base.url') or ''
        body = env['ir.qweb']._render('bemade_portal_kit_activities.pk_activity_mail_assigned', {
            'user': user,
            'summary': summary,
            'assigner': assigner,
            'deadline': pk_format_date(env, activity.date_deadline, lang=get_lang(env).code),
            'note': '' if is_html_empty(activity.note) else html2plaintext(activity.note or '').strip(),
            'url': base.rstrip('/') + '/my/app/activities/%s' % activity.id,
        })
        company = user.company_id or env.company
        html = env['mail.render.mixin']._render_encapsulate('mail.mail_notification_light', body, add_context={
            'company': company,
            'model_description': env._("To-do"),
            'record_name': summary,
        })
        email_from = company.partner_id.email_formatted or env['ir.mail_server']._get_default_from_address()
        return env['mail.mail'].sudo().create({
            'subject': subject,
            'body_html': html,
            'email_from': email_from,
            'recipient_ids': [(4, user.partner_id.id)],
            'auto_delete': True,
        })

    def _pk_activity_push_payload(self, user):
        """The Web Push payload for ``user`` (their language): the
        summary, who assigned it and the due date; never the note."""
        self.ensure_one()
        assigner = self._pk_activity_assigner()
        env = self.with_context(lang=user.lang).env
        activity = self.with_env(env).sudo()
        deadline = pk_format_date(env, activity.date_deadline, lang=get_lang(env).code)
        if assigner:
            body = env._("From %(assigner)s · due %(date)s", assigner=assigner, date=deadline)
        else:
            body = env._("Due %(date)s", date=deadline)
        return {
            'title': activity.summary or activity.activity_type_id.name or env._("To-do"),
            'options': {
                'body': body,
                'icon': PK_PUSH_ICON,
                'tag': 'pk-activity-%s' % activity.id,
                'data': {
                    'pk_url': '/my/app/activities/%s' % activity.id,
                    'model': 'mail.activity',
                    'res_id': activity.id,
                },
            },
        }

    def _pk_activity_push_assigned(self, user):
        """Push this activity to ``user``'s devices when push is
        available and their phone switch of the kind is on. Returns whether
        a push went out."""
        self.ensure_one()
        if not self.env['portal.kit'].sudo()._pk_push_available():
            return False
        if not user._pk_notification_push(KIND_ASSIGNED):
            return False
        thread = self.env['mail.thread'].sudo()
        devices, private_key, public_key = thread._web_push_get_partners_parameters(user.partner_id.ids)
        if not devices:
            return False
        payload = thread._web_push_truncate_payload(self._pk_activity_push_payload(user))
        thread._web_push_send_notification(devices, private_key, public_key, payload=payload)
        return True
