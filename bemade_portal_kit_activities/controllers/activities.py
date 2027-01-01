# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: the to-dos' pages and routes (``auth='user'``; all answer 404
while the to-dos are off for the viewer's app,
``portal.kit._pk_activities_active()``).

* ``GET  /my/app/activities?tab=``            the list (All / Overdue / Today / Upcoming;
  task 1874: ``done`` = « Completed », the fifth tab, read-only (no « Add »),
  ``more=<n>``: n pages of ``DONE_PAGE``)
* ``GET  /my/app/activities/<id>``            the card (the e-mail's link)
* ``GET  /my/app/activities/new``             the create form (``model``, ``res_id``, ``return_url``)
* ``POST /my/app/activities/create``          creates a To-Do
* ``POST /my/app/activities/<id>/done``       ``feedback`` (optional), with « Undo »
* ``POST /my/app/activities/<id>/delete``     with « Undo »
* ``POST /my/app/activities/<id>/postpone``   ``when`` = tomorrow | week | date (+ ``date``), with « Undo »
* ``POST /my/app/activities/restore/<token>`` the undo (of a done, a delete or a postpone)
* ``GET  /my/app/activities/count``           ``{count}`` (overdue + today), JSON

A to-do outside the viewer's ``_pk_activity_view_domain`` answers 404; an act of
a non-actor (``_pk_activity_can_act``) 403. Reads and writes go through
``sudo()`` after those checks (no access right on ``mail.activity`` is
granted). The POST routes answer a redirect with a toast (the kit's form
guard, fetch mode); a refused form comes back with an error toast.
"""
import time
import uuid
from datetime import timedelta
from urllib.parse import parse_qsl, urlencode, urlsplit

import werkzeug.exceptions

from odoo import fields, http
from odoo.fields import Command
from odoo.exceptions import ValidationError
from odoo.http import request
from odoo.tools import html2plaintext, plaintext2html
from odoo.tools.misc import clean_context

from odoo.addons.bemade_portal_kit.controllers.pk_shell import PortalKitShell
from odoo.addons.bemade_portal_kit.tools import pk_format_date, pk_parse_date

from ..models.portal_kit import DONE_TAB, TABS

LIST_URL = '/my/app/activities'
# Review round 1 of task 5691: the list row whose quick edit opens on load.
OPEN_PARAM = 'pk_activity_open'
UNDO_KEY = 'pk_activity_undo'
UNDO_MAX = 10
# An undo token lives in the user's session, once, for this many seconds.
UNDO_TTL = 15 * 60
SUMMARY_MAX = 200
NOTE_MAX = 4000
# Task 5690: « Postpone »'s shortcuts, in days from the user's today.
POSTPONE_DAYS = {'tomorrow': 1, 'week': 7}
# Task 1874: « Completed » shows this many done to-dos per « Show more ».
DONE_PAGE = 30
DONE_MORE_MAX = 100
RESTORED_FIELDS = ('summary', 'note', 'date_deadline', 'user_id', 'res_model_id', 'res_id', 'activity_type_id')


class PortalKitActivities(PortalKitShell):

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _pk_activity_guard():
        if not request.env['portal.kit']._pk_activities_active():
            raise werkzeug.exceptions.NotFound()

    @classmethod
    def _pk_activity_or_404(cls, activity_id):
        cls._pk_activity_guard()
        activity = request.env['portal.kit'].pk_activity_get(activity_id)
        if not activity:
            raise werkzeug.exceptions.NotFound()
        return activity

    @staticmethod
    def _pk_activity_actor_or_403(activity):
        if not request.env['portal.kit']._pk_activity_can_act(activity.with_env(request.env)):
            raise werkzeug.exceptions.Forbidden()

    @staticmethod
    def _pk_activity_notify(message, tone='success'):
        request.session['notification'] = {
            'type': 'danger' if tone == 'error' else 'success', 'title': '', 'message': message}

    def _pk_activity_return(self, value, fallback=LIST_URL):
        return self._pk_safe_url(value, fallback)

    @staticmethod
    def _pk_activity_file_count(activity, cache):
        """Task 5691: the number of files of ``activity`` (the list row's
        chip). Counted once for the whole list: the first row asks for every
        to-do fetched with it (its prefetch set), in one query per source."""
        if activity.id not in cache:
            batch = activity.browse(activity._prefetch_ids) | activity
            cache.update(request.env['portal.kit'].pk_attachment_counts(batch))
        return cache.get(activity.id, 0)

    @staticmethod
    def _pk_activity_files(activity, cache):
        """Review round 1 of task 5691: the files of ``activity`` for the
        list's quick edit, fetched once for the whole list (its prefetch
        set, as the chip's counts)."""
        if activity.id not in cache:
            batch = activity.browse(activity._prefetch_ids) | activity
            cache.update(request.env['portal.kit'].pk_attachments_by_record(batch))
        return cache.get(activity.id, request.env['ir.attachment'].sudo())

    @staticmethod
    def _pk_activity_files_back(activity, current_url):
        """Where the list's quick-edit files forms come back to: the page
        (``current_url``) with ``pk_activity_open=<id>``, so that row's quick
        edit opens again with its files (and its 📎 chip) up to date. ''
        without a page URL (the kit's referrer fallback)."""
        if not current_url:
            return ''
        parts = urlsplit(current_url)
        query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True)
                 if key != OPEN_PARAM]
        query.append((OPEN_PARAM, str(activity.id)))
        return '%s?%s' % (parts.path, urlencode(query))

    def _pk_activity_card_values(self, activity, today, file_counts=None):
        """What a card renders (the list's and the page's)."""
        kit = request.env['portal.kit']
        can_act = kit._pk_activity_can_act(activity.with_env(request.env))
        assignable = kit.pk_activity_assignable(activity.with_env(request.env)) if can_act else None
        links = [link for link in kit._pk_activity_record_links(activity.with_env(request.env)) or [] if link]
        return {
            'activity': activity,
            'state': kit.pk_activity_state(activity, today),
            'can_act': can_act,
            # Reassign only when there is someone else to pick.
            'assignees': assignable if assignable and (assignable - request.env.user) else None,
            # Task 5693: every linked record (the card page); ``link`` is
            # the first (a list row), kept for templates that read it.
            'links': links,
            'link': links[0] if links else None,
            'created_by': kit.pk_activity_created_by(activity),
            'mine': activity.user_id == request.env.user,
            # Task 5696: the dates in the viewer's language (« 4 déc. 2026 »,
            # kit 1.25), the same string a deadline save echoes.
            'deadline': pk_format_date(request.env, activity.date_deadline),
            'created_on': pk_format_date(request.env, activity.create_date),
            # Task 5691: the list row's « 📎 N » chip.
            'file_count': self._pk_activity_file_count(
                activity, file_counts if file_counts is not None else {}),
            # Review round 1 of task 5691: a list row's quick edit opens on
            # load after its files forms (``_pk_activity_files_back``).
            'open': can_act and request.httprequest.args.get(OPEN_PARAM) == str(activity.id),
        }

    def _pk_activity_common(self, values):
        today = request.env['portal.kit'].pk_activity_today(request.env.user)
        file_counts = {}
        files = {}
        values.update({
            'pk_activity_today': today,
            'pk_activity_today_str': fields.Date.to_string(today),
            'pk_activity_card': lambda activity: self._pk_activity_card_values(activity, today, file_counts),
            'pk_activity_note_text': lambda activity: html2plaintext(activity.note or '').strip(),
            'pk_activity_files': lambda activity: self._pk_activity_files(activity, files),
            'pk_activity_files_back': self._pk_activity_files_back,
        })
        return values

    @staticmethod
    def _pk_activity_done_undo_urls():
        """Task 1874: ``{activity id: restore URL}`` of the « Done » undo
        tokens still alive in the user's session (read, not used: the
        existing undo, ``UNDO_TTL``)."""
        now = time.time()
        urls = {}
        for token, payload in (request.session.get(UNDO_KEY) or {}).items():
            if (isinstance(payload, dict) and payload.get('kind') == 'done'
                    and payload.get('uid') == request.env.uid
                    and now - (payload.get('ts') or 0) <= UNDO_TTL and payload.get('activity_id')):
                urls[payload['activity_id']] = '/my/app/activities/restore/%s' % token
        return urls

    def _pk_activity_done_rows(self, more):
        """Task 1874: « Completed »'s rows (``more`` pages of ``DONE_PAGE``,
        the newest done first) and whether there are more."""
        env = request.env
        kit = env['portal.kit']
        limit = DONE_PAGE * more
        found = kit.pk_activity_done_search(env.user, limit=limit + 1)
        activities = found[:limit]
        files = kit.pk_attachments_by_record(activities) if activities else {}
        undo = self._pk_activity_done_undo_urls()
        rows = []
        for activity in activities:
            links = [link for link in kit._pk_activity_record_links(activity.with_env(env)) or [] if link]
            done_by = activity.pk_done_user_id
            rows.append({
                'activity': activity,
                'title': activity.summary or activity.activity_type_id.name or '',
                'done_on': pk_format_date(env, activity.date_done),
                'done_by': done_by.name if done_by else '',
                'by_me': done_by == env.user,
                'assignee': activity.user_id.name if activity.user_id and activity.user_id != env.user else '',
                'feedback': (activity.feedback or '').strip(),
                'links': links,
                'files': [{
                    'name': att.name or '',
                    'url': '/my/app/attachment/mail.activity/%s/%s' % (activity.id, att.id),
                } for att in files.get(activity.id) or ()],
                'undo_url': undo.get(activity.id),
            })
        return rows, len(found) > limit

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------
    @http.route([LIST_URL], type='http', auth='user', website=True, sitemap=False)
    def pk_activity_page_list(self, tab=None, **kw):
        self._pk_activity_guard()
        kit = request.env['portal.kit']
        groups = kit.pk_activity_groups()
        tab = tab if tab in TABS or tab == DONE_TAB else 'all'
        labels = {'all': request.env._("All"), 'overdue': request.env._("Overdue"),
                  'today': request.env._("Today"), 'upcoming': request.env._("Upcoming"),
                  DONE_TAB: request.env._("Completed")}
        values = self._prepare_portal_layout_values()
        if tab == DONE_TAB:
            try:
                more = min(max(int(kw.get('more') or 1), 1), DONE_MORE_MAX)
            except (TypeError, ValueError):
                more = 1
            rows, has_more = self._pk_activity_done_rows(more)
            values.update({
                'pk_activity_done_rows': rows,
                'pk_activity_done_more_url': '%s?tab=%s&more=%s' % (LIST_URL, DONE_TAB, more + 1)
                if has_more else None,
            })
        values.update({
            'pk_activity_tab': tab,
            # Task 1874 (owner review 2026-12-22): « Completed » is the fifth
            # tab, without a count (pk_activity_counts has no key for it).
            'pk_activity_tabs': [(key, labels[key], '%s?tab=%s' % (LIST_URL, key)) for key in TABS + (DONE_TAB,)],
            'pk_activity_counts': {key: len(groups[key]) for key in TABS},
            'pk_activities': groups[tab] if tab in TABS else groups['all'].browse(),
            'pk_activity_return_url': '%s?tab=%s' % (LIST_URL, tab),
            # Task 5695: no return_url, so a create from the list opens the new card.
            # Task 1874: none on « Completed » (read-only, no « Add »).
            'pk_activity_new_url': '/my/app/activities/new' if tab != DONE_TAB else None,
        })
        return self._pk_page('bemade_portal_kit_activities.pk_activity_page_list', self._pk_activity_common(values))

    @http.route(['/my/app/activities/<int:activity_id>'], type='http', auth='user', website=True, sitemap=False)
    def pk_activity_page_card(self, activity_id, **kw):
        activity = self._pk_activity_or_404(activity_id)
        values = self._prepare_portal_layout_values()
        values.update({
            'pk_activity': activity,
            'pk_title': activity.summary or activity.activity_type_id.name or '',
            'pk_activity_return_url': LIST_URL,
        })
        return self._pk_page('bemade_portal_kit_activities.pk_activity_page_card', self._pk_activity_common(values))

    @http.route(['/my/app/activities/new'], type='http', auth='user', website=True, sitemap=False)
    def pk_activity_page_new(self, model=None, res_id=None, return_url=None, **kw):
        self._pk_activity_guard()
        kit = request.env['portal.kit']
        if not self._pk_activity_target(model, res_id):
            raise werkzeug.exceptions.NotFound()
        assignable = kit.pk_activity_assignable()
        values = self._prepare_portal_layout_values()
        values.update({
            'pk_activity_model': model or '',
            'pk_activity_res_id': res_id or '',
            # Task 5695: only a link's own (safe) return_url; empty = the
            # list on Cancel, the new card after the create.
            'pk_activity_return_url': self._pk_activity_return(return_url, ''),
            'pk_activity_list_url': LIST_URL,
            'pk_activity_assignees': assignable if assignable - request.env.user else None,
        })
        return self._pk_page('bemade_portal_kit_activities.pk_activity_page_new', self._pk_activity_common(values))

    # ------------------------------------------------------------------
    # JSON
    # ------------------------------------------------------------------
    @http.route(['/my/app/activities/count'], type='http', auth='user', methods=['GET'], multilang=False,
                sitemap=False, readonly=True)
    def pk_activity_count(self, **kw):
        self._pk_activity_guard()
        response = request.make_json_response({'count': request.env['portal.kit'].pk_activity_count()})
        response.headers['Cache-Control'] = 'no-store'
        return response

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------
    @staticmethod
    def _pk_activity_target(model, res_id):
        """The record a new to-do of the current user attaches to (sudo), or
        None (refused)."""
        env = request.env
        if model:
            if model not in env or not res_id:
                return None
            try:
                res_id = int(res_id)
            except (TypeError, ValueError):
                return None
        else:
            res_id = None
        record = env['portal.kit']._pk_activity_create_on(env.user, model or None, res_id)
        return record.sudo().exists() if record else None

    @http.route(['/my/app/activities/create'], type='http', auth='user', website=True, methods=['POST'],
                sitemap=False)
    def pk_activity_create(self, summary='', date_deadline='', user_id=None, note='', model=None, res_id=None,
                           return_url=None, **kw):
        self._pk_activity_guard()
        env = request.env
        kit = env['portal.kit']
        record = self._pk_activity_target(model, res_id)
        if not record:
            raise werkzeug.exceptions.NotFound()
        form_url = '/my/app/activities/new?' + urlencode({
            key: value for key, value in (('model', model), ('res_id', res_id), ('return_url', return_url))
            if value})
        summary = (summary or '').strip()[:SUMMARY_MAX]
        try:
            day = pk_parse_date(date_deadline)
            if not summary or not day:
                raise ValidationError(env._("Please fill in all required fields."))
            if day < kit.pk_activity_today(env.user):
                raise ValidationError(env._("The due date cannot be in the past."))
            try:
                assignee = env['res.users'].browse(int(user_id)) if user_id else env.user
            except (TypeError, ValueError):
                assignee = env['res.users']
            if assignee not in kit.pk_activity_assignable():
                raise ValidationError(env._("You cannot assign this activity to that user."))
        except ValidationError as error:
            self._pk_activity_notify(error.args[0], 'error')
            return request.redirect(form_url, code=303)
        todo_type = env.ref('mail.mail_activity_data_todo')
        Activity = env['mail.activity'].sudo()
        if assignee == env.user:
            Activity = Activity.with_context(mail_activity_quick_update=True)
        note = (note or '').strip()[:NOTE_MAX]
        activity = Activity.create({
            'res_model_id': env['ir.model']._get_id(record._name),
            'res_id': record.id,
            'activity_type_id': todo_type.id,
            'summary': summary,
            'note': plaintext2html(note) if note else False,
            'user_id': assignee.id,
            'date_deadline': day,
        })
        self._pk_activity_notify(env._("To-do created."))
        # Task 5695: back where the create link came from (a record's page),
        # when it said so; an unsafe return_url counts as absent.
        back = self._pk_activity_return(return_url, None)
        if back:
            return request.redirect(back, code=303)
        if kit.pk_activity_get(activity.id):
            return request.redirect('/my/app/activities/%s' % activity.id, code=303)
        return request.redirect(self._pk_activity_return(return_url), code=303)

    # ------------------------------------------------------------------
    # Done, delete, undo
    # ------------------------------------------------------------------
    @http.route(['/my/app/activities/<int:activity_id>/done'], type='http', auth='user', website=True,
                methods=['POST'], sitemap=False)
    def pk_activity_done(self, activity_id, feedback='', return_url=None, **kw):
        activity = self._pk_activity_or_404(activity_id)
        self._pk_activity_actor_or_403(activity)
        feedback = (feedback or '').strip()[:NOTE_MAX]
        # Task 5698: what the undo needs to put it back as it was. Odoo moves
        # the to-do's own attachments onto the done message.
        attachments = request.env['ir.attachment'].sudo().search(
            [('res_model', '=', 'mail.activity'), ('res_id', '=', activity.id)])
        undo = {
            'kind': 'done',
            'activity_id': activity.id,
            'feedback': activity.feedback or False,
            'attachment_ids': attachments.ids,
        }
        # sudo keeps the uid: the done message is the user's (action_feedback,
        # with the next activities it may chain).
        messages, next_activities = activity.with_context(
            clean_context(activity.env.context))._action_done(feedback=feedback or False)
        undo.update(message_ids=messages.ids, next_ids=next_activities.ids)
        token = self._pk_activity_store_undo(undo)
        self._pk_offer_undo(request.env._("To-do done."), '/my/app/activities/restore/%s' % token)
        return request.redirect(self._pk_activity_return(return_url), code=303)

    @http.route(['/my/app/activities/<int:activity_id>/delete'], type='http', auth='user', website=True,
                methods=['POST'], sitemap=False)
    def pk_activity_delete(self, activity_id, return_url=None, **kw):
        activity = self._pk_activity_or_404(activity_id)
        self._pk_activity_actor_or_403(activity)
        vals = {}
        for name in RESTORED_FIELDS:
            value = activity[name]
            field = activity._fields[name]
            if field.type == 'many2one':
                value = value.id
            elif field.type == 'date':
                value = fields.Date.to_string(value)
            elif field.type == 'html':
                value = str(value) if value else False
            vals[name] = value
        vals['create_uid'] = activity.create_uid.id
        # Task 5691: its files are detached (purged once the undo has
        # expired), the undo puts them back on the re-created to-do.
        kit = request.env['portal.kit']
        files = kit.pk_attachment_detach(activity, kit.pk_attachments_of(activity))
        activity.unlink()
        token = self._pk_activity_store_undo({'kind': 'delete', 'vals': vals, 'files': files})
        self._pk_offer_undo(request.env._("To-do deleted."), '/my/app/activities/restore/%s' % token)
        return request.redirect(self._pk_activity_return(return_url), code=303)

    @http.route(['/my/app/activities/<int:activity_id>/postpone'], type='http', auth='user', website=True,
                methods=['POST'], sitemap=False)
    def pk_activity_postpone(self, activity_id, when=None, date=None, return_url=None, **kw):
        """Task 5690: a new due date in one tap, counted from the user's
        today (their time zone): ``tomorrow``, ``week`` (+ 7 days) or
        ``date`` (the picked ``date``, not in the past), with « Undo »."""
        activity = self._pk_activity_or_404(activity_id)
        self._pk_activity_actor_or_403(activity)
        if when not in POSTPONE_DAYS and when != 'date':
            raise werkzeug.exceptions.BadRequest()
        env = request.env
        back = self._pk_activity_return(return_url)
        today = env['portal.kit'].pk_activity_today(env.user)
        try:
            if when == 'date':
                day = pk_parse_date(date)
                if not day:
                    raise ValidationError(env._("Please choose a date."))
                if day < today:
                    raise ValidationError(env._("The due date cannot be in the past."))
            else:
                day = today + timedelta(days=POSTPONE_DAYS[when])
        except ValidationError as error:
            self._pk_activity_notify(error.args[0], 'error')
            return request.redirect(back, code=303)
        undo = {
            'kind': 'postpone',
            'activity_id': activity.id,
            'date_deadline': fields.Date.to_string(activity.date_deadline),
        }
        activity.with_context(mail_activity_quick_update=True).write({'date_deadline': day})
        token = self._pk_activity_store_undo(undo)
        self._pk_offer_undo(env._("To-do postponed to %s.", pk_format_date(env, day)),
                            '/my/app/activities/restore/%s' % token)
        return request.redirect(back, code=303)

    @staticmethod
    def _pk_activity_store_undo(payload):
        """Keep ``payload`` in the session under a new single-use token (the
        last ``UNDO_MAX``, ``UNDO_TTL`` seconds); return the token."""
        token = uuid.uuid4().hex
        stored = dict(request.session.get(UNDO_KEY) or {})
        stored[token] = dict(payload, uid=request.env.uid, ts=time.time())
        request.session[UNDO_KEY] = dict(list(stored.items())[-UNDO_MAX:])
        return token

    @staticmethod
    def _pk_activity_pop_undo(token):
        """The payload of ``token`` (removed: single use), or None when it is
        unknown, another user's or expired."""
        stored = dict(request.session.get(UNDO_KEY) or {})
        payload = stored.pop(token, None)
        now = time.time()
        # Drop the expired ones on the way.
        request.session[UNDO_KEY] = {
            key: value for key, value in stored.items()
            if isinstance(value, dict) and now - (value.get('ts') or 0) <= UNDO_TTL}
        if (not isinstance(payload, dict) or payload.get('uid') != request.env.uid
                or now - (payload.get('ts') or 0) > UNDO_TTL):
            return None
        return payload

    def _pk_activity_undo_delete(self, payload):
        """The same to-do again (its fields and creator, task 5691 its
        files), quietly: no e-mail, no message."""
        vals = dict(payload.get('vals') or {})
        if not vals:
            return None
        env = request.env
        creator = env['res.users'].sudo().browse(vals.pop('create_uid', None) or env.uid).exists()
        Activity = env['mail.activity'].with_user(creator or env.user).sudo().with_context(
            mail_activity_quick_update=True, pk_activity_quiet=True)
        activity = Activity.create(vals)
        # Task 5691: its files back on it.
        env['portal.kit'].pk_attachment_reattach(payload.get('files'), activity)
        return activity

    def _pk_activity_undo_done(self, payload):
        """Task 5698: the done to-do open again, as it was: the same record
        (assignee, due date, note, type, linked record, creator untouched),
        its attachments back on it, the done message and any activity it
        chained removed. Only for someone who may act on it."""
        env = request.env
        activity = env['mail.activity'].sudo().with_context(active_test=False).browse(
            payload.get('activity_id')).exists()
        if not activity or activity.active:
            return None
        self._pk_activity_actor_or_403(activity)
        attachments = env['ir.attachment'].sudo().browse(payload.get('attachment_ids') or []).exists()
        messages = env['mail.message'].sudo().browse(payload.get('message_ids') or []).exists()
        if attachments:
            # Off the message first: unlinking it deletes the attachments it owns.
            messages.write({'attachment_ids': [Command.unlink(att.id) for att in attachments]})
            attachments.write({'res_model': 'mail.activity', 'res_id': activity.id})
        messages.unlink()
        env['mail.activity'].sudo().browse(payload.get('next_ids') or []).exists().unlink()
        activity.with_context(mail_activity_quick_update=True, pk_activity_quiet=True).write({
            'active': True, 'feedback': payload.get('feedback') or False, 'pk_done_user_id': False})
        return activity

    def _pk_activity_undo_postpone(self, payload):
        """Task 5690: the due date the to-do had before « Postpone ». Only
        for someone who may act on it."""
        activity = request.env['mail.activity'].sudo().browse(payload.get('activity_id')).exists()
        day = payload.get('date_deadline')
        if not activity or not day:
            return None
        self._pk_activity_actor_or_403(activity)
        activity.with_context(mail_activity_quick_update=True, pk_activity_quiet=True).write({'date_deadline': day})
        return activity

    @http.route(['/my/app/activities/restore/<string:token>'], type='http', auth='user', website=True,
                methods=['POST'], sitemap=False)
    def pk_activity_restore(self, token, **kw):
        """The undo of a done, a delete or a postpone (a single-use token of the user's
        session, ``UNDO_TTL`` seconds; the values are the session's, never
        the client's)."""
        self._pk_activity_guard()
        payload = self._pk_activity_pop_undo(token)
        kind = (payload or {}).get('kind')
        handler = {'done': self._pk_activity_undo_done, 'delete': self._pk_activity_undo_delete,
                   'postpone': self._pk_activity_undo_postpone}.get(kind)
        activity = handler(payload) if handler else None
        if not activity:
            return request.redirect(LIST_URL, code=303)
        env = request.env
        self._pk_activity_notify(env._("Due date restored.") if kind == 'postpone' else env._("To-do restored."))
        # Back to the page the toast was on (the list it was deleted from).
        back = urlsplit(request.httprequest.referrer or '')
        url = back.path + ('?' + back.query if back.query else '') if back.path else ''
        # Task 5690: a postponed to-do never left its page (a record's too).
        if kind == 'postpone' and url:
            return request.redirect(self._pk_activity_return(url), code=303)
        if not url.startswith('/my/app/activities') and env['portal.kit'].pk_activity_get(activity.id):
            url = '/my/app/activities/%s' % activity.id
        return request.redirect(self._pk_activity_return(url), code=303)
