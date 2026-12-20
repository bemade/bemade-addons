# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: the to-dos' hooks on ``portal.kit`` (off by default) and their
accessors.

Hooks (the manifest documents them): ``_pk_activities_enabled(app)``,
``_pk_activities_for_user(user, app)`` (task 5731),
``_pk_activity_domain(user)``, ``_pk_activity_view_domain(user)``,
``_pk_activity_record_link(activity)``,
``_pk_activity_record_links(activity)``,
``_pk_activity_create_on(user, model, res_id)``, and this addon's defaults
of the kit's ``_pk_activity_can_act(activity)`` and
``_pk_activity_assignable_users(activity)``, in an app with the to-dos on.

Every read is ``sudo()`` over ``_pk_activity_domain`` (the list) or
``_pk_activity_view_domain`` (one to-do's card): the addon grants no
access right or record rule on ``mail.activity``.
"""
from datetime import datetime

import pytz

from odoo import api, models
from odoo.tools.translate import LazyTranslate

from odoo.addons.bemade_portal_kit.tools import Page, pk_nav, pk_role_app, pk_static_page

_lt = LazyTranslate(__name__)

KIND_ASSIGNED = 'activity.assigned'
TABS = ('all', 'overdue', 'today', 'upcoming')
# Task 1874: « Completed », the done to-dos (no count, not in ``TABS``).
DONE_TAB = 'done'
NAV_KEY = 'pk_activities'


def _activities_enabled(kit, app):
    return kit._pk_activities_enabled(app)


def _activities_nav_on(ctx):
    """Task 5731: the « To-dos » entry's per-user gate. ``ctx['pk_user']``
    (kit 1.29, ``pk_visible_nav``): the viewing user, whose to-dos must be on
    (``_pk_activities_on_for``). A ctx without it (a direct call): shown."""
    user = ctx.get('pk_user')
    if user is None:
        return True
    return bool(user.env['portal.kit']._pk_activities_on_for(user))


def _activity_files_view(activity, user):
    """An open to-do the user may open, or (task 1874) a done one of their
    « Completed » list."""
    kit = activity.env['portal.kit'].with_user(user)
    if not kit._pk_activities_on_for(user):
        return False
    if activity.active:
        return bool(kit.pk_activity_get(activity.id, user))
    return bool(kit.pk_activity_done_get(activity.id, user))


def _activity_files_edit(activity, user):
    """Task 1874: a done to-do's files are read-only."""
    if not activity.active:
        return False
    kit = activity.env['portal.kit'].with_user(user)
    return bool(kit._pk_activity_can_act(activity.with_user(user)))


def _card_from_url(env, match, args):
    activity = env['portal.kit'].pk_activity_get(int(match.group(1)))
    return {'pk_activity': activity} if activity else None


class PortalKit(models.AbstractModel):
    _inherit = 'portal.kit'

    # ------------------------------------------------------------------
    # Hooks
    # ------------------------------------------------------------------
    @api.model
    def _pk_activities_enabled(self, app=None):
        """Are the to-dos on for ``app`` (default: the current app)?
        Default: the app's registration says ``'activities': True``."""
        return bool(self.pk_app_spec(app).get('activities'))

    @api.model
    def _pk_activities_for_user(self, user, app):
        """Task 5731: are the to-dos on for ``user``, in ``app`` (their
        served app, where the to-dos are on)? Default: True. The per-user
        switch: override it (with ``super()``) to keep the to-dos to some
        users of an app; the pages, the card, the badge, the « To-dos »
        entry, the e-mail and the actions all follow. E.g. the club's staff
        only, in one app::

            @api.model
            def _pk_activities_for_user(self, user, app):
                if app == 'myapp' and not user._myapp_is_staff():
                    return False
                return super()._pk_activities_for_user(user, app)

        Never called for the public user nor a user outside a served app."""
        return True

    @api.model
    def _pk_activity_domain(self, user):
        """The domain of the to-dos ``user`` sees. Default: their own."""
        return [('user_id', '=', user.id)]

    @api.model
    def _pk_activity_view_domain(self, user):
        """Task 5692: the domain of the to-dos ``user`` may OPEN (the card,
        « Done », « Delete », the undo, the e-mail's link), which may be wider
        than the list's ``_pk_activity_domain`` (e.g. a colleague's to-do on
        a record of the user's team). Default: the list's domain."""
        return self._pk_activity_domain(user)

    @api.model
    def _pk_activity_record_link(self, activity):
        """``{'url', 'label', 'icon'}`` or None: the card's linked record.
        Default: a ``portal.mixin`` record the user can read, by its
        ``access_url``."""
        activity = activity.sudo()
        if not activity.res_model or not activity.res_id or activity.res_model not in self.env:
            return None
        record = self.env[activity.res_model].browse(activity.res_id).exists()
        if not record or 'access_url' not in record._fields or not record.has_access('read'):
            return None
        return {'url': record.access_url, 'label': record.display_name, 'icon': 'documents'}

    @api.model
    def _pk_activity_record_links(self, activity):
        """Task 5693: the card's linked records, in order (e.g. a player and
        their injury): a list of ``{'url', 'label', 'icon'}`` (``url``
        False: plain text; optional ``model``, ``title``). The card page
        shows them all, a list row the first only. Default:
        ``_pk_activity_record_link``'s one link, if any."""
        link = self._pk_activity_record_link(activity)
        return [link] if link else []

    @api.model
    def _pk_activity_create_on(self, user, model, res_id):
        """The record a new to-do of ``user`` attaches to, or None (refused).
        Default: no model, the user's own partner; any model refused."""
        if not model:
            return user.partner_id
        return None

    @api.model
    def _pk_activity_can_act(self, activity):
        """In an app with the to-dos on: the assignee or the creator may act;
        else the kit's rule."""
        act = activity.sudo().exists()
        if act and self._pk_activities_on_for(self.env.user) and self.env.user in (act.user_id | act.create_uid):
            return True
        # The kit's rule, as the user (never a caller's sudo).
        return super()._pk_activity_can_act(activity.with_env(self.env(su=False)))

    @api.model
    def _pk_activity_assignable_users(self, activity):
        """In an app with the to-dos on, a share user may assign to
        themself only; else the kit's set."""
        user = self.env.user
        if user.share and self._pk_activities_on_for(user):
            return user
        return super()._pk_activity_assignable_users(activity)

    # ------------------------------------------------------------------
    # Shell wiring
    # ------------------------------------------------------------------
    @api.model
    def _pk_activity_pages(self):
        """This addon's pages (``_pk_pages`` adds them)."""
        return [
            pk_static_page('pk_activity_page_list', '/my/app/activities', _lt("To-dos"),
                           parent=lambda v: ('pk_app_more', {})),
            Page('pk_activity_page_card',
                 label=lambda v: v.get('pk_title') or '',
                 url=lambda v: '/my/app/activities/%s' % v['pk_activity'].id,
                 path=r'/my/app/activities/(\d+)', from_url=_card_from_url,
                 parent=lambda v: ('pk_activity_page_list', {})),
            Page('pk_activity_page_new', label=_lt("New to-do"),
                 parent=lambda v: ('pk_activity_page_list', {})),
        ]

    @api.model
    def _pk_activity_nav(self):
        """« To-dos » under « More », for each app with the to-dos on
        (``_pk_nav`` adds it; a consumer re-declares the key to move it).
        Task 5731: hidden for a user the to-dos are off for
        (``_pk_activities_for_user``), through ``ctx['pk_user']``."""
        entries = []
        roles = self._pk_roles()
        for app in self._pk_apps():
            if not self._pk_activities_enabled(app):
                continue
            include = [role for role, spec in roles.items() if pk_role_app(spec.get('app', True)) == app]
            if include:
                entries.append(pk_nav(NAV_KEY, _lt("To-dos"), 'activities', '/my/app/activities', include,
                                      60, ('plus',), requires=_activities_nav_on, app=app))
        return entries

    @api.model
    def _pk_pages(self):
        return super()._pk_pages() + self._pk_activity_pages()

    @api.model
    def _pk_attachment_specs(self):
        """Task 5691: a to-do's files (kit 1.26). Whoever may open its card
        downloads them; whoever may act on it adds and deletes them. Its
        files: its own and those of its ``attachment_ids``."""
        specs = super()._pk_attachment_specs()
        specs['mail.activity'] = {
            'can_view': _activity_files_view,
            'can_edit': _activity_files_edit,
            # Task 1874: a done to-do's files are on its done message.
            'fields': ('attachment_ids', 'pk_done_attachment_ids'),
        }
        return specs

    @api.model
    def _pk_nav(self):
        return super()._pk_nav() + self._pk_activity_nav()

    @api.model
    def _pk_notification_kinds(self):
        return super()._pk_notification_kinds() + [{
            'key': KIND_ASSIGNED, 'label': _lt("To-dos assigned to me"), 'modes': ('each', 'off'),
            'default': 'each', 'default_internal': 'each', 'sequence': 60, 'enabled': _activities_enabled,
            'push': True,
        }]

    @api.model
    def _pk_activity_push_backfill(self):
        """Task 5647: switch the to-dos' phone switch on for every user who
        already gets phone notifications (a ``mail.push.device`` and at
        least one other kind's phone switch on). Install and upgrade; a
        no-op without devices; idempotent. Returns the users switched on."""
        Pref = self.env['portal.kit.notification.pref'].sudo()
        users = Pref.search([('push', '=', True), ('kind', '!=', KIND_ASSIGNED)]).user_id
        if not users:
            return users
        with_device = self.env['mail.push.device'].sudo().search(
            [('partner_id', 'in', users.partner_id.ids)]).partner_id
        users = users.filtered(lambda user: user.partner_id in with_device)
        already = Pref.search([('user_id', 'in', users.ids), ('kind', '=', KIND_ASSIGNED), ('push', '=', True)]).user_id
        users -= already
        users._pk_notification_set_push([KIND_ASSIGNED], True)
        return users

    @api.model
    def _pk_app_badge_count(self, user=None):
        """The overdue + today to-dos, while the to-dos are on for the
        user's app."""
        count = super()._pk_app_badge_count(user=user)
        user = user or self.env.user
        if self._pk_activities_on_for(user):
            count += self.pk_activity_count(user)
        return count

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @api.model
    def _pk_activities_on_for(self, user):
        """``user`` is in a served app (``_pk_app_live``: the kit's switch is
        on, or task 5694, the app is registered ``'standalone': True``) and
        the to-dos are on for it, and task 5731, for the user
        (``_pk_activities_for_user``). The accessor: do not override it;
        override ``_pk_activities_for_user``."""
        if not user or user._is_public():
            return False
        app = self._pk_app_live(user)
        return bool(app) and self._pk_activities_enabled(app) and bool(self._pk_activities_for_user(user, app))

    @api.model
    def _pk_activities_active(self):
        """The routes and pages answer for the current user (else 404)."""
        return self._pk_activities_on_for(self.env.user)

    @api.model
    def pk_activity_today(self, user):
        """``user``'s today: their time zone, else the company's, else UTC."""
        name = user.sudo().tz or self.env.company.sudo().partner_id.tz or 'UTC'
        try:
            tz = pytz.timezone(name)
        except pytz.UnknownTimeZoneError:
            tz = pytz.utc
        return datetime.now(tz).date()

    @api.model
    def pk_activity_search(self, user=None, extra=None):
        """The to-dos ``user`` sees (sudo), the earliest due first."""
        user = user or self.env.user
        domain = list(self._pk_activity_domain(user)) + list(extra or [])
        return self.env['mail.activity'].sudo().search(domain, order='date_deadline, id')

    @api.model
    def pk_activity_get(self, activity_id, user=None):
        """The to-do ``activity_id`` (sudo) when ``user`` may open it
        (``_pk_activity_view_domain``), else an empty recordset. An accessor,
        not an extension point: a consumer widens the view domain hook."""
        user = user or self.env.user
        try:
            activity_id = int(activity_id)
        except (TypeError, ValueError):
            return self.env['mail.activity'].sudo()
        domain = [('id', '=', activity_id)] + list(self._pk_activity_view_domain(user))
        return self.env['mail.activity'].sudo().search(domain, limit=1)

    @api.model
    def pk_activity_done_domain(self, user):
        """Task 1874: the done to-dos of ``user``'s « Completed » list: in
        their view domain (``_pk_activity_view_domain``, never wider), done
        (archived with a done date), and assigned to or completed by them.
        An accessor: a consumer widens or narrows the view domain hook."""
        return list(self._pk_activity_view_domain(user)) + [
            ('active', '=', False), ('date_done', '!=', False),
            '|', ('user_id', '=', user.id), ('pk_done_user_id', '=', user.id)]

    @api.model
    def pk_activity_done_search(self, user=None, limit=None):
        """Task 1874: ``user``'s done to-dos (sudo), the newest done first."""
        user = user or self.env.user
        return self.env['mail.activity'].sudo().search(
            self.pk_activity_done_domain(user), order='date_done desc, id desc', limit=limit)

    @api.model
    def pk_activity_done_get(self, activity_id, user=None):
        """Task 1874: the done to-do ``activity_id`` (sudo) when it is in
        ``user``'s « Completed » list, else an empty recordset."""
        user = user or self.env.user
        try:
            activity_id = int(activity_id)
        except (TypeError, ValueError):
            return self.env['mail.activity'].sudo()
        return self.env['mail.activity'].sudo().search(
            [('id', '=', activity_id)] + self.pk_activity_done_domain(user), limit=1)

    @api.model
    def pk_activity_state(self, activity, today):
        if activity.date_deadline < today:
            return 'overdue'
        return 'today' if activity.date_deadline == today else 'upcoming'

    @api.model
    def pk_activity_groups(self, user=None):
        """``{tab: to-dos}`` for the tabs (sudo)."""
        user = user or self.env.user
        today = self.pk_activity_today(user)
        everything = self.pk_activity_search(user)
        groups = {'all': everything}
        for state in TABS[1:]:
            groups[state] = everything.filtered(lambda a, s=state: self.pk_activity_state(a, today) == s)
        return groups

    @api.model
    def pk_activity_count(self, user=None):
        """The badge: ``user``'s overdue + today to-dos."""
        user = user or self.env.user
        today = self.pk_activity_today(user)
        domain = list(self._pk_activity_domain(user)) + [('date_deadline', '<=', today)]
        return self.env['mail.activity'].sudo().search_count(domain)

    @api.model
    def pk_activity_created_by(self, activity):
        """Who created ``activity``: their name, or « Created automatically »
        for the superuser, OdooBot or the public user."""
        creator = activity.sudo().create_uid
        automatic = (self.env.ref('base.user_root'), self.env.ref('base.public_user'))
        bot = self.env.ref('base.partner_root', raise_if_not_found=False)
        if not creator or creator in automatic or (bot and creator.partner_id == bot):
            return self.env._("Created automatically")
        return creator.name or ''

    @api.model
    def pk_activity_assignable(self, activity=None):
        """The assignable users for ``activity`` (empty: the create form),
        sorted by name, the current user first."""
        activity = activity if activity is not None else self.env['mail.activity']
        users = self._pk_activity_assignable_users(activity).sudo()
        me = users.filtered(lambda u: u == self.env.user)
        return me + (users - me).sorted(lambda u: (u.name or '').lower())

