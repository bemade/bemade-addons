# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: a to-do's card (``/my/app/activities/<id>``, the e-mail's
target).

Acceptance criteria:

* UC-C1 The card shows the summary, the due date, the note, who created it
  and the « Done » button; an actor gets the pencil and the lazy edit
  fields (summary, due date with ``min`` = today, note).
* UC-C2 The linked-record row shows when ``_pk_activity_record_link``
  gives one (a consumer's link to a record that is not a
  ``portal.mixin``); a personal to-do on the user's own partner has none
  by default.
* UC-C3 A to-do created by the superuser or OdooBot reads « Created
  automatically »; one created by a person names them.
* UC-C4 A non-actor (a consumer domain lets them see it) gets a read-only
  card: no pencil, no edit fields, no « Done », no trash.
Synthetic users only.
"""
from odoo import fields
from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from .common import enter, local_today, make_todo, pk_activity_people, pk_activity_shell


@tagged('post_install', '-at_install')
class TestPkActivityCard(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_activity_people(cls)
        cls.family = cls.env['res.partner'].create({'name': 'Synthetic Family Uat', 'is_company': True})
        cls.todo = make_todo(cls.env, cls.avery, 3, 'Bring the forms', note='<p>Second floor office</p>',
                             creator=cls.dana)
        cls.bot_todo = make_todo(cls.env, cls.avery, 1, 'Call the family', record=cls.family,
                                 creator=cls.env.ref('base.user_root'))
        cls.blakes = make_todo(cls.env, cls.blake, 1, 'Blake team task', creator=cls.dana)

    def _get(self, activity, login='pka_avery'):
        self.authenticate(login, login)
        return self.url_open('/my/app/activities/%s' % activity.id, allow_redirects=False)

    # UC-C1
    def test_card_content_and_edit(self):
        enter(self, pk_activity_shell(self.env))
        res = self._get(self.todo)
        self.assertEqual(res.status_code, 200)
        html = res.text
        self.assertIn('Bring the forms', html)
        self.assertIn('Second floor office', html)
        self.assertIn('Dana Staffperson', html)
        self.assertIn('data-pk-activity-done="%s"' % self.todo.id, html)
        self.assertIn('data-pk-edit-toggle', html)
        self.assertIn('pk_mail_activity_%s_summary' % self.todo.id, html)
        self.assertIn('pk_mail_activity_%s_note' % self.todo.id, html)
        self.assertIn('&#34;min&#34;: &#34;%s&#34;' % fields.Date.to_string(local_today()), html)
        self.assertIn('data-pk-fragment="mail.activity:%s:head"' % self.todo.id, html)

    # UC-C2
    def test_record_link(self):
        enter(self, pk_activity_shell(self.env))
        self.assertNotIn('data-pk-activity-link', self._get(self.bot_todo).text)
        enter(self, pk_activity_shell(self.env, link=lambda kit, act: {
            'url': '/my/family/%s' % act.res_id, 'label': act.sudo().res_name, 'icon': 'user'}
            if act.res_model == 'res.partner' and act.res_id == self.family.id else None))
        html = self._get(self.bot_todo).text
        self.assertIn('data-pk-activity-link', html)
        self.assertIn('href="/my/family/%s"' % self.family.id, html)
        self.assertIn('Synthetic Family Uat', html)
        self.assertNotIn('data-pk-activity-link', self._get(self.todo).text)

    # UC-C3
    def test_created_automatically(self):
        enter(self, pk_activity_shell(self.env))
        self.assertIn('Created automatically', self._get(self.bot_todo).text)
        bot = self.env.ref('base.partner_root').user_ids[:1]
        if bot:
            self.bot_todo.sudo().create_uid = bot  # OdooBot
        self.assertIn('Created automatically', self._get(self.bot_todo).text)
        self.assertNotIn('Created automatically', self._get(self.todo).text)

    # UC-C4
    def test_non_actor_read_only(self):
        team = (self.avery | self.blake).ids
        enter(self, pk_activity_shell(self.env, domain=lambda kit, user: [('user_id', 'in', team)]))
        res = self._get(self.blakes)
        self.assertEqual(res.status_code, 200)
        html = res.text
        self.assertIn('Blake team task', html)
        self.assertNotIn('data-pk-edit-toggle', html)
        self.assertNotIn('pk_mail_activity_%s_summary' % self.blakes.id, html)
        self.assertNotIn('data-pk-activity-done="%s"' % self.blakes.id, html)
        self.assertNotIn('data-pk-activity-delete="%s"' % self.blakes.id, html)
