# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Test helpers: the to-dos as this addon alone draws them, whatever
consumer is installed (one app per instance; the CI installs every
consumer), with SYNTHETIC people only.

``pk_activity_shell(env, enabled=, domain=, can_act=, assignable=, link=,
create_on=, standalone=)``: ``pk_kit_shell`` + a synthetic app ``pkact``
(portal users and internal users hold its roles) with the to-dos on
(``enabled``), registered ``'standalone'`` (task 5694) when asked, this
addon's nav entry and pages, and, when given, the hooks as a consumer
would override them:

* ``domain(kit, user) -> domain``;
* ``can_act(kit, activity) -> bool``;
* ``assignable(kit, activity) -> res.users``;
* ``link(kit, activity) -> {url, label, icon} | None``;
* ``create_on(kit, user, model, res_id) -> record | None``.

The save specs are the kit's own (``mail.activity``), whatever other
consumer declares one.
"""
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta
from unittest.mock import patch

import pytz

from odoo.tests import new_test_user

from odoo.addons.bemade_portal_kit.tests.common import pk_csrf, pk_hook, pk_kit_shell

APP = 'pkact'
ROLES = {
    'pkact_member': {'groups': ('base.group_portal',), 'app': APP},
    'pkact_staff': {'groups': ('base.group_user',), 'app': APP},
}
TZ = 'America/Toronto'


@contextmanager
def pk_activity_shell(env, enabled=True, domain=None, can_act=None, assignable=None, link=None, create_on=None,
                      view_domain=None, links=None, standalone=False):
    from odoo.addons.bemade_portal_kit.models.portal_kit import PortalKit
    kit_cls = type(env['portal.kit'])
    with ExitStack() as stack:
        stack.enter_context(pk_kit_shell(env, roles=ROLES))
        stack.enter_context(pk_hook(env, '_pk_apps', lambda _orig: {APP: {'activities': enabled, 'standalone': standalone}}))
        # pk_kit_shell keeps the kit's own pages and no nav: add this addon's.
        stack.enter_context(patch.object(
            kit_cls, '_pk_pages', lambda self: PortalKit._pk_pages(self) + self._pk_activity_pages()))
        stack.enter_context(patch.object(kit_cls, '_pk_nav', lambda self: self._pk_activity_nav()))
        # Save specs are global per model: another consumer installed in the
        # same database (the CI's) may declare its own mail.activity spec.
        # The kit's own spec, as a database with this addon alone has it.
        stack.enter_context(pk_hook(
            env, '_pk_save_specs', lambda _orig: PortalKit._pk_save_specs(env['portal.kit'])))
        hooks = {
            '_pk_activity_domain': domain and (lambda self, user: domain(self, user)),
            '_pk_activity_view_domain': view_domain and (lambda self, user: view_domain(self, user)),
            '_pk_activity_can_act': can_act and (lambda self, activity: can_act(self, activity)),
            '_pk_activity_assignable_users': assignable and (lambda self, activity: assignable(self, activity)),
            '_pk_activity_record_link': link and (lambda self, activity: link(self, activity)),
            '_pk_activity_record_links': links and (lambda self, activity: links(self, activity)),
            '_pk_activity_create_on': create_on and (
                lambda self, user, model, res_id: create_on(self, user, model, res_id)),
        }
        for name, func in hooks.items():
            if func:
                stack.enter_context(patch.object(kit_cls, name, func))
        env.registry.clear_cache()
        stack.callback(env.registry.clear_cache)
        yield


def pk_activity_people(cls):
    """Synthetic people on ``cls``: two portal users (Avery, Blake) and an
    internal user (Dana, staff)."""
    env = cls.env
    cls.avery = new_test_user(env, login='pka_avery', name='Avery Uatperson', groups='base.group_portal',
                              lang='en_US', email='pka_avery@example.com', tz=TZ)
    cls.blake = new_test_user(env, login='pka_blake', name='Blake Uatperson', groups='base.group_portal',
                              lang='en_US', email='pka_blake@example.com', tz=TZ)
    cls.dana = new_test_user(env, login='pka_dana', name='Dana Staffperson',
                             groups='base.group_user,base.group_partner_manager',
                             lang='en_US', email='pka_dana@example.com', tz=TZ)


def local_today(tz=TZ):
    return datetime.now(pytz.timezone(tz)).date()


def make_todo(env, user, days=0, summary='Synthetic to-do', record=None, creator=None, note=False):
    """A To-Do for ``user``, due ``days`` from their today, on ``record``
    (default: the user's own partner), created by ``creator`` (default:
    the superuser, quietly)."""
    record = record or user.partner_id
    Activity = env['mail.activity']
    if creator:
        Activity = Activity.with_user(creator)
    return Activity.sudo().with_context(mail_activity_quick_update=True).create({
        'res_model_id': env['ir.model']._get_id(record._name),
        'res_id': record.id,
        'activity_type_id': env.ref('mail.mail_activity_data_todo').id,
        'summary': summary,
        'note': note,
        'user_id': user.id,
        'date_deadline': local_today() + timedelta(days=days),
    })


def enter(case, ctx):
    ctx.__enter__()
    case.addCleanup(ctx.__exit__, None, None, None)


def post(case, url, login, **data):
    """POST ``data`` to ``url`` as ``login`` (CSRF from a shell page), no
    redirect followed. The session is kept while ``login`` stays the same
    (the delete's undo lives in it)."""
    session = getattr(case, 'session', None)
    if not session or session.login != login:
        case.authenticate(login, login)
    data['csrf_token'] = pk_csrf(case, '/my/app/more')
    return case.url_open(url, data=data, allow_redirects=False)
