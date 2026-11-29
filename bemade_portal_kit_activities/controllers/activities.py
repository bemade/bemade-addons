# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: the to-dos' pages and routes (``auth='user'``; all answer 404
while the to-dos are off for the viewer's app,
``portal.kit._pk_activities_active()``).

* ``GET  /my/app/activities?tab=``            the list (All / Overdue / Today / Upcoming)
* ``GET  /my/app/activities/<id>``            the card (the e-mail's link)
* ``GET  /my/app/activities/new``             the create form (``model``, ``res_id``, ``return_url``)
* ``POST /my/app/activities/create``          creates a To-Do
* ``POST /my/app/activities/<id>/done``       ``feedback`` (optional)
* ``POST /my/app/activities/<id>/delete``     with « Undo »
* ``POST /my/app/activities/restore/<token>`` the undo
* ``GET  /my/app/activities/count``           ``{count}`` (overdue + today), JSON

A to-do outside the viewer's ``_pk_activity_domain`` answers 404; an act of
a non-actor (``_pk_activity_can_act``) 403. Reads and writes go through
``sudo()`` after those checks (no access right on ``mail.activity`` is
granted). The POST routes answer a redirect with a toast (the kit's form
guard, fetch mode); a refused form comes back with an error toast.
"""
import uuid
from urllib.parse import urlencode, urlsplit

import werkzeug.exceptions

from odoo import fields, http
from odoo.exceptions import ValidationError
from odoo.http import request
from odoo.tools import html2plaintext, plaintext2html

from odoo.addons.bemade_portal_kit.controllers.pk_shell import PortalKitShell
from odoo.addons.bemade_portal_kit.tools import pk_parse_date

from ..models.portal_kit import TABS

LIST_URL = '/my/app/activities'
UNDO_KEY = 'pk_activity_undo'
UNDO_MAX = 10
SUMMARY_MAX = 200
NOTE_MAX = 4000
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

    def _pk_activity_card_values(self, activity, today):
        """What a card renders (the list's and the page's)."""
        kit = request.env['portal.kit']
        can_act = kit._pk_activity_can_act(activity.with_env(request.env))
        assignable = kit.pk_activity_assignable(activity.with_env(request.env)) if can_act else None
        return {
            'activity': activity,
            'state': kit.pk_activity_state(activity, today),
            'can_act': can_act,
            # Reassign only when there is someone else to pick.
            'assignees': assignable if assignable and (assignable - request.env.user) else None,
            'link': kit._pk_activity_record_link(activity.with_env(request.env)),
            'created_by': kit.pk_activity_created_by(activity),
            'mine': activity.user_id == request.env.user,
        }

    def _pk_activity_common(self, values):
        today = request.env['portal.kit'].pk_activity_today(request.env.user)
        values.update({
            'pk_activity_today': today,
            'pk_activity_today_str': fields.Date.to_string(today),
            'pk_activity_card': lambda activity: self._pk_activity_card_values(activity, today),
            'pk_activity_note_text': lambda activity: html2plaintext(activity.note or '').strip(),
        })
        return values

    # ------------------------------------------------------------------
    # Pages
    # ------------------------------------------------------------------
    @http.route([LIST_URL], type='http', auth='user', website=True, sitemap=False)
    def pk_activity_page_list(self, tab=None, **kw):
        self._pk_activity_guard()
        kit = request.env['portal.kit']
        groups = kit.pk_activity_groups()
        tab = tab if tab in TABS else 'all'
        labels = {'all': request.env._("All"), 'overdue': request.env._("Overdue"),
                  'today': request.env._("Today"), 'upcoming': request.env._("Upcoming")}
        values = self._prepare_portal_layout_values()
        values.update({
            'pk_activity_tab': tab,
            'pk_activity_tabs': [(key, labels[key], '%s?tab=%s' % (LIST_URL, key)) for key in TABS],
            'pk_activity_counts': {key: len(groups[key]) for key in TABS},
            'pk_activities': groups[tab],
            'pk_activity_return_url': '%s?tab=%s' % (LIST_URL, tab),
            'pk_activity_new_url': '/my/app/activities/new?' + urlencode({'return_url': '%s?tab=%s' % (LIST_URL, tab)}),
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
            'pk_activity_return_url': self._pk_activity_return(return_url),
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
        # sudo keeps the uid: the done message is the user's.
        activity.action_feedback(feedback=feedback or False)
        self._pk_activity_notify(request.env._("To-do done."))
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
        activity.unlink()
        token = uuid.uuid4().hex
        stored = dict(request.session.get(UNDO_KEY) or {})
        stored[token] = vals
        request.session[UNDO_KEY] = dict(list(stored.items())[-UNDO_MAX:])
        self._pk_offer_undo(request.env._("To-do deleted."), '/my/app/activities/restore/%s' % token)
        return request.redirect(self._pk_activity_return(return_url), code=303)

    @http.route(['/my/app/activities/restore/<string:token>'], type='http', auth='user', website=True,
                methods=['POST'], sitemap=False)
    def pk_activity_restore(self, token, **kw):
        """The undo of a delete: the same to-do again (its fields and
        creator), quietly: no e-mail, no message. The values are the
        session's (never the client's)."""
        self._pk_activity_guard()
        stored = dict(request.session.get(UNDO_KEY) or {})
        vals = stored.pop(token, None)
        request.session[UNDO_KEY] = stored
        if not vals:
            return request.redirect(LIST_URL, code=303)
        vals = dict(vals)
        env = request.env
        creator = env['res.users'].sudo().browse(vals.pop('create_uid', None) or env.uid).exists()
        Activity = env['mail.activity'].with_user(creator or env.user).sudo().with_context(
            mail_activity_quick_update=True, pk_activity_quiet=True)
        activity = Activity.create(vals)
        self._pk_activity_notify(env._("To-do restored."))
        # Back to the page the toast was on (the list it was deleted from).
        back = urlsplit(request.httprequest.referrer or '')
        url = back.path + ('?' + back.query if back.query else '') if back.path else ''
        if not url.startswith('/my/app/activities') and env['portal.kit'].pk_activity_get(activity.id):
            url = '/my/app/activities/%s' % activity.id
        return request.redirect(self._pk_activity_return(url), code=303)
