# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1796 — the bookings side of the chat and the notification kinds.
Synthetic fixtures only.

Acceptance criteria:

* UC-B1 A client may start a chat with the staff of the appointments they
  booked, and the office; never with another therapist (403 on the route).
* UC-B2 A client without a booking has the office only.
* UC-B3 « Booking emails » is a kind of the staff app (each / digest /
  off, default digest); the bookings mailer reads it (each -> all,
  digest -> digest, off -> none).
* UC-B4 The migration maps the old values (all -> each, none -> off),
  writes nothing for the default, keeps an existing choice, is idempotent.
"""
import importlib.util
import os
import re

from odoo import Command
from odoo.tests import tagged

from ..models.res_users import SC_BOOKING_EMAILS_KIND
from .common import BookingsShellCommon


def load_migration():
    path = os.path.join(os.path.dirname(__file__), '..', 'migrations', '19.0.1.10.0', 'post-migrate.py')
    spec = importlib.util.spec_from_file_location('scb_migration_1796', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@tagged('post_install', '-at_install')
class TestBookingsChat1796(BookingsShellCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        portal = env.ref('base.group_portal').id
        tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
        cls.client_user = env['res.users'].with_context(no_reset_password=True).create({
            'name': 'Quinn Client', 'login': 'bk.quinn@example.com', 'password': 'bk-quinn-pass',
            'partner_id': cls.client.id, 'group_ids': [Command.set([portal])],
        })
        cls.other_tp = env['res.users'].with_context(no_reset_password=True).create({
            'name': 'BK Other Therapist', 'login': 'bk.tp2@example.com', 'password': 'bk-tp2-pass',
            'group_ids': [Command.set([portal, tp_g])],
        })
        cls.office = env['res.users'].with_context(no_reset_password=True).create({
            'name': 'BK Office', 'login': 'bk.office@example.com', 'password': 'bk-office-pass',
            'group_ids': [Command.set([env.ref('base.group_user').id,
                                       env.ref('bemade_sports_clinic.group_sports_clinic_admin').id])],
        })
        cls.lonely = env['res.users'].with_context(no_reset_password=True).create({
            'name': 'BK Lonely Client', 'login': 'bk.lonely@example.com', 'password': 'bk-lonely-pass',
            'group_ids': [Command.set([portal])],
        })

    def _contacts(self, user):
        return self.env['portal.kit'].with_user(user).pk_chat_contacts(user)

    def test_client_contacts(self):  # UC-B1
        got = self._contacts(self.client_user)
        self.assertIn(self.tp.partner_id, got)
        self.assertIn(self.office.partner_id, got)
        self.assertNotIn(self.other_tp.partner_id, got)

    def test_client_without_booking(self):  # UC-B2
        self.assertEqual(self._contacts(self.lonely), self.env['portal.kit']._sc_chat_office())
        self.assertIn(self.office.partner_id, self._contacts(self.lonely))

    def _start(self, partner):
        self._switch(True)
        self.authenticate('bk.quinn@example.com', 'bk-quinn-pass')
        match = re.search(r'csrf_token:\s*"([^"]+)"', self.url_open('/my').text)
        return self.url_open('/my/app/chat/start', data={
            'partner_id': partner.id, 'csrf_token': match.group(1) if match else ''})

    def test_client_start_routes(self):  # UC-B1
        self.assertEqual(self._start(self.other_tp.partner_id).status_code, 403)
        self.assertEqual(self._start(self.tp.partner_id).status_code, 200)

    def test_booking_kind(self):  # UC-B3
        kind = self.env['portal.kit'].pk_notification_kind(SC_BOOKING_EMAILS_KIND)
        self.assertEqual(tuple(kind['modes']), ('each', 'digest', 'off'))
        self.assertEqual(kind['default'], 'digest')
        Pref = self.env['portal.kit.notification.pref']
        self.assertEqual(self.tp._sc_booking_effective_pref(), 'digest')
        row = Pref.create({'user_id': self.tp.id, 'kind': SC_BOOKING_EMAILS_KIND, 'mode': 'each'})
        self.assertEqual(self.tp._sc_booking_effective_pref(), 'all')
        row.mode = 'off'
        self.assertEqual(self.tp._sc_booking_effective_pref(), 'none')

    def test_migration(self):  # UC-B4
        Pref = self.env['portal.kit.notification.pref'].sudo()
        cr = self.env.cr
        cr.execute("UPDATE res_users SET sc_booking_email_pref = 'all' WHERE id = %s", [self.tp.id])
        cr.execute("UPDATE res_users SET sc_booking_email_pref = 'none' WHERE id = %s", [self.other_tp.id])
        cr.execute("UPDATE res_users SET sc_booking_email_pref = 'none' WHERE id = %s", [self.office.id])
        Pref.create({'user_id': self.office.id, 'kind': SC_BOOKING_EMAILS_KIND, 'mode': 'each'})
        load_migration().migrate(cr, '19.0.1.9.0')
        load_migration().migrate(cr, '19.0.1.9.0')
        self.env.invalidate_all()

        def mode(user):
            return Pref.search([('user_id', '=', user.id), ('kind', '=', SC_BOOKING_EMAILS_KIND)]).mapped('mode')

        self.assertEqual(mode(self.tp), ['each'])
        self.assertEqual(mode(self.other_tp), ['off'])
        self.assertEqual(mode(self.office), ['each'])
        self.assertEqual(mode(self.lonely), [])
