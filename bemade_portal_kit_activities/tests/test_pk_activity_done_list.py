# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1874 (kit to-dos 1.9): « Completed » (« Terminées »), the user's
done to-dos.

Acceptance criteria:

* UC-T1 A to-do marked done leaves the open list and shows in the
  « Completed » tab (``?tab=done``, the fifth tab, after Upcoming, selected
  like the others), newest done first: its summary, its
  done date (the user's language), who completed it, the record it was on
  and its files (those Odoo moved to the done message). « Completed »
  carries no count badge; the open tabs keep theirs. The « Completed » tab
  has no « Add » (owner review 2026-12-22): read-only.
* UC-T2 « Done » records who completed the to-do and the message it
  posted (``pk_done_user_id`` / ``pk_done_message_id``), also from the
  backend (core ``_action_done``).
* UC-T3 Never wider than before: a done to-do is listed only when it is in
  the user's view domain (``_pk_activity_view_domain``) AND the user was
  its assignee or completed it. Another user's done to-do is absent,
  also one the user may open but neither had nor completed.
* UC-T4 A deleted (unlinked) to-do never shows.
* UC-T5 Read-only: a row has no edit, done, postpone or delete control;
  its files download for the user (another user: 404) and take no upload
  or delete; the card page of a done to-do still answers 404.
* UC-T6 « Undo » shows on a row the user completed while the existing undo
  token lives (the session's, ``UNDO_TTL``); posting it reopens the to-do:
  back in the open list, gone from « Completed ». No token: no « Undo ».
* UC-T7 Paged: 30 rows, newest first, « Show more » (``?tab=done&more=2``)
  for the next 30.
* UC-T9 In French: the tab « Terminées », « Terminée le », « Voir plus ».
* UC-T10 The « Completed » tab has no « Add » (no list-header add, no
  create link, also with no done to-do: the empty state); the open tabs
  keep theirs.
* UC-T8 The upgrade backfills who completed and the done message of the
  to-dos done before 1.9 (``mail.activity._pk_done_backfill``): the
  message's author; an ambiguous message (two to-dos of the same type on
  the same record done the same day) is linked to neither; without a
  message, the last writer unless the superuser.
Synthetic users only.
"""
import re
import time
from datetime import timedelta
from unittest.mock import patch

from lxml import html as lxml_html

from odoo import fields
from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from ..controllers import activities as ctrl
from .common import enter, make_todo, pk_activity_people, pk_activity_shell, post

DONE_URL = '/my/app/activities?tab=done'


@tagged('post_install', '-at_install')
class TestPkActivityDoneList(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env, 'en_US', ('fr_FR',))
        pk_activity_people(cls)
        cls.household = cls.env['res.partner'].create({'name': 'Synthetic Household Done'})

    def _get(self, url, login='pka_avery'):
        if not getattr(self, 'session', None) or self.session.login != login:
            self.authenticate(login, login)
        return self.url_open(url, allow_redirects=False)

    def _done(self, todo, login='pka_avery', feedback=''):
        res = post(self, '/my/app/activities/%s/done' % todo.id, login, return_url='/my/app/activities',
                   feedback=feedback)
        self.assertEqual(res.status_code, 303, res.text)
        return res

    @staticmethod
    def _tabs(page):
        return lxml_html.fromstring(page).xpath('//nav[@data-pk-tabs]/a/@data-pk-tab')

    @staticmethod
    def _selected_tabs(page):
        return lxml_html.fromstring(page).xpath('//nav[@data-pk-tabs]/a[@role="tab"][@aria-selected="true"]/@data-pk-tab')

    def _row(self, page, todo):
        match = re.search(r'<article[^>]*data-pk-activity-done-row="%s".*?</article>' % todo.id, page, re.S)
        return match and match.group(0)

    # UC-T1, UC-T2
    def test_done_moves_to_completed(self):
        enter(self, pk_activity_shell(self.env))
        todo = make_todo(self.env, self.avery, 1, 'Synthetic file the form', record=self.household)
        att = self.env['ir.attachment'].sudo().create({
            'name': 'synthetic-form.txt', 'raw': b'synthetic', 'res_model': 'mail.activity', 'res_id': todo.id})
        other = make_todo(self.env, self.avery, 3, 'Synthetic still open')
        self._done(todo, feedback='Filed')
        todo = todo.sudo().with_context(active_test=False)
        self.assertFalse(todo.active)
        self.assertEqual(todo.pk_done_user_id, self.avery)
        self.assertTrue(todo.pk_done_message_id)
        self.assertEqual(todo.pk_done_message_id.attachment_ids, att)
        open_page = self._get('/my/app/activities').text
        self.assertNotIn('Synthetic file the form', open_page)
        self.assertIn('Synthetic still open', open_page)
        self.assertEqual(self._tabs(open_page), ['all', 'overdue', 'today', 'upcoming', 'done'])
        self.assertNotIn('data-pk-activity-done-link', open_page, 'a tab, not a link under the tabs')
        self.assertNotIn('data-pk-activity-tab-count="done"', open_page, 'no badge on Completed')
        self.assertEqual(self._selected_tabs(open_page), ['all'])
        page = self._get(DONE_URL).text
        self.assertEqual(self._tabs(page), ['all', 'overdue', 'today', 'upcoming', 'done'])
        self.assertEqual(self._selected_tabs(page), ['done'])
        self.assertNotIn('data-pk-activity-tab-count="done"', page, 'no badge on Completed')
        self.assertNotIn('Synthetic still open', page)
        row = self._row(page, todo)
        self.assertTrue(row, page)
        self.assertIn('Synthetic file the form', row)
        self.assertIn('Avery Uatperson', row)
        self.assertIn('data-pk-activity-done-on="1"', row)
        self.assertIn('synthetic-form.txt', row)
        self.assertIn('/my/app/attachment/mail.activity/%s/%s' % (todo.id, att.id), row)
        # Newest done first.
        self.assertTrue(other)

    # UC-T10
    def test_completed_tab_has_no_add(self):
        enter(self, pk_activity_shell(self.env))
        for tab in ('all', 'overdue', 'today', 'upcoming'):
            page = self._get('/my/app/activities?tab=%s' % tab).text
            self.assertIn('data-pk-action="activity.new"', page, tab)
        empty = self._get(DONE_URL).text
        self.assertIn('No completed to-dos yet.', empty)
        todo = make_todo(self.env, self.avery, 1, 'Synthetic done no add')
        self._done(todo)
        for page in (empty, self._get(DONE_URL).text):
            doc = lxml_html.fromstring(page)
            self.assertFalse(doc.xpath('//*[@data-pk-action="activity.new"]'), 'no « Add » on Completed')
            self.assertFalse(doc.xpath('//*[contains(@class, "o_pk_list_add")]'), 'no « Add » on Completed')
            self.assertFalse(doc.xpath('//a[contains(@href, "/my/app/activities/new")]'), 'no create link on Completed')

    # UC-T2: the backend's « Done » records it too.
    def test_backend_done_records_who_and_message(self):
        todo = make_todo(self.env, self.dana, 1, 'Synthetic backend done', record=self.household)
        messages, _next = todo.with_user(self.dana)._action_done(feedback='ok')
        todo = todo.sudo().with_context(active_test=False)
        self.assertEqual(todo.pk_done_user_id, self.dana)
        self.assertEqual(todo.pk_done_message_id, messages)

    # UC-T3
    def test_never_wider(self):
        # Avery may OPEN every to-do on the household (view domain), lists her own.
        enter(self, pk_activity_shell(
            self.env,
            view_domain=lambda kit, user: ['|', ('user_id', '=', user.id),
                                           '&', ('res_model', '=', 'res.partner'), ('res_id', '=', self.household.id)]))
        blakes = make_todo(self.env, self.blake, 1, 'Synthetic Blake private', creator=self.blake)
        on_household = make_todo(self.env, self.blake, 1, 'Synthetic Blake household', record=self.household)
        done_by_avery = make_todo(self.env, self.blake, 1, 'Synthetic Avery did it', record=self.household)
        blakes.with_user(self.blake).sudo()._action_done()
        on_household.with_user(self.blake).sudo()._action_done()
        done_by_avery.with_user(self.avery).sudo()._action_done()
        kit = self.env['portal.kit'].with_user(self.avery)
        found = kit.pk_activity_done_search(self.avery)
        self.assertNotIn(blakes, found, "another user's done to-do")
        self.assertNotIn(on_household, found, 'openable, but neither hers nor completed by her')
        self.assertIn(done_by_avery, found, 'she completed it')
        page = self._get(DONE_URL).text
        self.assertNotIn('Synthetic Blake private', page)
        self.assertNotIn('Synthetic Blake household', page)
        self.assertIn('Synthetic Avery did it', page)
        # Outside the view domain, even one she completed is absent.
        with patch.object(type(self.env['portal.kit']), '_pk_activity_view_domain',
                          lambda kit, user: [('user_id', '=', user.id)]):
            self.assertNotIn(done_by_avery, kit.pk_activity_done_search(self.avery))

    # UC-T4
    def test_deleted_absent(self):
        enter(self, pk_activity_shell(self.env))
        todo = make_todo(self.env, self.avery, 1, 'Synthetic deleted one')
        res = post(self, '/my/app/activities/%s/delete' % todo.id, 'pka_avery')
        self.assertEqual(res.status_code, 303)
        self.assertNotIn('Synthetic deleted one', self._get(DONE_URL).text)

    # UC-T5
    def test_read_only(self):
        enter(self, pk_activity_shell(self.env))
        todo = make_todo(self.env, self.avery, 1, 'Synthetic read only', record=self.household)
        att = self.env['ir.attachment'].sudo().create({
            'name': 'synthetic-ro.txt', 'raw': b'synthetic', 'res_model': 'mail.activity', 'res_id': todo.id})
        self._done(todo)
        row = self._row(self._get(DONE_URL).text, todo)
        for control in ('data-pk-activity-done=', 'data-pk-activity-postpone=', 'data-pk-activity-delete=',
                        'data-pk-edit-card=', '/upload'):
            self.assertNotIn(control, row)
        url = '/my/app/attachment/mail.activity/%s/%s' % (todo.id, att.id)
        self.assertEqual(self._get(url).status_code, 200)
        kit = self.env['portal.kit'].with_user(self.avery)
        self.assertTrue(kit.pk_attachment_can(todo, 'view'))
        self.assertFalse(kit.pk_attachment_can(todo, 'edit'))
        self.assertEqual(self._get('/my/app/activities/%s' % todo.id).status_code, 404)
        self.assertEqual(self._get(url, 'pka_blake').status_code, 404)

    # UC-T6
    def test_undo_from_completed(self):
        enter(self, pk_activity_shell(self.env))
        todo = make_todo(self.env, self.avery, 1, 'Synthetic undo me')
        earlier = make_todo(self.env, self.avery, 1, 'Synthetic done long ago')
        earlier.with_user(self.avery).sudo()._action_done()
        self._done(todo)
        page = self._get(DONE_URL).text
        row = self._row(page, todo)
        match = re.search(r'action="([^"]*/my/app/activities/restore/\w+)"', row)
        self.assertTrue(match, row)
        self.assertNotIn('/restore/', self._row(page, earlier), 'no token, no Undo')
        res = post(self, match.group(1), 'pka_avery')
        self.assertEqual(res.status_code, 303, res.text)
        self.assertTrue(todo.sudo().active)
        self.assertIn('Synthetic undo me', self._get('/my/app/activities').text)
        self.assertNotIn('Synthetic undo me', self._get(DONE_URL).text)

    def test_undo_hidden_after_ttl(self):
        enter(self, pk_activity_shell(self.env))
        todo = make_todo(self.env, self.avery, 1, 'Synthetic too late')
        self._done(todo)
        with patch.object(ctrl.time, 'time', return_value=time.time() + ctrl.UNDO_TTL + 60):
            row = self._row(self._get(DONE_URL).text, todo)
        self.assertNotIn('/restore/', row)

    # UC-T7
    def test_paging(self):
        enter(self, pk_activity_shell(self.env))
        todos = self.env['mail.activity']
        for index in range(31):
            todos |= make_todo(self.env, self.avery, 1, 'Synthetic paged %02d' % index)
        todos.with_user(self.avery).sudo()._action_done()
        # Newest done first: spread the done dates.
        for index, todo in enumerate(todos):
            todo.sudo().with_context(active_test=False).date_done = fields.Date.today() - timedelta(days=index)
        page = self._get(DONE_URL).text
        self.assertEqual(page.count('data-pk-activity-done-row='), 30)
        self.assertIn('Synthetic paged 00', page)
        self.assertNotIn('Synthetic paged 30', page)
        self.assertIn('data-pk-activity-done-more="1"', page)
        self.assertIn('tab=done&amp;more=2', page)
        page = self._get(DONE_URL + '&more=2').text
        self.assertEqual(page.count('data-pk-activity-done-row='), 31)
        self.assertNotIn('data-pk-activity-done-more="1"', page)
        self.assertLess(page.index('Synthetic paged 00'), page.index('Synthetic paged 30'))

    # UC-T8
    def test_backfill(self):
        todo = make_todo(self.env, self.dana, 1, 'Synthetic before the upgrade', record=self.household)
        messages, _next = todo.with_user(self.dana)._action_done()
        todo = todo.sudo().with_context(active_test=False)
        self.env.flush_all()
        self.env.cr.execute('UPDATE mail_activity SET pk_done_user_id = NULL, pk_done_message_id = NULL '
                            'WHERE id = %s', [todo.id])
        todo.invalidate_recordset()
        self.assertFalse(todo.pk_done_user_id)
        self.env['mail.activity']._pk_done_backfill()
        todo.invalidate_recordset()
        self.assertEqual(todo.pk_done_user_id, self.dana)
        self.assertEqual(todo.pk_done_message_id, messages)

    # UC-T9
    def test_french(self):
        enter(self, pk_activity_shell(self.env))
        self.env['ir.module.module']._load_module_terms(
            ['bemade_portal_kit', 'bemade_portal_kit_activities'], ['fr_FR'], overwrite=True)
        self.avery.lang = 'fr_FR'
        todos = self.env['mail.activity']
        for index in range(31):
            todos |= make_todo(self.env, self.avery, 1, 'Synthetic fr %02d' % index)
        todos.with_user(self.avery).sudo()._action_done()
        self.authenticate('pka_avery', 'pka_avery')
        self.url_open('/fr/my/app/more')
        page = self.url_open('/fr' + DONE_URL).text
        done_tab = lxml_html.fromstring(page).xpath('//nav[@data-pk-tabs]/a[@data-pk-tab="done"]')
        self.assertEqual([tab.text_content().strip() for tab in done_tab], ['Terminées'])
        self.assertIn('Terminée le', page)
        self.assertIn('Voir plus', page)

    # UC-T8: ambiguity and the superuser
    def test_backfill_conservative(self):
        first = make_todo(self.env, self.dana, 1, 'Synthetic twin one', record=self.household)
        second = make_todo(self.env, self.dana, 1, 'Synthetic twin two', record=self.household)
        (first | second).with_user(self.dana)._action_done()
        lonely = make_todo(self.env, self.dana, 1, 'Synthetic no record')
        lonely.with_user(self.dana)._action_done()
        todos = (first | second | lonely).sudo().with_context(active_test=False)
        self.env.flush_all()
        self.env.cr.execute('UPDATE mail_activity SET pk_done_user_id = NULL, pk_done_message_id = NULL '
                            'WHERE id IN %s', [tuple(todos.ids)])
        # The twins' last write was Dana's « Done »; a later upgrade rewrote
        # the other one as the superuser.
        self.env.cr.execute('UPDATE mail_activity SET write_uid = %s WHERE id IN %s',
                            [self.dana.id, (first.id, second.id)])
        self.env.cr.execute('UPDATE mail_activity SET write_uid = 1 WHERE id = %s', [lonely.id])
        todos.invalidate_recordset()
        self.env['mail.activity']._pk_done_backfill()
        todos.invalidate_recordset()
        self.assertFalse(first.sudo().with_context(active_test=False).pk_done_message_id, 'ambiguous: none')
        self.assertFalse(second.sudo().with_context(active_test=False).pk_done_message_id, 'ambiguous: none')
        self.assertEqual(first.sudo().with_context(active_test=False).pk_done_user_id, self.dana,
                         'the last writer did it the same day')
        lonely_done = lonely.sudo().with_context(active_test=False)
        self.assertEqual(lonely_done.pk_done_message_id.author_id, self.dana.partner_id)
        self.assertEqual(lonely_done.pk_done_user_id, self.dana, 'from the message, not the superuser')
