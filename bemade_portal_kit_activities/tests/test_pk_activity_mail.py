# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: the « assigned to you » e-mail of a portal assignee.

Acceptance criteria:

* UC-M1 A to-do created for a portal user in an app with the to-dos on:
  ONE kit ``mail.mail`` to them (Odoo's subject, who assigned it, the due
  date, the note, a button to ``/my/app/activities/<id>``), and Odoo's own
  notification is not sent to them; they still follow the record.
* UC-M2 Reassigned to such a portal user: the kit e--mail too.
* UC-M3 An internal assignee gets Odoo's notification, no kit e-mail.
* UC-M4 The assignee's « To-dos assigned to me » mode « Never »: nothing
  at all.
* UC-M5 To-dos off for the app (or the kit's switch off): Odoo's e-mail.
* UC-M6 In French, the subject is Odoo's French one.
* UC-M7 (task 5697) In French (fr_CA and fr_FR), the footer « Vous
  choisissez ces courriels dans l'application : Réglages › Notifications. »
  shows exactly once.
Synthetic users only.
"""
import re

from odoo.tests import TransactionCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from .common import enter, local_today, pk_activity_people, pk_activity_shell

KIND = 'activity.assigned'


@tagged('post_install', '-at_install')
class TestPkActivityMail(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env, 'en_US', ('fr_FR',))
        pk_activity_people(cls)
        cls.family = cls.env['res.partner'].create({'name': 'Synthetic Household Mail'})

    def _assign(self, user, summary='Fill the form', by=None):
        by = by or self.dana
        return self.env['mail.activity'].with_user(by).create({
            'res_model_id': self.env['ir.model']._get_id('res.partner'),
            'res_id': self.family.id,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
            'summary': summary,
            'note': '<p>Room 12</p>',
            'user_id': user.id,
            'date_deadline': local_today(),
        })

    def _kit_mails(self, user):
        return self.env['mail.mail'].sudo().search([
            ('recipient_ids', 'in', user.partner_id.ids), ('body_html', 'ilike', '/my/app/activities/')])

    def _core_notices(self, user):
        return self.env['mail.message'].sudo().search([
            ('message_type', '=', 'user_notification'), ('partner_ids', 'in', user.partner_id.ids)])

    # UC-M1
    def test_portal_assignee_gets_kit_mail(self):
        enter(self, pk_activity_shell(self.env))
        todo = self._assign(self.avery)
        mails = self._kit_mails(self.avery)
        self.assertEqual(len(mails), 1)
        self.assertIn('/my/app/activities/%s' % todo.id, mails.body_html)
        self.assertIn('Dana Staffperson', mails.body_html)
        self.assertIn('Room 12', mails.body_html)
        self.assertIn('"Synthetic Household Mail: Fill the form" assigned to you', mails.subject)
        self.assertFalse(self._core_notices(self.avery), "Odoo's own notification is not sent")
        self.assertIn(self.avery.partner_id, self.family.message_partner_ids)

    # UC-M2
    def test_reassign_to_portal(self):
        enter(self, pk_activity_shell(self.env))
        todo = self._assign(self.env.ref('base.user_admin'))
        todo.with_user(self.dana).write({'user_id': self.blake.id})
        self.assertEqual(len(self._kit_mails(self.blake)), 1)
        self.assertFalse(self._core_notices(self.blake))

    # UC-M3
    def test_internal_assignee_core(self):
        enter(self, pk_activity_shell(self.env))
        staff = self.env['res.users'].create({'name': 'Erin Staffperson', 'login': 'pka_erin',
                                              'email': 'pka_erin@example.com', 'lang': 'en_US'})
        self._assign(staff)
        self.assertEqual(len(self._core_notices(staff)), 1)
        self.assertFalse(self._kit_mails(staff))

    # UC-M4
    def test_mode_never(self):
        enter(self, pk_activity_shell(self.env))
        self.env['portal.kit.notification.pref'].create({'user_id': self.avery.id, 'kind': KIND, 'mode': 'off'})
        self._assign(self.avery)
        self.assertFalse(self._kit_mails(self.avery))
        self.assertFalse(self._core_notices(self.avery))
        self.assertEqual(self.avery._pk_notification_mode(KIND), 'off')
        self.assertEqual(self.blake._pk_notification_mode(KIND), 'each')

    # UC-M5
    def test_off_core(self):
        enter(self, pk_activity_shell(self.env, enabled=False))
        self._assign(self.avery)
        self.assertFalse(self._kit_mails(self.avery))
        self.assertEqual(len(self._core_notices(self.avery)), 1)

    def test_switch_off_core(self):
        enter(self, pk_activity_shell(self.env))
        self.env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.enabled', 'False')
        self._assign(self.avery)
        self.assertFalse(self._kit_mails(self.avery))
        self.assertEqual(len(self._core_notices(self.avery)), 1)

    # UC-M6
    def test_french_subject(self):
        enter(self, pk_activity_shell(self.env))
        self.env['ir.module.module']._load_module_terms(
            ['mail', 'bemade_portal_kit_activities'], ['fr_FR'], overwrite=True)
        self.avery.lang = 'fr_FR'
        self._assign(self.avery, summary='Remplir')
        mails = self._kit_mails(self.avery)
        self.assertEqual(len(mails), 1)
        self.assertIn('vous est attribuée', mails.subject)
        self.assertIn('Ouvrir la tâche', mails.body_html)

    # UC-M7
    def test_french_footer_once(self):
        enter(self, pk_activity_shell(self.env))
        self.env['res.lang']._activate_lang('fr_CA')
        self.env['ir.module.module']._load_module_terms(
            ['mail', 'bemade_portal_kit_activities'], ['fr_FR', 'fr_CA'], overwrite=True)
        for lang, user in (('fr_FR', self.avery), ('fr_CA', self.blake)):
            with self.subTest(lang=lang):
                user.lang = lang
                self._assign(user, summary='Remplir')
                body = self._kit_mails(user).body_html
                # The layout's hidden inbox preview repeats the body's start: drop it.
                body = re.sub(r'<div style="display: none;.*?</div>', '', body, count=1, flags=re.S)
                self.assertEqual(body.count("Vous choisissez ces courriels"), 1, body)
                self.assertIn('Réglages › Notifications.', body)
                self.assertNotIn('Paramètres', body)
