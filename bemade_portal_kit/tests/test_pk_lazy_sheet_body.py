# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5654: lazy sheet bodies that behave like inline ones.

Server side, ``PortalKitApp._pk_sheet_body_response(template, values)`` and
the style guide's « Lazy sheet » (``/pk/styleguide/sheet/body``) that uses
it. Acceptance criteria (synthetic users and activities only):

* UC-L1 The body answers the body template alone (no layout, no shell root),
  ``Cache-Control: no-store``, with the kit's render helpers: an autosave
  island, an edit card open on load, a fragment region, no list rows.
* UC-L2 ``values`` as a callable: its ``MissingError`` answers 404 (no
  activity of the viewer's), its ``AccessError`` 403; a portal user gets 404
  (the style guide is for internal users).
* UC-L3 The page carries the opener and the lazy sheet (``data-pk-lazy-url``,
  fresh), the head and row fragments, NOT the body; asked with
  ``X-Pk-Fragments`` it answers the head and row keys.
* UC-L4 ``_pk_sheet_body_values`` gives the kit's render helpers and the
  render stamp, the caller's values winning.
* UC-L5 In a browser (tour ``pk_lazy_sheet_5654``): finger-down + tap = one
  body request; the island mounts in the card opened on load; a save
  refreshes the body's fragment from the body URL (never blanked), the head
  and the row from the page; a fresh reopen mounts one island.
"""
from datetime import date, timedelta
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.bemade_portal_kit.controllers import styleguide
from odoo.addons.bemade_portal_kit.controllers.pk_app import PortalKitApp

from .common import pk_frontend_langs, pk_hook, pk_no_apps

PAGE = '/pk/styleguide'
BODY = '/pk/styleguide/sheet/body'


@tagged('post_install', '-at_install')
class TestPkLazySheetBody(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        cls.user = new_test_user(cls.env, login='pk_lazy_user', groups='base.group_user')
        cls.idle = new_test_user(cls.env, login='pk_lazy_idle', groups='base.group_user')
        cls.portal = new_test_user(cls.env, login='pk_lazy_portal', groups='base.group_portal')
        cls.partner = cls.env['res.partner'].create({'name': 'Synthetic Lazy Partner'})
        cls.activity = cls.env['mail.activity'].create({
            'res_model_id': cls.env['ir.model']._get_id('res.partner'),
            'res_id': cls.partner.id,
            'activity_type_id': cls.env.ref('mail.mail_activity_data_todo').id,
            'summary': 'Synthetic lazy summary',
            'user_id': cls.user.id,
            'date_deadline': date.today() + timedelta(days=3),
        })

    def setUp(self):
        super().setUp()
        # The kit's own look and its own activity spec, whatever consumer is
        # installed (one app per instance; CI installs several).
        apps = pk_no_apps(self.env)
        apps.__enter__()
        self.addCleanup(apps.__exit__, None, None, None)
        kit_cls = type(self.env['portal.kit'])
        base = next(k for k in kit_cls.__mro__ if k.__dict__.get('_module') == 'bemade_portal_kit'
                    and '_pk_save_specs' in k.__dict__)
        hook = pk_hook(self.env, '_pk_save_specs', lambda _orig: base._pk_save_specs(self.env['portal.kit']))
        hook.__enter__()
        self.addCleanup(hook.__exit__, None, None, None)
        patcher = patch.object(kit_cls, '_pk_activity_can_act', getattr(base, '_pk_activity_can_act'))
        patcher.start()
        self.addCleanup(patcher.stop)

    def key(self, part):
        return 'mail.activity:%s:%s' % (self.activity.id, part)

    # UC-L1
    def test_body_alone_no_store(self):
        self.authenticate('pk_lazy_user', 'pk_lazy_user')
        res = self.url_open(BODY)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.headers.get('Cache-Control'), 'no-store')
        self.assertIn('text/html', res.headers.get('Content-Type'))
        html = res.text
        self.assertNotIn('<html', html)
        self.assertNotIn('data-pk-app-shell', html)
        self.assertIn('owl-component name="bemade_portal_kit.pk_autosave_field"', html)
        self.assertIn('data-pk-edit-open-on-load="1"', html)
        self.assertIn('data-pk-fragment="%s"' % self.key('sg_body'), html)
        self.assertIn('Synthetic lazy summary', html)
        self.assertNotIn('<li', html)

    # UC-L2
    def test_missing_403_and_portal(self):
        self.authenticate('pk_lazy_idle', 'pk_lazy_idle')
        self.assertEqual(self.url_open(BODY).status_code, 404)
        self.authenticate('pk_lazy_user', 'pk_lazy_user')

        def refused():
            raise AccessError('synthetic refusal')
        with patch.object(styleguide, '_sg_activity', refused):
            res = self.url_open(BODY)
        self.assertEqual(res.status_code, 403)
        self.assertEqual(res.headers.get('Cache-Control'), 'no-store')
        self.authenticate('pk_lazy_portal', 'pk_lazy_portal')
        self.assertEqual(self.url_open(BODY).status_code, 404)

    # UC-L3
    def test_page_carries_the_sheet_not_the_body(self):
        self.authenticate('pk_lazy_user', 'pk_lazy_user')
        html = self.url_open(PAGE).text
        self.assertIn('data-pk-sheet-open="pk_sg_lazy_sheet"', html)
        self.assertIn('data-pk-lazy-url="%s"' % BODY, html)
        self.assertIn('data-pk-lazy-fresh="1"', html)
        self.assertIn('data-pk-fragment="%s"' % self.key('sg_head'), html)
        self.assertIn('data-pk-fragment="%s"' % self.key('sg_row'), html)
        self.assertNotIn(self.key('sg_body'), html)
        res = self.url_open(PAGE, headers={
            'X-Pk-Fragments': '%s,%s' % (self.key('sg_head'), self.key('sg_row'))})
        payload = res.json()
        self.assertEqual(sorted(payload['fragments']), sorted([self.key('sg_head'), self.key('sg_row')]))
        self.assertEqual(payload['missing'], [])

    def test_page_without_activity(self):
        self.authenticate('pk_lazy_idle', 'pk_lazy_idle')
        html = self.url_open(PAGE).text
        self.assertNotIn('pk_sg_lazy_sheet', html)
        self.assertIn('Assign yourself an activity to try the lazy sheet.', html)

    # UC-L4
    def test_body_values(self):
        values = PortalKitApp._pk_sheet_body_values({'pk_field_props': 'mine', 'x': 1})
        for name in ('pk_fragment_key', 'pk_draft_props', 'pk_form_props', 'pk_display',
                     'pk_display_key', 'pk_contact_href', 'pk_rendered_at'):
            self.assertIn(name, values)
        self.assertEqual(values['pk_field_props'], 'mine')
        self.assertEqual(values['x'], 1)

    # UC-L5
    def test_tour_lazy_sheet(self):
        self.start_tour(PAGE, 'pk_lazy_sheet_5654', login='pk_lazy_user')
        self.activity.invalidate_recordset()
        self.assertEqual(self.activity.summary, 'Lazy summary 5654')
