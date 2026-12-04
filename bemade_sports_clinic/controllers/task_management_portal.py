import logging
from odoo import http, fields, _
from odoo.exceptions import UserError, ValidationError
from odoo.http import request
from odoo.addons.portal.controllers.portal import CustomerPortal, pager
from .access_control_mixin import (
    AccessControlMixin, parse_portal_date, sc_deadline_in_past, sc_past_deadline_message,
)
from .app_shell import AppShellMixin, sc_app_page, sc_file_size
from ..models import sc_app_nav
from datetime import date, timedelta
from urllib.parse import quote, urlencode

import base64

import werkzeug.exceptions

from odoo.addons.bemade_portal_kit_activities.controllers.activities import PortalKitActivities

KIT_LIST_URL = '/my/app/activities'
# Task 1804: the old list's tabs on the kit's (« planned » is « upcoming »).
OLD_TABS = {'all': 'all', 'overdue': 'overdue', 'today': 'today', 'planned': 'upcoming',
            'upcoming': 'upcoming'}
# An attachment of a to-do (task 1804: the clinic's upload): 10 MB.
SC_ACTIVITY_ATTACHMENT_MAX = 10 * 1024 * 1024

_logger = logging.getLogger(__name__)



def _append_query(url, extra):
    """Append a query param to a URL WITHOUT breaking a #fragment.

    Tab return-URLs carry an anchor (…?player_id=7#activities); appending
    ?/&param after the fragment folds the param INTO the fragment, so the
    browser never activates the tab (candidate human-test finding,
    2026-07-10: adding an activity dumped the user back on the first tab).
    """
    base, _, frag = url.partition('#')
    sep = '&' if '?' in base else '?'
    return f'{base}{sep}{extra}' + (f'#{frag}' if frag else '')


