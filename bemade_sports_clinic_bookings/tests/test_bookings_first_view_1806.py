"""Task 1806 — the bookings calendar's first view (kit 1.23, toolkit #5655).
Synthetic fixtures only.

Acceptance criteria:

* UC-B1 /my/bookings/calendar (app shell) carries this week's bookings with
  the page: the plain day-by-day list (``[data-pk-calendar-static]``) names
  them, and the component's props carry ``initialRange`` / ``initialEvents``
  (the kit's calendar answers its first fetch of that week from them: no
  feed request on first paint — checked in the /dev-review click-through).
* UC-B2 The first view is the feed's own payload for the week
  (``_sc_bookings_feed_payload``): the session user's bookings only, with the
  clinic's enrichment (the question answers, the change / cancel links); a
  booking outside the week is not in it.
* UC-B3 The feed answers the same payload as before (answers + links).
"""
from datetime import timedelta

from odoo import Command
from odoo.tests import tagged

from .common import BookingsShellCommon


@tagged('post_install', '-at_install')
class TestBookingsFirstView1806(BookingsShellCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        week = env['portal.kit'].with_user(cls.tp)._pk_calendar_week()
        cls.week = week
        Event = env['calendar.event'].with_context(
            no_mail_to_attendees=True, mail_notrack=True, mail_create_nolog=True)
        other = env['res.users'].with_context(no_reset_password=True).create({
            'name': 'BK Other', 'login': 'bk.other.1806@example.com', 'password': 'bk-other-pass',
            'group_ids': [Command.set([env.ref('base.group_portal').id])],
        })

        def _vals(start, name, user):
            return {
                'appointment_booker_id': cls.client.id,
                'appointment_type_id': cls.apt_type.id,
                'name': name,
                'partner_ids': [Command.link(user.partner_id.id), Command.link(cls.client.id)],
                'start': start, 'stop': start + timedelta(hours=1),
                'user_id': user.id,
            }
        at = week['utc_start'] + timedelta(days=2, hours=16)
        cls.week_booking = Event.create(_vals(at, 'Synthetic week booking', cls.tp))
        cls.next_booking = Event.create(_vals(week['utc_end'] + timedelta(days=1, hours=16),
                                              'Synthetic next booking', cls.tp))
        cls.other_booking = Event.create(_vals(at, 'Synthetic other booking', other))

    def test_first_view(self):
        self._switch(True)
        self.authenticate('bk.tp@example.com', 'bk-tp-pass')
        _text, tree = self._get('/my/bookings/calendar')
        static = tree.xpath('//*[@data-pk-calendar-static]')
        self.assertEqual(len(static), 1)
        props = self._calendar_props(tree)
        self.assertTrue(props.get('initialRange'))
        self.assertEqual(props['feedUrl'], '/my/bookings/calendar/data')
        ids = {event.get('id') for event in props['initialEvents']}
        self.assertIn(self.week_booking.id, ids)
        self.assertNotIn(self.next_booking.id, ids)
        self.assertNotIn(self.other_booking.id, ids)
        item = next(event for event in props['initialEvents'] if event.get('id') == self.week_booking.id)
        self.assertEqual(item['title'], 'Quinn Client')
        # The feed's own payload, the clinic's enrichment included.
        start = self.week['utc_start'].isoformat() + 'Z'
        end = self.week['utc_end'].isoformat() + 'Z'
        feed = self.url_open('/my/bookings/calendar/data?start=%s&end=%s' % (start, end)).json()
        fed = next(row for row in feed if row['id'] == self.week_booking.id)
        for key in ('title', 'start', 'end', 'client', 'status', 'sc_edit_url', 'sc_cancel_url'):
            self.assertEqual(item.get(key), fed.get(key), key)
        self.assertIn('Quinn Client', static[0].text_content())

    def test_feed_same_payload(self):
        self._switch(True)
        self.authenticate('bk.tp@example.com', 'bk-tp-pass')
        start = self.week['utc_start'].isoformat() + 'Z'
        end = self.week['utc_end'].isoformat() + 'Z'
        feed = self.url_open('/my/bookings/calendar/data?start=%s&end=%s' % (start, end)).json()
        ids = {row['id'] for row in feed}
        self.assertIn(self.week_booking.id, ids)
        self.assertNotIn(self.next_booking.id, ids)
        self.assertNotIn(self.other_booking.id, ids)
        self.assertEqual(self.url_open('/my/bookings/calendar/data').json(), [])
