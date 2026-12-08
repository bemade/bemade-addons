# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5357 (P3b2): the kit's style guide, ``/pk/styleguide``.

Every generic component of the shell with the kit's neutral slots, for the
developers building on the kit (internal users only: a portal user gets a
404). ``?theme=dark`` renders the dark theme; the page needs no script.
Task 5199 (P4a): it also answers read fragments (``X-Pk-Fragments``): its
stats carry the key ``page:styleguide:stats``.
Task 5345 (P3c2): it is drawn on the kit's app layout (``pk_app_layout``)
with the neutral brand and synthetic navigation, user and component values.
Task 5654: its « Lazy sheet » loads ``/pk/styleguide/sheet/body``
(``PortalKitApp._pk_sheet_body_response``) on the viewer's first activity:
an autosave island, an edit card open on load and fragments, to try a lazy
body that behaves like an inline one.
Task 5655 (kit 1.23): its « Calendar first view » section draws the
calendar with this week's synthetic events (``pk_sg_calendar_events``) as
the server's first view, then FullCalendar from the synthetic feed
``/pk/styleguide/calendar-feed``; and an empty week.
Task 5739 (kit 1.30): ``/pk/styleguide/fields`` draws a card of autosave
fields, each drawn by the server before the shell scripts mount it;
``?read=1`` the same values read-only (the first-paint baseline).
"""
import json
from datetime import date, datetime, time, timedelta

import pytz
from werkzeug.exceptions import NotFound

from odoo import _, http
from odoo.exceptions import MissingError
from odoo.http import request

from ..tools import PK_ATTACHMENT_MAX, pk_file_size, pk_format_date, pk_size_mb
from .pk_app import PortalKitApp, pk_render_helpers

THEMES = ('light', 'dark')
SG_FEED = '/pk/styleguide/calendar-feed'


def pk_sg_calendar_events(monday, tz):
    """Synthetic events of the week of ``monday`` (times local to ``tz``,
    sent as UTC ISO strings, as a consumer's feed sends them)."""
    zone = pytz.timezone(tz or 'UTC')

    def at(days, hour, minute=0):
        local = zone.localize(datetime.combine(monday + timedelta(days=days), time(hour, minute)))
        return local.astimezone(pytz.UTC).isoformat()

    return [
        {'title': _('Team practice'), 'start': at(0, 18), 'end': at(0, 19, 30), 'url': '/pk/styleguide',
         'color': '#2563eb'},
        {'title': _('Open day'), 'start': (monday + timedelta(days=2)).isoformat(), 'allDay': True},
        {'title': _('Assessment'), 'start': at(2, 9, 15), 'end': at(2, 10), 'color': '#16a34a'},
        {'title': _('Weekend tournament'), 'start': at(5, 8), 'end': at(6, 16), 'url': '/pk/styleguide'},
    ]


def _sg_activity():
    """The viewer's first activity (the lazy sheet's record), or an empty
    recordset."""
    return request.env['mail.activity'].search(
        [('user_id', '=', request.env.uid)], order='id', limit=1)


class PkStyleguide(http.Controller):

    @staticmethod
    def _pk_sg_guard():
        if not request.env.user.has_group('base.group_user'):
            raise NotFound()

    @staticmethod
    def _pk_sg_calendar():
        """The « Calendar first view » section's values (task 5655)."""
        kit = request.env['portal.kit']
        tz = kit._pk_calendar_tz()
        week = kit._pk_calendar_week()
        initial = kit._pk_calendar_initial(pk_sg_calendar_events(week['start'], tz))
        props = dict({'feedUrl': SG_FEED, 'locale': (request.env.lang or 'en_US').split('_')[0]},
                     **initial['props'])
        return {
            'pk_sg_calendar': dict(initial, props=json.dumps(props)),
            'pk_sg_calendar_empty': kit._pk_calendar_initial([]),
        }

    @staticmethod
    def _pk_sg_attachments():
        """The « Files » section (task 5691): two synthetic files, editable."""
        env = request.env
        today = date.today()
        return {
            'key': 'styleguide:0',
            'items': [{
                'id': index, 'name': name, 'size': pk_file_size(env, size), 'date': pk_format_date(env, today),
                'url': '#', 'delete_url': '#',
            } for index, (name, size) in enumerate((('sample-schedule.pdf', 182_000), ('sample-photo.jpg', 2_400_000)), 1)],
            'can_edit': True,
            'upload_url': '#',
            'max_bytes': PK_ATTACHMENT_MAX,
            'max_label': pk_size_mb(PK_ATTACHMENT_MAX),
            'return_url': '/pk/styleguide',
            'too_large': env._("The file is too large (%(max)s MB maximum).", max=pk_size_mb(PK_ATTACHMENT_MAX)),
            'hint': env._("%(max)s MB maximum per file.", max=pk_size_mb(PK_ATTACHMENT_MAX)),
        }

    @http.route(SG_FEED, type='http', auth='user', sitemap=False, readonly=True)
    def pk_styleguide_calendar_feed(self, start=None, end=None, **_kw):
        """The synthetic feed: the style guide's events of each week from
        ``start`` to ``end`` (FullCalendar's range)."""
        self._pk_sg_guard()
        kit = request.env['portal.kit']
        tz = kit._pk_calendar_tz()
        try:
            first = date.fromisoformat((start or '')[:10])
            last = date.fromisoformat((end or '')[:10])
        except ValueError:
            week = kit._pk_calendar_week()
            first, last = week['start'], week['end']
        monday = first - timedelta(days=first.weekday())
        events = []
        while monday < last and len(events) < 100:
            events.extend(pk_sg_calendar_events(monday, tz))
            monday += timedelta(days=7)
        return request.make_json_response(events, headers={'Cache-Control': 'no-store'})

    @http.route('/pk/styleguide', type='http', auth='user', website=True, sitemap=False)
    def pk_styleguide(self, theme=None, **_kw):
        self._pk_sg_guard()
        theme = theme if theme in THEMES else 'light'
        user = request.env.user
        nav = [
            {'key': 'pk_sg_components', 'url': '/pk/styleguide', 'icon': 'list', 'label': _('Components')},
            {'key': 'pk_sg_settings', 'url': '/pk/styleguide#pk_sg_rows', 'icon': 'settings', 'label': _('Rows')},
        ]
        return PortalKitApp._pk_render('bemade_portal_kit.pk_styleguide', {
            **pk_render_helpers(),
            'pk_sg_activity': _sg_activity(),
            'pk_theme': theme,
            'pk_other_theme': 'dark' if theme == 'light' else 'light',
            'pk_rail': nav,
            'pk_tabs': nav,
            'pk_active_nav': 'pk_sg_components',
            'pk_user_initials': ''.join(part[:1] for part in (user.name or '').split()[:2]).upper() or '?',
            'pk_user_name': user.name or '',
            'pk_sg_sorts': [
                {'key': 'name', 'label': _('Name'), 'url': '/pk/styleguide', 'active': True},
                {'key': 'date', 'label': _('Date'), 'url': '/pk/styleguide', 'active': False},
            ],
            'pk_sg_links': [
                {'label': _('A secondary link'), 'url': '/pk/styleguide', 'icon': 'chevron'},
                {'label': _('Plain text'), 'url': False},
            ],
            'pk_sg_history': [
                {'when': '1 Jan 2026 09:00', 'author': _('Sample author'), 'action': _('Edited'), 'tone': 'green',
                 'body': _('A history entry: when, who, what, then the text.'), 'state': ''},
                {'when': '2 Jan 2026 10:30', 'author': _('Sample author'), 'action': '', 'tone': 'ghost',
                 'body': '', 'state': 'cleared'},
            ],
            'pk_sg_flash': {'success': _('A flash banner after a save.'),
                            'error': _('A refusal banner after a post.')},
            **self._pk_sg_calendar(),
            'pk_sg_attachments': self._pk_sg_attachments(),
        })

    @http.route('/pk/styleguide/fields', type='http', auth='user', website=True, sitemap=False)
    def pk_styleguide_fields(self, read=None, **_kw):
        """Task 5739 (kit 1.30): the « Fields » page, autosave fields drawn
        by the server first; ``?read=1`` the same values read-only."""
        self._pk_sg_guard()
        nav = [{'key': 'pk_sg_components', 'url': '/pk/styleguide', 'icon': 'list', 'label': _('Components')}]
        return PortalKitApp._pk_render('bemade_portal_kit.pk_styleguide_fields', {
            **pk_render_helpers(),
            'pk_sg_read': bool(read),
            'pk_rail': nav,
            'pk_tabs': nav,
            'pk_active_nav': 'pk_sg_components',
        })

    @http.route('/pk/styleguide/sheet/body', type='http', auth='user', website=True, sitemap=False)
    def pk_styleguide_sheet_body(self, **_kw):
        """Task 5654: the lazy sheet's body (internal users; 404 without an
        activity of the viewer's)."""
        if not request.env.user.has_group('base.group_user'):
            raise NotFound()

        def values():
            activity = _sg_activity()
            if not activity:
                raise MissingError(_('You have no activity.'))
            return {'activity': activity}
        return PortalKitApp._pk_sheet_body_response('bemade_portal_kit.pk_styleguide_sheet_body', values)
