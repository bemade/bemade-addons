# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: « New to-do ».

Acceptance criteria:

* UC-N1 The form (``/my/app/activities/new``) has the summary, the due
  date (``min`` today), the note; the assignee only when the set holds
  someone else than me.
* UC-N2 A portal user creates a personal to-do: on their own partner, the
  To-Do type, assigned to them, the note kept; no e-mail to themself.
* UC-N3 On a record the consumer allows (``_pk_activity_create_on``): the
  to-do is on that record; a record it refuses answers 404 (form and
  POST), nothing created.
* UC-N4 A past due date, a blank summary or an assignee outside the set is
  refused (an error toast back on the form), nothing created.
* UC-N5 An internal user who assigns a to-do to another user: that user is
  the assignee (and is e-mailed through Odoo's own path).
* UC-N6 (task 5695) A create that carries a safe ``return_url`` (a record's
  page) lands back there with « To-do created. »; without one (the list's
  « New to-do ») it opens the new card; an unsafe one (off-site,
  ``//host``) counts as absent (the card), never an off-site redirect. The
  form carries no ``return_url`` field when the link gave none (its Cancel
  goes to the list).
Synthetic users only.
"""
import re
from datetime import timedelta

from odoo import fields
from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from .common import enter, local_today, pk_activity_people, pk_activity_shell, post


@tagged('post_install', '-at_install')
class TestPkActivityCreate(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_activity_people(cls)
        cls.family = cls.env['res.partner'].create({'name': 'Synthetic Household Uat'})
        cls.todo_type = cls.env.ref('mail.mail_activity_data_todo')

    def _create(self, login='pka_avery', **data):
        data.setdefault('summary', 'Pack the bags')
        data.setdefault('date_deadline', fields.Date.to_string(local_today() + timedelta(days=1)))
        return post(self, '/my/app/activities/create', login, **data)

    def _found(self, summary='Pack the bags'):
        return self.env['mail.activity'].sudo().search([('summary', '=', summary)])

    @staticmethod
    def _cancel_href(form):
        return re.search(r'<a class="o_pk_btn o_pk_btn_ghost" href="([^"]*)"', form).group(1)

    def _mails_to(self, user):
        return self.env['mail.mail'].sudo().search([('recipient_ids', 'in', user.partner_id.ids)])

    # UC-N1
    def test_form(self):
        enter(self, pk_activity_shell(self.env))
        self.authenticate('pka_avery', 'pka_avery')
        res = self.url_open('/my/app/activities/new')
        self.assertEqual(res.status_code, 200)
        self.assertIn('name="summary"', res.text)
        self.assertIn('name="date_deadline"', res.text)
        self.assertIn('min="%s"' % fields.Date.to_string(local_today()), res.text)
        self.assertIn('name="note"', res.text)
        self.assertNotIn('<select', res.text.split('name="summary"')[1].split('</form>')[0])
        enter(self, pk_activity_shell(self.env, assignable=lambda kit, act: self.avery | self.blake))
        res = self.url_open('/my/app/activities/new')
        self.assertIn('name="user_id"', res.text)
        self.assertIn('Blake Uatperson', res.text)

    # UC-N2
    def test_personal_todo(self):
        enter(self, pk_activity_shell(self.env))
        res = self._create(note='Line one\nLine two', user_id=str(self.avery.id))
        self.assertEqual(res.status_code, 303, res.text)
        todo = self._found()
        self.assertEqual(len(todo), 1)
        self.assertEqual((todo.res_model, todo.res_id), ('res.partner', self.avery.partner_id.id))
        self.assertEqual(todo.activity_type_id, self.todo_type)
        self.assertEqual(todo.user_id, self.avery)
        self.assertEqual(todo.create_uid, self.avery)
        self.assertIn('Line two', str(todo.note))
        self.assertFalse(self._mails_to(self.avery), 'no e-mail to oneself')
        self.assertTrue(res.headers['Location'].endswith('/my/app/activities/%s' % todo.id))

    def test_assignee_defaults_to_me(self):
        enter(self, pk_activity_shell(self.env))
        self.assertEqual(self._create().status_code, 303)
        self.assertEqual(self._found().user_id, self.avery)

    # UC-N3
    def test_consumer_record(self):
        enter(self, pk_activity_shell(self.env, create_on=lambda kit, user, model, res_id: (
            kit.env['res.partner'].sudo().browse(int(res_id)) if model == 'res.partner'
            and int(res_id) == self.family.id else (user.partner_id if not model else None))))
        self.authenticate('pka_avery', 'pka_avery')
        url = '/my/app/activities/new?model=res.partner&res_id=%s' % self.family.id
        self.assertEqual(self.url_open(url).status_code, 200)
        res = self._create(model='res.partner', res_id=str(self.family.id))
        self.assertEqual(res.status_code, 303, res.text)
        self.assertEqual(self._found().res_id, self.family.id)
        other = self.env['res.partner'].create({'name': 'Synthetic Stranger'})
        self.assertEqual(self.url_open('/my/app/activities/new?model=res.partner&res_id=%s' % other.id).status_code,
                         404)
        res = self._create(summary='Refused one', model='res.partner', res_id=str(other.id))
        self.assertEqual(res.status_code, 404)
        self.assertFalse(self._found('Refused one'))

    def test_default_refuses_records(self):
        enter(self, pk_activity_shell(self.env))
        res = self._create(summary='Refused one', model='res.partner', res_id=str(self.family.id))
        self.assertEqual(res.status_code, 404)
        self.assertFalse(self._found('Refused one'))

    # UC-N4
    def test_refusals(self):
        enter(self, pk_activity_shell(self.env))
        yesterday = fields.Date.to_string(local_today() - timedelta(days=1))
        for data in ({'date_deadline': yesterday}, {'summary': '  '}, {'user_id': str(self.blake.id)},
                     {'date_deadline': 'not-a-date'}):
            with self.subTest(data=data):
                res = self._create(**data)
                self.assertEqual(res.status_code, 303)
                self.assertIn('/my/app/activities/new', res.headers['Location'])
                page = self.url_open(res.headers['Location']).text
                self.assertIn('data-pk-flash-error', page)
        self.assertFalse(self.env['mail.activity'].sudo().search([('create_uid', '=', self.avery.id)]))

    # UC-N5
    def test_internal_assigns_other(self):
        enter(self, pk_activity_shell(self.env))
        res = self._create(login='pka_dana', user_id=str(self.env.ref('base.user_admin').id))
        self.assertEqual(res.status_code, 303, res.text)
        todo = self._found()
        self.assertEqual(todo.user_id, self.env.ref('base.user_admin'))
        self.assertEqual((todo.res_model, todo.res_id), ('res.partner', self.dana.partner_id.id))

    # UC-N6
    def test_return_url_lands_back(self):
        enter(self, pk_activity_shell(self.env))
        res = self._create(return_url='/my/app/more?from=record')
        self.assertEqual(res.status_code, 303, res.text)
        self.assertTrue(self._found())
        self.assertTrue(res.headers['Location'].endswith('/my/app/more?from=record'), res.headers['Location'])
        page = self.url_open(res.headers['Location']).text
        self.assertIn('To-do created.', page)

    def test_unsafe_return_url_opens_card(self):
        enter(self, pk_activity_shell(self.env))
        for index, unsafe in enumerate(('https://evil.example/', '//evil.example/x', '/\\evil.example', ' ')):
            with self.subTest(return_url=unsafe):
                summary = 'Unsafe %s' % index
                res = self._create(summary=summary, return_url=unsafe)
                self.assertEqual(res.status_code, 303, res.text)
                todo = self._found(summary)
                self.assertEqual(len(todo), 1)
                self.assertTrue(res.headers['Location'].endswith('/my/app/activities/%s' % todo.id),
                                res.headers['Location'])
                self.assertNotIn('evil', res.headers['Location'])

    def test_list_new_link_opens_card(self):
        enter(self, pk_activity_shell(self.env))
        self.authenticate('pka_avery', 'pka_avery')
        page = self.url_open('/my/app/activities?tab=today').text
        self.assertIn('href="/my/app/activities/new"', page)
        self.assertNotIn('/my/app/activities/new?return_url', page)

    def test_form_return_url_field(self):
        enter(self, pk_activity_shell(self.env))
        self.authenticate('pka_avery', 'pka_avery')
        form = self.url_open('/my/app/activities/new').text.split('data-pk-activity-form="create"')[1]
        self.assertNotIn('name="return_url"', form.split('</form>')[0])
        self.assertEqual(self._cancel_href(form), '/my/app/activities')
        form = self.url_open('/my/app/activities/new?return_url=/my/app/more').text.split(
            'data-pk-activity-form="create"')[1].split('</form>')[0]
        self.assertIn('name="return_url" value="/my/app/more"', form)
        self.assertEqual(self._cancel_href(form), '/my/app/more')
        form = self.url_open('/my/app/activities/new?return_url=//evil.example').text.split(
            'data-pk-activity-form="create"')[1].split('</form>')[0]
        self.assertNotIn('evil', form)

    def test_refusal_keeps_no_return_url_noise(self):
        enter(self, pk_activity_shell(self.env))
        res = self._create(summary='  ')
        self.assertNotIn('return_url', res.headers['Location'])
        res = self._create(summary='  ', return_url='/my/app/more')
        self.assertIn('return_url=%2Fmy%2Fapp%2Fmore', res.headers['Location'])
