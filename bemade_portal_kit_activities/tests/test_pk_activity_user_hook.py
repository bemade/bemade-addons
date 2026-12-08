# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5731: the per-user switch of the to-dos, a consumer hook
(``portal.kit._pk_activities_for_user(user, app)``, default True) instead
of an override of ``_pk_activities_on_for``.

Acceptance criteria:

* UC-U1 Default hook: ``_pk_activities_on_for`` is unchanged (True for the
  app's users, False for the public user and a user without an app role);
  the hook answers True.
* UC-U2 A consumer turns ONE portal user off (same app, same role as
  another left on). For the « off » user: the list, a to-do's card and
  the new to-do page answer 404, the create / done routes too; the badge
  counts no to-do; « To-dos » is absent from ``pk_visible_nav(roles,
  'plus', {}, app=app)`` as the kit's shell calls it, with a consumer-style
  ctx too, and from the rendered « More » page; a to-do assigned to them
  sends no kit e-mail; they cannot act on their to-do. The « on » user
  keeps all of it.
* UC-U3 The hook receives the user's app: with two apps, turning app A's
  users off leaves app B's users on (routes, badge, nav).
* UC-U5 A consumer ctx without ``pk_user`` (the entry's ``requires({})``
  called directly): the entry stays visible; with ``pk_user`` it follows
  the hook.
Synthetic users only.
"""
from unittest.mock import patch

from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs, pk_hooks

from ..models.portal_kit import NAV_KEY
from .common import APP, enter, local_today, make_todo, pk_activity_people, pk_activity_shell, post

OTHER_APP = 'pkalt'


@tagged('post_install', '-at_install')
class TestPkActivityUserHook(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_activity_people(cls)
        cls.avery_todo = make_todo(cls.env, cls.avery, 0, 'Avery hook task')
        cls.blake_todo = make_todo(cls.env, cls.blake, 0, 'Blake hook task')
        cls.family = cls.env['res.partner'].create({'name': 'Synthetic Household Hook'})

    def _get(self, url, login):
        self.authenticate(login, login)
        return self.url_open(url, allow_redirects=False)

    def _user_hook(self, func):
        """The consumer's override of the hook: ``func(kit, user, app)``."""
        enter(self, patch.object(type(self.env['portal.kit']), '_pk_activities_for_user',
                                 lambda kit, user, app: func(kit, user, app), create=False))

    def _blake_off(self):
        enter(self, pk_activity_shell(self.env))
        blake = self.blake
        self._user_hook(lambda kit, user, app: user != blake)

    def _plus_keys(self, user, ctx=None, app=APP):
        """« Plus » as the kit's shell asks for it (``pk_shell``)."""
        kit = self.env['portal.kit'].with_user(user)
        return [entry['key'] for entry in kit.pk_visible_nav(user._pk_roles(), 'plus',
                                                             {} if ctx is None else ctx, app=app)]

    def _kit_mails(self, user):
        return self.env['mail.mail'].sudo().search([
            ('recipient_ids', 'in', user.partner_id.ids), ('body_html', 'ilike', '/my/app/activities/')])

    def _assign(self, user):
        return self.env['mail.activity'].with_user(self.dana).create({
            'res_model_id': self.env['ir.model']._get_id('res.partner'),
            'res_id': self.family.id,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
            'summary': 'Hook mail check',
            'user_id': user.id,
            'date_deadline': local_today(),
        })

    # UC-U1
    def test_default_hook_unchanged(self):
        enter(self, pk_activity_shell(self.env))
        kit = self.env['portal.kit']
        self.assertTrue(kit._pk_activities_for_user(self.avery, APP))
        self.assertTrue(kit._pk_activities_on_for(self.avery))
        self.assertTrue(kit._pk_activities_on_for(self.blake))
        self.assertTrue(kit._pk_activities_on_for(self.dana))
        self.assertFalse(kit._pk_activities_on_for(self.env.ref('base.public_user')))
        self.assertFalse(kit._pk_activities_on_for(self.env['res.users']))
        self.assertIn(NAV_KEY, self._plus_keys(self.avery))
        self.assertIn(NAV_KEY, self._plus_keys(self.blake))

    # UC-U2
    def test_one_user_off_routes(self):
        self._blake_off()
        for url in ('/my/app/activities', '/my/app/activities/%s' % self.blake_todo.id,
                    '/my/app/activities/new', '/my/app/activities/count'):
            with self.subTest(url=url, user='off'):
                self.assertEqual(self._get(url, 'pka_blake').status_code, 404)
        for url in ('/my/app/activities', '/my/app/activities/%s' % self.avery_todo.id,
                    '/my/app/activities/new', '/my/app/activities/count'):
            with self.subTest(url=url, user='on'):
                self.assertEqual(self._get(url, 'pka_avery').status_code, 200)
        for url in ('/my/app/activities/create', '/my/app/activities/%s/done' % self.blake_todo.id):
            with self.subTest(url=url):
                self.assertEqual(post(self, url, 'pka_blake', summary='Refused').status_code, 404)
        self.assertTrue(self.blake_todo.exists())
        self.assertFalse(self.env['mail.activity'].sudo().search([('summary', '=', 'Refused')]))

    # UC-U2
    def test_one_user_off_badge_and_acts(self):
        self._blake_off()
        kit = self.env['portal.kit']
        self.assertFalse(kit._pk_activities_on_for(self.blake))
        self.assertTrue(kit._pk_activities_on_for(self.avery))
        self.assertEqual(kit.pk_activity_count(self.blake), 1, "the to-do is there, not counted")
        self.assertEqual(kit._pk_app_badge_count(self.blake), 0)
        self.assertEqual(kit._pk_app_badge_count(self.avery), 1)
        self.assertFalse(kit.with_user(self.blake)._pk_activity_can_act(self.blake_todo))
        self.assertTrue(kit.with_user(self.avery)._pk_activity_can_act(self.avery_todo))
        self.assertEqual(kit.with_user(self.avery)._pk_activity_assignable_users(self.avery_todo), self.avery)

    # UC-U2
    def test_one_user_off_nav(self):
        self._blake_off()
        self.assertNotIn(NAV_KEY, self._plus_keys(self.blake))
        self.assertIn(NAV_KEY, self._plus_keys(self.avery))
        consumer_ctx = {'booking_card_enable': True}
        self.assertNotIn(NAV_KEY, self._plus_keys(self.blake, consumer_ctx))
        self.assertIn(NAV_KEY, self._plus_keys(self.avery, consumer_ctx))
        self.assertNotIn('pk_user', consumer_ctx, "the caller's ctx is not changed")
        # The shell's « More » page, rendered for each.
        self.assertNotIn('data-pk-nav-key="pk_activities"', self._get('/my/app/more', 'pka_blake').text)
        self.assertIn('data-pk-nav-key="pk_activities"', self._get('/my/app/more', 'pka_avery').text)

    # UC-U2
    def test_one_user_off_mail(self):
        self._blake_off()
        self._assign(self.blake)
        self._assign(self.avery)
        self.assertFalse(self._kit_mails(self.blake))
        self.assertEqual(len(self._kit_mails(self.avery)), 1)

    # UC-U3
    def test_hook_gets_the_users_app(self):
        enter(self, pk_activity_shell(self.env))
        enter(self, pk_hooks(
            self.env,
            _pk_roles=lambda _orig: {
                'pkact_member': {'groups': ('base.group_portal',), 'app': APP},
                'pkalt_staff': {'groups': ('base.group_user',), 'app': OTHER_APP},
            },
            _pk_apps=lambda _orig: {APP: {'activities': True}, OTHER_APP: {'activities': True}},
        ))
        seen = []

        def hook(kit, user, app):
            seen.append((user, app))
            return app != APP
        self._user_hook(hook)
        kit = self.env['portal.kit']
        self.assertFalse(kit._pk_activities_on_for(self.avery))
        self.assertIn((self.avery, APP), seen)
        self.assertTrue(kit._pk_activities_on_for(self.dana))
        self.assertIn((self.dana, OTHER_APP), seen)
        self.assertNotIn(NAV_KEY, self._plus_keys(self.avery, app=APP))
        self.assertIn(NAV_KEY, self._plus_keys(self.dana, app=OTHER_APP))
        self.assertEqual(self._get('/my/app/activities', 'pka_avery').status_code, 404)
        self.assertEqual(self._get('/my/app/activities', 'pka_dana').status_code, 200)

    # UC-U5
    def test_entry_without_pk_user_visible(self):
        self._blake_off()
        entry = next(e for e in self.env['portal.kit'].pk_nav_entries(APP) if e['key'] == NAV_KEY)
        self.assertTrue(entry['requires']({}))
        self.assertTrue(entry['requires']({'booking_card_enable': False}))
        self.assertFalse(entry['requires']({'pk_user': self.blake}))
        self.assertTrue(entry['requires']({'pk_user': self.avery}))
        self.assertFalse(entry['requires']({'pk_user': self.env.ref('base.public_user')}))
