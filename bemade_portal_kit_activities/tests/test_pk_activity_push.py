# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5647: a phone notification (Web Push) when a to-do is assigned.
The network send is mocked (``_web_push_send_notification``): nothing
reaches a push service. Synthetic people and fake endpoints only. Push is
« available » by patching ``portal.kit._pk_push_available`` (the pwa
addon's override), so these tests do not need that addon.

Acceptance criteria:

* UC-P1 The kind « To-dos assigned to me » declares a phone switch; the
  Settings row shows it while push is available, not without.
* UC-P2 A portal user assigned a to-do by someone else (mode « Each »,
  phone switch on, a registered device): ONE push to their device, title
  = the summary (the type's name when blank), body « From <assigner> · due
  <date> », ``data.pk_url`` = ``/my/app/activities/<id>``, a tag per
  to-do, the app's icon; never the note. The kit e-mail is still sent.
* UC-P3 Reassigned to such a portal user: one push to the new assignee.
* UC-P4 In French: « De <assigner> · échéance <date> ».
* UC-P5 No push: the phone switch off, mode « Never », no device, the
  kit's switch off, the to-dos off for the app, push not available (no
  pwa addon), a to-do for oneself, an internal assignee (Odoo's own
  notice, unchanged).
* UC-P6 Install / upgrade: a user with a device and another phone kind on
  gets the to-dos' phone switch on; a user without a device, or with no
  phone kind on, stays off; running it twice changes nothing.
"""
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from ..hooks import post_init_hook
from .common import enter, local_today, pk_activity_people, pk_activity_shell

KIND = 'activity.assigned'
KEYS = '{"p256dh": "BFakeP256dh", "auth": "FakeAuth"}'
OTHER_KIND = 'pk.test.other'


@tagged('post_install', '-at_install')
class TestPkActivityPush(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env, 'en_US', ('fr_FR',))
        pk_activity_people(cls)
        cls.family = cls.env['res.partner'].create({'name': 'Synthetic Household Push'})
        cls.env['mail.push.device'].sudo().get_web_push_vapid_public_key()
        Device = cls.env['mail.push.device'].sudo()
        cls.ep = {}
        for user in (cls.avery, cls.blake):
            endpoint = 'https://push.example.com/send/%s' % user.login
            Device.create({'partner_id': user.partner_id.id, 'endpoint': endpoint, 'keys': KEYS})
            cls.ep[user] = endpoint

    def setUp(self):
        super().setUp()
        enter(self, pk_activity_shell(self.env))
        kit_cls = type(self.env['portal.kit'])
        self.push_available = True
        enter(self, patch.object(kit_cls, '_pk_push_available', lambda kit: self.push_available))
        self.sent = []

        def fake_send(thread, devices, private_key, public_key, payload_by_lang=None, payload=None):
            self.sent.append((sorted(devices.mapped('endpoint')), payload))

        enter(self, patch.object(type(self.env['mail.thread']), '_web_push_send_notification', fake_send))

    def _assign(self, user, summary='Fill the form', by=None, **vals):
        Activity = self.env['mail.activity'].with_user(by or self.dana)
        if by and by.share:
            Activity = Activity.sudo()  # as the kit's create route does
        return Activity.create(dict({
            'res_model_id': self.env['ir.model']._get_id('res.partner'),
            'res_id': self.family.id,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
            'summary': summary,
            'note': '<p>Room 12 secret</p>',
            'user_id': user.id,
            'date_deadline': local_today(),
        }, **vals))

    def _pushed_to(self, user):
        return [payload for endpoints, payload in self.sent if self.ep.get(user) in endpoints]

    def _kit_mails(self, user):
        return self.env['mail.mail'].sudo().search([
            ('recipient_ids', 'in', user.partner_id.ids), ('body_html', 'ilike', '/my/app/activities/')])

    # UC-P1
    def test_kind_has_a_phone_switch(self):
        kit = self.env['portal.kit']
        self.assertTrue(kit.pk_notification_kind(KIND).get('push'))
        row = next(r for r in kit.pk_notification_rows(user=self.avery) if r['key'] == KIND)
        self.assertIs(row['push'], False)
        self.avery._pk_notification_set_push([KIND], True)
        row = next(r for r in kit.pk_notification_rows(user=self.avery) if r['key'] == KIND)
        self.assertIs(row['push'], True)
        self.push_available = False
        row = next(r for r in kit.pk_notification_rows(user=self.avery) if r['key'] == KIND)
        self.assertIsNone(row['push'])

    # UC-P2
    def test_assigned_pushed(self):
        self.avery._pk_notification_set_push([KIND], True)
        todo = self._assign(self.avery)
        payloads = self._pushed_to(self.avery)
        self.assertEqual(len(payloads), 1)
        self.assertEqual(len(self.sent), 1)
        payload = payloads[0]
        self.assertEqual(payload['title'], 'Fill the form')
        body = payload['options']['body']
        self.assertTrue(body.startswith('From Dana Staffperson · due '), body)
        self.assertEqual(payload['options']['data']['pk_url'], '/my/app/activities/%s' % todo.id)
        self.assertEqual(payload['options']['tag'], 'pk-activity-%s' % todo.id)
        self.assertEqual(payload['options']['icon'], '/my/app/icon/icon-192.png')
        self.assertNotIn('Room 12', str(payload))
        self.assertNotIn('secret', str(payload))
        self.assertEqual(len(self._kit_mails(self.avery)), 1, 'the e-mail is still sent')

    def test_blank_summary_takes_the_type(self):
        self.avery._pk_notification_set_push([KIND], True)
        self._assign(self.avery, summary=False)
        payloads = self._pushed_to(self.avery)
        self.assertEqual(len(payloads), 1)
        self.assertEqual(payloads[0]['title'], self.env.ref('mail.mail_activity_data_todo').name)

    # UC-P3
    def test_reassign_pushed(self):
        self.blake._pk_notification_set_push([KIND], True)
        todo = self._assign(self.env.ref('base.user_admin'))
        self.assertFalse(self.sent)
        todo.with_user(self.dana).write({'user_id': self.blake.id})
        payloads = self._pushed_to(self.blake)
        self.assertEqual(len(payloads), 1)
        self.assertEqual(payloads[0]['options']['data']['pk_url'], '/my/app/activities/%s' % todo.id)

    # UC-P4
    def test_french(self):
        self.env['ir.module.module']._load_module_terms(
            ['mail', 'bemade_portal_kit_activities'], ['fr_FR'], overwrite=True)
        self.avery.lang = 'fr_FR'
        self.avery._pk_notification_set_push([KIND], True)
        self._assign(self.avery, summary='Remplir')
        payloads = self._pushed_to(self.avery)
        self.assertEqual(len(payloads), 1)
        self.assertEqual(payloads[0]['title'], 'Remplir')
        body = payloads[0]['options']['body']
        self.assertTrue(body.startswith('De Dana Staffperson · échéance '), body)

    # UC-P5
    def test_switch_off_no_push(self):
        todo = self._assign(self.avery)
        self.assertFalse(self.sent)
        self.assertTrue(todo)
        self.assertEqual(len(self._kit_mails(self.avery)), 1)

    def test_mode_never_no_push(self):
        self.avery._pk_notification_set_push([KIND], True)
        self.env['portal.kit.notification.pref'].search(
            [('user_id', '=', self.avery.id), ('kind', '=', KIND)]).mode = 'off'
        self._assign(self.avery)
        self.assertFalse(self.sent)
        self.assertFalse(self._kit_mails(self.avery))

    def test_no_device_no_push(self):
        self.env['mail.push.device'].sudo().search([('partner_id', '=', self.avery.partner_id.id)]).unlink()
        self.avery._pk_notification_set_push([KIND], True)
        self._assign(self.avery)
        self.assertFalse(self.sent)
        self.assertEqual(len(self._kit_mails(self.avery)), 1)

    def test_push_unavailable_no_push(self):
        self.push_available = False
        self.avery._pk_notification_set_push([KIND], True)
        self._assign(self.avery)
        self.assertFalse(self.sent)
        self.assertEqual(len(self._kit_mails(self.avery)), 1)

    def test_kit_switch_off_no_push(self):
        self.avery._pk_notification_set_push([KIND], True)
        self.env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.enabled', 'False')
        self._assign(self.avery)
        self.assertFalse(self.sent)

    def test_todos_off_no_push(self):
        self.avery._pk_notification_set_push([KIND], True)
        with pk_activity_shell(self.env, enabled=False):
            self._assign(self.avery)
        self.assertFalse(self.sent)

    def test_self_assignment_no_push(self):
        self.avery._pk_notification_set_push([KIND], True)
        self._assign(self.avery, by=self.avery, res_model_id=self.env['ir.model']._get_id('res.partner'),
                     res_id=self.avery.partner_id.id)
        self.assertFalse(self.sent)

    def test_internal_assignee_core(self):
        staff = self.env['res.users'].create({'name': 'Erin Staffperson', 'login': 'pka_erin_push',
                                              'email': 'pka_erin_push@example.com', 'lang': 'en_US'})
        self.env['mail.push.device'].sudo().create({
            'partner_id': staff.partner_id.id, 'endpoint': 'https://push.example.com/send/erin', 'keys': KEYS})
        staff._pk_notification_set_push([KIND], True)
        self._assign(staff)
        self.assertFalse(self.sent)
        notices = self.env['mail.message'].sudo().search([
            ('message_type', '=', 'user_notification'), ('partner_ids', 'in', staff.partner_id.ids)])
        self.assertEqual(len(notices), 1)

    # UC-P6
    def test_install_switches_on_existing_push_users(self):
        Pref = self.env['portal.kit.notification.pref'].sudo()
        # Avery: a device and another phone kind on -> on.
        Pref.create({'user_id': self.avery.id, 'kind': OTHER_KIND, 'push': True})
        # Blake: a device, no phone kind on -> stays off.
        Pref.create({'user_id': self.blake.id, 'kind': OTHER_KIND, 'push': False})
        # Dana: a phone kind on, no device -> stays off.
        Pref.create({'user_id': self.dana.id, 'kind': OTHER_KIND, 'push': True})
        post_init_hook(self.env)
        self.assertTrue(self.avery._pk_notification_push(KIND))
        self.assertFalse(self.blake._pk_notification_push(KIND))
        self.assertFalse(self.dana._pk_notification_push(KIND))
        post_init_hook(self.env)
        self.assertEqual(Pref.search_count([('user_id', '=', self.avery.id), ('kind', '=', KIND)]), 1)
        self.assertTrue(self.avery._pk_notification_push(KIND))

    def test_install_keeps_an_explicit_choice_mode(self):
        Pref = self.env['portal.kit.notification.pref'].sudo()
        Pref.create({'user_id': self.avery.id, 'kind': OTHER_KIND, 'push': True})
        Pref.create({'user_id': self.avery.id, 'kind': KIND, 'mode': 'off'})
        post_init_hook(self.env)
        self.assertTrue(self.avery._pk_notification_push(KIND))
        self.assertEqual(self.avery._pk_notification_mode(KIND), 'off')
