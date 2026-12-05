# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5690: « Postpone » (« Reporter ») on a to-do: « Tomorrow », « In a
week » or « Pick a date », with « Undo ».

Acceptance criteria:

* UC-P1 ``POST /my/app/activities/<id>/postpone`` with ``when=tomorrow``
  sets the due date to the user's tomorrow, ``when=week`` to their today
  + 7: counted from TODAY in the user's time zone (not UTC, not the old
  due date).
* UC-P2 ``when=date`` sets the picked date; a past date (before the user's
  today) is refused with an error toast (« The due date cannot be in the
  past. »), no date with « Please choose a date. »; the due date is
  unchanged.
* UC-P3 The answer is a toast « To-do postponed to <date>. » (the date in
  the user's language, « Tâche reportée au 5 déc. 2026. » in French) with
  « Undo »; the undo puts the previous due date back (« Due date
  restored. ») and lands back on the page the toast was on. The token is
  single-use.
* UC-P4 A non-actor (``_pk_activity_can_act`` false) is refused (403), a
  to-do outside the viewer's view domain answers 404; nothing changes.
* UC-P5 An actor sees « Postpone » just before « Done » (which stays the
  last action) on each list row and
  on the card page, and the page holds the postpone sheet (« Tomorrow »,
  « In a week », a date input with today as its minimum); a viewer who
  can't act sees no « Postpone ».
* UC-P6 The postpone lands back on the form's ``return_url`` (the list's
  tab, a record's page); from the card page, on the card.
* UC-P7 At a phone width (360 px), in fr_CA (tour ``pk_activity_postpone``):
  a list row's « Reporter » › « Demain » shows « Tâche reportée au … »,
  « Annuler » restores; on the card, « Choisir une date » with a past date
  is refused.
Synthetic users only.
"""
import re
from datetime import date
from urllib.parse import urlsplit

from freezegun import freeze_time

from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from .common import enter, make_todo, pk_activity_people, pk_activity_shell, post

# 03:30 UTC on 5 Dec = 22:30 on 4 Dec in Toronto (the users' time zone):
# their today is the 4th, UTC's the 5th.
NOW = '2026-12-05 03:30:00'
TODAY = date(2026, 12, 4)
UNDO_RE = r'action="([^"]*/my/app/activities/restore/\w+)"'


@tagged('post_install', '-at_install')
class TestPkActivityPostpone(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env, 'en_US', ('fr_CA',))
        pk_activity_people(cls)

    def setUp(self):
        super().setUp()
        self.todo = make_todo(self.env, self.avery, 0, 'Synthetic postpone me', creator=self.dana)
        self.todo.date_deadline = date(2026, 12, 2)  # overdue on the 4th

    def _postpone(self, login='pka_avery', todo=None, **data):
        data.setdefault('return_url', '/my/app/activities?tab=all')
        return post(self, '/my/app/activities/%s/postpone' % (todo or self.todo).id, login, **data)

    def _deadline(self):
        self.todo.invalidate_recordset()
        return self.todo.sudo().date_deadline

    # UC-P1
    def test_tomorrow_from_users_today(self):
        enter(self, pk_activity_shell(self.env))
        with freeze_time(NOW):
            res = self._postpone(when='tomorrow')
        self.assertEqual(res.status_code, 303, res.text)
        self.assertEqual(self._deadline(), date(2026, 12, 5))

    def test_week_from_users_today(self):
        enter(self, pk_activity_shell(self.env))
        with freeze_time(NOW):
            res = self._postpone(when='week')
        self.assertEqual(res.status_code, 303, res.text)
        self.assertEqual(self._deadline(), date(2026, 12, 11))

    # UC-P2
    def test_picked_date(self):
        enter(self, pk_activity_shell(self.env))
        with freeze_time(NOW):
            self._postpone(when='date', date='2026-12-20')
        self.assertEqual(self._deadline(), date(2026, 12, 20))
        with freeze_time(NOW):
            self._postpone(when='date', date='2026-12-04')
        self.assertEqual(self._deadline(), TODAY, "today is not in the past")

    def test_past_date_refused(self):
        enter(self, pk_activity_shell(self.env))
        with freeze_time(NOW):
            res = self._postpone(when='date', date='2026-12-03')
            self.assertEqual(res.status_code, 303, res.text)
            page = self.url_open(res.headers['Location']).text
        self.assertEqual(self._deadline(), date(2026, 12, 2))
        self.assertIn('The due date cannot be in the past.', page)
        self.assertNotRegex(page, UNDO_RE)

    def test_missing_or_bad_date_refused(self):
        enter(self, pk_activity_shell(self.env))
        with freeze_time(NOW):
            page = self.url_open(self._postpone(when='date', date='').headers['Location']).text
            self.assertIn('Please choose a date.', page)
            page = self.url_open(self._postpone(when='date', date='not-a-date').headers['Location']).text
            self.assertIn('Please enter a valid date.', page)
            res = self._postpone(when='someday')
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self._deadline(), date(2026, 12, 2))

    # UC-P3
    def test_toast_and_undo(self):
        enter(self, pk_activity_shell(self.env))
        with freeze_time(NOW):
            res = self._postpone(when='tomorrow')
            self.assertEqual(urlsplit(res.headers['Location']).path, '/my/app/activities')
            page = self.url_open(res.headers['Location']).text
            self.assertIn('data-pk-notify="To-do postponed to Dec 5, 2026."', page)
            self.assertIn('data-pk-toast-action="Undo"', page)
            undo_url = re.search(UNDO_RE, page).group(1)
            res = self.url_open(undo_url, data={'csrf_token': self._csrf()}, allow_redirects=False,
                                headers={'Referer': self.base_url() + '/my/app/activities?tab=today'})
            self.assertEqual(res.status_code, 303, res.text)
            self.assertEqual(self._deadline(), date(2026, 12, 2))
            location = urlsplit(res.headers['Location'])
            self.assertEqual((location.path, location.query), ('/my/app/activities', 'tab=today'))
            self.assertIn('Due date restored.', self.url_open(res.headers['Location']).text)
            # Single use.
            self._postpone(when='week')
            self.url_open(undo_url, data={'csrf_token': self._csrf()}, allow_redirects=False)
        self.assertEqual(self._deadline(), date(2026, 12, 11))

    def test_undo_back_on_a_record_page(self):
        """The undo lands back on the page the toast was on, a record's page
        too (a consumer's record-context list)."""
        enter(self, pk_activity_shell(self.env))
        with freeze_time(NOW):
            page = self.url_open(self._postpone(when='tomorrow').headers['Location']).text
            undo_url = re.search(UNDO_RE, page).group(1)
            res = self.url_open(undo_url, data={'csrf_token': self._csrf()}, allow_redirects=False,
                                headers={'Referer': self.base_url() + '/my/app/more'})
        self.assertEqual(urlsplit(res.headers['Location']).path, '/my/app/more')
        self.assertEqual(self._deadline(), date(2026, 12, 2))

    def test_toast_french(self):
        enter(self, pk_activity_shell(self.env))
        self.env['ir.module.module']._load_module_terms(
            ['bemade_portal_kit', 'bemade_portal_kit_activities'], ['fr_CA'], overwrite=True)
        self.avery.lang = 'fr_CA'
        self.authenticate('pka_avery', 'pka_avery')
        self.opener.cookies.set('frontend_lang', 'fr_CA', domain=urlsplit(self.base_url()).hostname, path='/')
        with freeze_time(NOW):
            res = self._postpone(when='tomorrow')
            page = self.url_open(res.headers['Location']).text
        self.assertIn('data-pk-notify="Tâche reportée au 5 déc. 2026."', page)
        self.assertIn('data-pk-toast-action="Annuler"', page)

    def _csrf(self):
        from odoo.addons.bemade_portal_kit.tests.common import pk_csrf
        return pk_csrf(self, '/my/app/more')

    # UC-P4
    def test_non_actor_refused(self):
        enter(self, pk_activity_shell(self.env, can_act=lambda kit, activity: False))
        with freeze_time(NOW):
            res = self._postpone(when='tomorrow')
        self.assertEqual(res.status_code, 403)
        self.assertEqual(self._deadline(), date(2026, 12, 2))

    def test_outside_view_domain_404(self):
        enter(self, pk_activity_shell(self.env))
        with freeze_time(NOW):
            res = self._postpone(login='pka_blake', when='tomorrow')
        self.assertEqual(res.status_code, 404)
        self.assertEqual(self._deadline(), date(2026, 12, 2))

    # UC-P5
    def test_button_and_sheet_for_actor(self):
        enter(self, pk_activity_shell(self.env))
        self.authenticate('pka_avery', 'pka_avery')
        with freeze_time(NOW):
            listing = self.url_open('/my/app/activities').text
            card = self.url_open('/my/app/activities/%s' % self.todo.id).text
        for page in (listing, card):
            self.assertIn('data-pk-activity-postpone="%s"' % self.todo.id, page)
            # « Done » stays the last action (a consumer's tour relies on it).
            self.assertLess(page.index('data-pk-activity-postpone="%s"' % self.todo.id),
                            page.index('data-pk-activity-done="%s"' % self.todo.id))
            self.assertIn('id="pk_activity_postpone_sheet"', page)
            self.assertIn('data-pk-activity-form="postpone"', page)
            self.assertRegex(page, r'name="when"[^>]*value="tomorrow"')
            self.assertRegex(page, r'name="when"[^>]*value="week"')
            self.assertRegex(page, r'name="when"[^>]*value="date"')
            self.assertRegex(page, r'<input[^>]*type="date"[^>]*name="date"[^>]*min="2026-12-04"')

    def test_no_button_for_viewer(self):
        enter(self, pk_activity_shell(self.env, can_act=lambda kit, activity: False))
        self.authenticate('pka_avery', 'pka_avery')
        listing = self.url_open('/my/app/activities').text
        card = self.url_open('/my/app/activities/%s' % self.todo.id).text
        self.assertIn('Synthetic postpone me', listing)
        for page in (listing, card):
            self.assertNotIn('data-pk-activity-postpone=', page)

    # UC-P6
    def test_card_page_lands_on_card(self):
        enter(self, pk_activity_shell(self.env))
        self.authenticate('pka_avery', 'pka_avery')
        card = self.url_open('/my/app/activities/%s' % self.todo.id).text
        form = re.search(r'<form[^>]*data-pk-activity-form="postpone".*?</form>', card, re.S).group(0)
        self.assertIn('name="return_url" value="/my/app/activities/%s"' % self.todo.id, form)
        with freeze_time(NOW):
            res = self._postpone(when='week', return_url='/my/app/activities/%s' % self.todo.id)
        self.assertEqual(urlsplit(res.headers['Location']).path, '/my/app/activities/%s' % self.todo.id)
        with freeze_time(NOW):
            res = self._postpone(when='week', return_url='https://elsewhere.example.com/')
        self.assertEqual(urlsplit(res.headers['Location']).path, '/my/app/activities')


@tagged('post_install', '-at_install')
class TestPkActivityPostponeTour(HttpCase):
    browser_size = '360x780'
    touch_enabled = True

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env, 'en_US', ('fr_CA',))
        cls.env['ir.module.module']._load_module_terms(
            ['mail', 'bemade_portal_kit', 'bemade_portal_kit_activities'], ['fr_CA'], overwrite=True)
        pk_activity_people(cls)
        cls.avery.lang = 'fr_CA'

    # UC-P7
    def test_phone_tour_french(self):
        enter(self, pk_activity_shell(self.env))
        todo = make_todo(self.env, self.avery, 3, 'Synthetic tour postpone', creator=self.dana)
        before = todo.date_deadline
        self.start_tour('/my/app/activities', 'pk_activity_postpone', login='pka_avery',
                        cookies={'frontend_lang': 'fr_CA'})
        todo.invalidate_recordset()
        self.assertEqual(todo.date_deadline, before, "« Annuler » restored it; the past date was refused")