class TaskManagementPortal(CustomerPortal, AccessControlMixin, AppShellMixin):
    """Controller for task management functionality in the portal"""

    # Access control methods now inherited from AccessControlMixin

    # ------------------------------------------------------------------
    # Assignee helpers (task 1402) — the single source of truth for who can
    # be assigned an activity from the portal, shared by the list page, the
    # create form, the edit form and both POST guards.
    # ------------------------------------------------------------------

    def _is_treatment_professional(self):
        """Whether the CURRENT user is a treatment professional — portal
        (group_portal_treatment_professional) or internal
        (group_sports_clinic_treatment_professional)."""
        user = request.env.user
        return (
            user.has_group('bemade_sports_clinic.group_portal_treatment_professional')
            or user.has_group('bemade_sports_clinic.group_sports_clinic_treatment_professional')
        )

    @staticmethod
    def _activity_team_access_domain(scope_teams, user=None):
        """The team-based access domain of the activities lists (task 1409 /
        1714). Task 1804: ``portal.kit``'s rule, request-free."""
        return request.env['portal.kit']._sc_activity_team_access_domain(scope_teams, user)

    def _sc_my_activities_domain(self, extra=None):
        """« My to-dos » (the kit's list, its badge, the dashboard's
        « À faire »): ``portal.kit._sc_my_activities_domain`` for the
        viewer, AND ``extra``."""
        env = request.env
        return env['portal.kit']._sc_my_activities_domain(env.user, extra)

    # ------------------------------------------------------------------
    # Task 1804: the list and the card are the kit's
    # (bemade_portal_kit_activities: /my/app/activities, /my/app/activities/<id>,
    # /my/app/activities/new); the old URLs redirect there.
    # ------------------------------------------------------------------
    @http.route(['/my/activities'], type='http', auth='user', website=True)
    @sc_app_page
    def view_activities(self, model=None, res_id=None, tab=None, **kw):
        """The old list: to the kit's (``tab=planned`` → ``upcoming``; the
        clock's ``sc_clock`` / ``sc_from`` kept). A record context
        (``model`` + ``res_id``) lands on that record's to-dos."""
        record_id = self._int_or_none(res_id)
        if model and record_id:
            url = {
                'sports.patient': '/my/player?player_id=%s&tab=activities' % record_id,
                'sports.team': '/my/team?team_id=%s&tab=activities' % record_id,
                'sports.event': '/my/event/activities?event_id=%s' % record_id,
            }.get(model)
            if url:
                return request.redirect(url, code=301)
        args = []
        if tab in OLD_TABS:
            args.append(('tab', OLD_TABS[tab]))
        for key in ('sc_clock', 'sc_from'):
            if kw.get(key):
                args.append((key, kw[key]))
        return request.redirect(KIT_LIST_URL + ('?' + urlencode(args) if args else ''), code=301)

    @staticmethod
    def _sc_activity_flash():
        env = request.env
        params = request.params
        return {
            'success': {
                'activity_created': env._("Activity created successfully."),
                'activity_updated': env._("Activity updated."),
            }.get(params.get('success')),
            'error': {
                'missing_fields': env._("Please fill in all required fields."),
                'invalid_user': env._("You cannot assign this activity to that user."),
                'not_allowed': env._("You cannot change this activity."),
                # Task 1744.
                'past_deadline': sc_past_deadline_message(env),
            }.get(params.get('error')),
        }

    @http.route(['/my/activity/create'], type='http', auth='user', website=True)
    @sc_app_page
    def create_activity_form(self, model=None, res_id=None, return_url=None, **kw):
        """The old create page: the kit's (same ``model`` / ``res_id`` /
        ``return_url``)."""
        args = [(key, value) for key, value in (('model', model), ('res_id', res_id),
                                                 ('return_url', self._safe_return_url(return_url, None)))
                if value]
        return request.redirect('/my/app/activities/new' + ('?' + urlencode(args) if args else ''), code=301)

    @http.route(['/my/player/activities'], type='http', auth='user', website=True)
    @sc_app_page
    def view_player_activities(self, player_id=None, team_id=None, **kw):
        """Back-compat redirect (task 1222).

        The player's activities (and its injuries') now live in an Activities
        tab on the player detail page, so this standalone page is retired. We
        keep the route and redirect to the player page's Activities tab anchor
        so old links/bookmarks/breadcrumbs keep working. Access is still gated
        via ``_check_access_to_patient`` (raises -> 403 for outsiders).
        """
        if not player_id:
            return request.redirect('/my/players')

        patient = self._check_access_to_patient(player_id)

        url = f'/my/player?player_id={patient.id}'
        if team_id:
            try:
                # Task 1577 review: a clinic admin's team context is kept
                # on any team; everyone else still needs a staff row.
                team = self._check_team_access(
                    team_id, check_staff=not self._is_clinic_admin())
                if team:
                    url += f'&team_id={team.id}'
            except UserError:
                pass

        return request.redirect(url + '#activities')

    @http.route(['/my/team/activities'], type='http', auth='user', website=True)
    @sc_app_page
    def view_team_activities(self, team_id=None, **kw):
        """Back-compat redirect (task 1804): the team page's to-dos tab.
        Access is still gated (raises -> 403 for outsiders)."""
        if not team_id:
            return request.redirect('/my/teams')
        team = self._check_team_access(team_id, check_staff=not self._is_clinic_admin())
        return request.redirect('/my/team?team_id=%s&tab=activities' % team.id)

    @http.route(['/my/injury/activities'], type='http', auth='user', website=True)
    @sc_app_page
    def view_injury_activities(self, injury_id=None, team_id=None, **kw):
        """Back-compat redirect (task 1409).

        Activities are scheduled on the PATIENT only; the per-injury
        activities page is retired. Old links/bookmarks land on the player
        page's Activities tab. Access is still gated via
        ``_check_access_to_injury`` (raises -> 403 for outsiders).
        """
        if not injury_id:
            return request.redirect('/my/players')

        injury = self._check_access_to_injury(injury_id)

        url = f'/my/player?player_id={injury.patient_id.id}'
        if team_id:
            try:
                # Task 1577 review: a clinic admin's team context is kept
                # on any team; everyone else still needs a staff row.
                team = self._check_team_access(
                    team_id, check_staff=not self._is_clinic_admin())
                if team:
                    url += f'&team_id={team.id}'
            except UserError:
                pass

        return request.redirect(url + '#activities')

    @http.route(['/my/event/activities'], type='http', auth='user', website=True)
    @sc_app_page
    def view_event_activities(self, event_id=None, **kw):
        """An event's to-dos (the kit's cards, task 1804) with the inline
        « Add »."""
        if not event_id:
            return request.redirect('/my/events')
        event = self._check_access_to_task_model('sports.event', event_id)
        activities = request.env['mail.activity'].search([
            ('res_model', '=', 'sports.event'), ('res_id', '=', event.id),
        ], order='date_deadline asc, id asc')
        return_url = '/my/event/activities?event_id=%s' % event.id
        values = {
            'event': event,
            'context_event': event,
            'activities': activities,
            'page_name': 'activities',
            'sc_activities_return': return_url,
            'assignable_users': self._activity_assignable_users_for(request.env.user),
            'pk_flash': self._sc_activity_flash(),
        }
        return self._sc_render('bemade_sports_clinic.sc_app_event_activities', values)

    @http.route(['/my/activity/save'], type='http', auth='user', website=True, methods=['POST'])
    def create_activity_submit(self, **post):
        """Process form submission to create a new activity"""
        model = post.get('model')
        res_id = post.get('res_id')
        
        # Validate model and res_id (task 1409: no injury target)
        valid_models = ['sports.patient', 'sports.team', 'sports.event']
        if model not in valid_models or not res_id:
            return request.redirect(KIT_LIST_URL)
            
        record = self._check_access_to_task_model(model, res_id)

        # Validate required fields. Task 1739 (owner 2026-11-02): no type
        # choice — every clinic activity is a To-Do (a posted
        # activity_type_id, e.g. from a stale page, is ignored).
        summary = post.get('summary')
        user_id = post.get('user_id')
        date_deadline = post.get('date_deadline')
        
        def _sanitize_return_url(val, default):
            if val and isinstance(val, str) and '&amp;' in val:
                val = val.replace('&amp;', '&')
            if not val or val in ('None', 'none', 'null', 'NULL'):
                return default
            # Task 1544: same-site paths only (was: any '/…', incl. '//host').
            return self._safe_return_url(val, default)

        default_return_url = KIT_LIST_URL
        if model == 'sports.patient':
            default_return_url = f'/my/player?player_id={int(res_id)}'
        elif model == 'sports.team':
            default_return_url = f'/my/team?team_id={int(res_id)}'
        elif model == 'sports.event':
            default_return_url = f'/my/event/{int(res_id)}'

        if not summary or not user_id or not date_deadline:
            return_url = _sanitize_return_url(post.get('return_url'), default_return_url)
            return request.redirect(_append_query(return_url, 'error=missing_fields'))
            
        # Check if the assigned user is valid: membership in the requester's
        # per-actor list (task 1500 — self is always in it, a TP gets all
        # TPs + coaches, a coach the staff of their own teams). Server-side
        # re-check, never trust the dropdown.
        try:
            assigned_user = request.env['res.users'].browse(int(user_id))
        except ValueError:
            assigned_user = request.env['res.users']
        if assigned_user not in self._activity_assignable_users_for(request.env.user):
            return_url = _sanitize_return_url(post.get('return_url'), default_return_url)
            return request.redirect(_append_query(return_url, 'error=invalid_user'))
            
        # Create the activity
        # Get model ID. sudo(): only the two PORTAL groups hold an ir.model
        # read ACL, so an internal TP would 403 here (task 1402); the model
        # name was already validated against valid_models above, so this
        # resolves a whitelisted name to an id and nothing more.
        model_id = request.env['ir.model'].sudo().search([('model', '=', model)], limit=1).id
        if not model_id:
            return_url = _sanitize_return_url(post.get('return_url'), default_return_url)
            return request.redirect(_append_query(return_url, 'error=invalid_model'))
            
        deadline = parse_portal_date(date_deadline)  # task 1640
        # Task 1744: never a due date in the past.
        if sc_deadline_in_past(deadline):
            return_url = _sanitize_return_url(post.get('return_url'), default_return_url)
            return request.redirect(_append_query(return_url, 'error=past_deadline'))
        vals = {
            'activity_type_id': request.env['mail.activity']._sc_todo_type().id,
            'summary': summary,
            'note': post.get('note', ''),
            'user_id': int(user_id),
            'date_deadline': deadline,
            'res_model_id': model_id,
            'res_id': int(res_id),
        }
        
        # Create activity using sudo to bypass notification access issues for portal users
        # This is safe because we've already validated all inputs and access permissions above
        activity = request.env['mail.activity'].sudo().create(vals)
        
        # Redirect to the return URL or activities page, preserving optional team context
        return_url = _sanitize_return_url(post.get('return_url'), default_return_url)

        # For player activities, ensure team_id is not lost when coming
        # from a team-aware context. If a team_id was posted but is missing from
        # return_url, append it.
        if model == 'sports.patient':
            team_id = post.get('team_id')
            if team_id and 'team_id=' not in return_url:
                return_url = _append_query(return_url, f'team_id={int(team_id)}')
            # Same for the clinic nav context (task 1410), re-validated.
            return_url = self._with_clinic(return_url, self._clinic_context(post))

        return request.redirect(_append_query(return_url, 'success=activity_created'))
    
    def _sc_activity_refused(self, post):
        """Task 1589: an act refused by ``_activity_act_access`` — back to the
        page it was posted from (same-site paths only) or the list."""
        return_url = self._safe_return_url(post.get('return_url'), None) or KIT_LIST_URL
        return request.redirect(_append_query(return_url, 'error=not_allowed'))

    @http.route(['/my/activity/reschedule'], type='http', auth='user', website=True, methods=['POST'])
    def reschedule_activity(self, **post):
        """Reschedule an activity to a new date (``new_deadline``). Task
        1804: kept for a post from an old page; the app reschedules on the
        kit card's due date (edited in place, as since task 1736 r1)."""
        activity_id = post.get('activity_id')
        if not activity_id:
            return request.redirect(KIT_LIST_URL)
            
        activity = request.env['mail.activity'].browse(int(activity_id))
        
        if not activity.exists():
            return request.redirect(KIT_LIST_URL)
        # Task 1589: whoever may act on the activity may reschedule it (was:
        # the assignee only), then sudo() (coaches: read-only ACL).
        if not self._activity_act_access(activity):
            return self._sc_activity_refused(post)

        new_deadline = post.get('new_deadline')
        if not new_deadline:
            return request.redirect(KIT_LIST_URL)
        # Task 1744: parsed like the other routes (task 1640); never a NEW
        # due date in the past.
        try:
            new_deadline = parse_portal_date(new_deadline)
        except ValidationError:
            new_deadline = False
        if not new_deadline or sc_deadline_in_past(new_deadline, activity.date_deadline):
            return_url = self._safe_return_url(post.get('return_url'), KIT_LIST_URL)
            return request.redirect(_append_query(
                return_url, 'error=past_deadline' if new_deadline else 'error=missing_fields'))

        activity.sudo().write({'date_deadline': new_deadline})
        # Task 1804: back to the page it was posted from, else the card.
        return_url = self._safe_return_url(post.get('return_url'), None) \
            or '/my/app/activities/%s' % activity.id
        return request.redirect(_append_query(return_url, 'success=activity_updated'))
    
    @http.route(['/my/activity/<int:activity_id>/edit'], type='http', auth='user', website=True)
    @sc_app_page
    def edit_activity_form(self, activity_id, **kw):
        """Task 1541 / 1804: an old link — the kit's card (edited in place)."""
        return request.redirect('/my/app/activities/%s' % int(activity_id), code=301)

    @http.route(['/my/activity/<int:activity_id>/attachment/<int:attachment_id>'],
                type='http', auth='user', methods=['GET'])
    def download_activity_attachment(self, activity_id, attachment_id, **kw):
        """Task 1586: download one attachment of an activity. Whoever may open
        the activity (``_activity_view_access``) may download its attachments;
        anyone else — and any attachment not of this activity — gets a 404.
        No access token: the URL grants nothing on its own."""
        activity = request.env['mail.activity'].browse(activity_id)
        if not activity.exists() or not self._activity_view_access(activity):
            raise request.not_found()
        attachment = request.env['ir.attachment'].sudo().browse(attachment_id)
        if not attachment.exists() or attachment not in self._activity_attachments(activity):
            raise request.not_found()
        stream = request.env['ir.binary']._get_stream_from(attachment)
        return stream.get_response(as_attachment=True)

    @http.route(['/my/activity/<int:activity_id>/popout'], type='http', auth='user', website=True,
                methods=['GET'])
    def activity_detail_popout(self, activity_id, **kw):
        """Task 1736 r1 (owner 2026-11-01): the body of an activity card's
        details popout — the page's read-only details (related record,
        dates, creator, note, attachments), fetched on every open. Same gate
        as the page (``_activity_view_access``): anyone else gets a 404.
        The page (/my/activity/<id>) stays for deep links and notifications."""
        activity = request.env['mail.activity'].browse(activity_id)
        if not activity.exists() or not self._activity_view_access(activity):
            raise request.not_found()
        today = fields.Date.context_today(request.env.user)
        deadline = activity.sudo().date_deadline
        return request.render('bemade_sports_clinic.sc_activity_popout', {
            'activity': activity,
            'act_links': self._sc_activity_related(activity),
            'act_state': 'overdue' if deadline < today else ('today' if deadline == today else 'planned'),
            'attachments': self._activity_attachments(activity),
            # Task 1804: the kit's « Created by » (« Created automatically »
            # for the system's).
            'act_creator': request.env['portal.kit'].pk_activity_created_by(activity),
            'sc_file_size': lambda size: sc_file_size(size, request.env),
        })

    @http.route(['/my/activity/<int:activity_id>/attachment/upload'], type='http', auth='user',
                website=True, methods=['POST'])
    def upload_activity_attachment(self, activity_id, attachment=None, return_url=None, **kw):
        """Task 1804: attach a file to a to-do (the kit's card page). Whoever
        may act on it (``_activity_act_access``) may; anyone else gets a
        404. sudo() after that check: coaches have no ir.attachment write on
        mail.activity. Back to the card (or ``return_url``)."""
        activity = request.env['mail.activity'].browse(activity_id)
        if not activity.exists() or not self._activity_act_access(activity):
            raise request.not_found()
        back = self._safe_return_url(return_url, None) or '/my/app/activities/%s' % activity.id
        upload = attachment if hasattr(attachment, 'read') else None
        data = upload.read() if upload else b''
        error = None
        if not data:
            error = request.env._("Please fill in all required fields.")
        elif len(data) > SC_ACTIVITY_ATTACHMENT_MAX:
            error = request.env._("The file is too large (10 MB maximum).")
        if error:
            request.session['notification'] = {'type': 'danger', 'title': '', 'message': error}
            return request.redirect(back)
        request.env['ir.attachment'].sudo().create({
            'name': upload.filename or 'file',
            'datas': base64.b64encode(data),
            'res_model': 'mail.activity',
            'res_id': activity.id,
            'mimetype': upload.content_type or None,
        })
        request.session['notification'] = {
            'type': 'success', 'title': '', 'message': request.env._("File attached.")}
        return request.redirect(back)

    @http.route(['/my/activity/<int:activity_id>'], type='http', auth='user', website=True)
    @sc_app_page
    def view_activity_detail(self, activity_id, **kw):
        """Task 1804: an old link (notifications, bookmarks) — the kit's
        card."""
        return request.redirect('/my/app/activities/%s' % int(activity_id), code=301)


class ScKitActivities(PortalKitActivities):
    """Task 1804: the clinic's touches on the kit's to-do list.

    * from the app bar clock (``?sc_clock=1``): the Overdue tab when there
      are overdue to-dos, else All (an explicit ``tab`` wins) — task 1592;
    * the clock's way back (``sc_from``, task 1622) is kept by the tab
      links (the page's return URL: ``sc_app_nav``)."""

    @http.route()
    def pk_activity_page_list(self, tab=None, **kw):
        kit = request.env['portal.kit']
        if kw.get('sc_clock') and tab not in ('all', 'overdue', 'today', 'upcoming') \
                and kit._pk_activities_active():
            tab = 'overdue' if kit.pk_activity_groups()['overdue'] else 'all'
        response = super().pk_activity_page_list(tab=tab, **kw)
        origin = sc_app_nav.clock_origin(kw.get('sc_from'))
        qcontext = getattr(response, 'qcontext', None)
        if origin and isinstance(qcontext, dict) and qcontext.get('pk_activity_tabs'):
            suffix = '&sc_from=' + quote(origin, safe='')
            qcontext['pk_activity_tabs'] = [(key, label, url + suffix)
                                            for key, label, url in qcontext['pk_activity_tabs']]
        return response
