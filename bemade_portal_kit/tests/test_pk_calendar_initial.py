# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5655 (kit 1.23): the calendar's first view, drawn by the server.

* UC-C1 ``portal.kit._pk_calendar_week()``: the week of today (Monday
  first) in the viewer's time zone, its UTC bounds to query with (DST and a
  Sunday night included).
* UC-C2 ``portal.kit._pk_calendar_initial(events)``: the week's rows in the
  viewer's time zone (a UTC event late on Sunday is Sunday in Montréal, not
  Monday), sorted (all day first, then time, then title), one row per day
  of a multi-day event, links only when ``url`` (safe ones), the colour
  dot only for a colour value; the range title and day names localized by
  babel; ``props`` JSON-safe, the range's end exclusive.
* UC-C3 The template ``pk_calendar`` with ``initial_range``: the static list
  (``[data-pk-calendar-static]``, beside the ``owl-component``, never the
  class ``o_pk_calendar``), a heading per day with events, the empty line
  for an empty week; without it the markup is the one of kit 1.22 (no
  static list).
Synthetic events only.
"""
import json
from datetime import date, datetime

from lxml import html as lxml_html

from odoo.tests import TransactionCase, tagged

TZ = 'America/Montreal'
# Wednesday 2 Dec. 2026: the week is Monday 30 Nov. – Sunday 6 Dec.
TODAY = date(2026, 12, 2)


@tagged('post_install', '-at_install')
class TestPkCalendarInitial(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.kit = cls.env['portal.kit']
        cls.env['res.lang']._activate_lang('fr_CA')
        cls.env['ir.module.module']._load_module_terms(['bemade_portal_kit'], ['fr_CA'], overwrite=True)

    # UC-C1
    def test_week_bounds(self):
        week = self.kit._pk_calendar_week(tz=TZ, today=TODAY)
        self.assertEqual((week['start'], week['end']), (date(2026, 11, 30), date(2026, 12, 7)))
        self.assertEqual(week['utc_start'], datetime(2026, 11, 30, 5, 0))
        self.assertEqual(week['utc_end'], datetime(2026, 12, 7, 5, 0))
        # A Sunday is the end of its week, a Monday the start of its own.
        self.assertEqual(self.kit._pk_calendar_week(tz=TZ, today=date(2026, 12, 6))['start'], date(2026, 11, 30))
        self.assertEqual(self.kit._pk_calendar_week(tz=TZ, today=date(2026, 12, 7))['start'], date(2026, 12, 7))
        # The DST change (1 Nov. 2026) inside the week: each bound in its offset.
        dst = self.kit._pk_calendar_week(tz=TZ, today=date(2026, 11, 1))
        self.assertEqual(dst['utc_start'], datetime(2026, 10, 26, 4, 0))
        self.assertEqual(dst['utc_end'], datetime(2026, 11, 2, 5, 0))
        # The viewer's time zone by default.
        week = self.kit.with_context(tz='Asia/Tokyo')._pk_calendar_week(today=TODAY)
        self.assertEqual(week['utc_start'], datetime(2026, 11, 29, 15, 0))

    # UC-C2
    def test_rows_in_the_viewer_time_zone(self):
        events = [
            # Sunday 6 Dec. 23:30 in Montréal = Monday 7 Dec. 04:30 UTC.
            {'title': 'Late game', 'start': '2026-12-07T04:30:00+00:00', 'end': '2026-12-07T05:30:00Z'},
            {'title': 'Practice', 'start': datetime(2026, 12, 1, 14, 0), 'end': datetime(2026, 12, 1, 15, 30),
             'url': '/my/event?event_id=1', 'color': '#3366cc'},
            {'title': 'Assembly', 'start': '2026-12-01', 'allDay': True},
            {'title': 'Assessment', 'start': '2026-12-01T19:00:00+00:00', 'url': 'javascript:alert(1)',
             'color': 'red;background:url(x)'},
            # Before the week (Sunday 29 Nov. in Montréal): not shown.
            {'title': 'Old', 'start': '2026-11-30T04:00:00+00:00', 'end': '2026-11-30T04:30:00+00:00'},
            {'title': 'No start'},
        ]
        result = self.kit.with_context(lang='en_US')._pk_calendar_initial(events, tz=TZ, today=TODAY)
        rows = result['initial_events']
        self.assertEqual([(r['day'], r['title']) for r in rows], [
            (date(2026, 12, 1), 'Assembly'),
            (date(2026, 12, 1), 'Practice'),
            (date(2026, 12, 1), 'Assessment'),
            (date(2026, 12, 6), 'Late game'),
        ])
        assembly, practice, assessment, late = rows
        self.assertEqual(assembly['time_label'], 'All day')
        self.assertTrue(assembly['all_day'])
        self.assertTrue(practice['time_label'].startswith('9:00'), practice['time_label'])
        self.assertIn(' – 10:30', practice['time_label'])
        self.assertEqual(late['time_label'][:5], '11:30')
        self.assertEqual(practice['url'], '/my/event?event_id=1')
        self.assertEqual(practice['color'], '#3366cc')
        self.assertFalse(assessment['url'], 'an unsafe link is dropped')
        self.assertFalse(assessment['color'], 'a colour that is not a colour is dropped')
        self.assertEqual((assembly['day_name'], assembly['day_date']), ('Tuesday', 'December 1, 2026'))
        self.assertTrue(all(r['today'] is False for r in rows))
        self.assertEqual(result['initial_range']['start'], date(2026, 11, 30))
        self.assertEqual(result['initial_range']['end'], date(2026, 12, 6))
        self.assertEqual(result['initial_range']['title'], 'Nov 30 – Dec 6, 2026')
        props = result['props']
        self.assertEqual(props['initialRange'], {'start': '2026-11-30', 'end': '2026-12-07'})
        self.assertEqual(len(props['initialEvents']), len(events), 'the feed answer is passed as given')
        self.assertEqual(props['initialEvents'][1]['start'], '2026-12-01T14:00:00+00:00')
        json.dumps(props)

    def test_multi_day_and_midnight(self):
        events = [
            # Thursday 20:00 to Saturday 10:00 local.
            {'title': 'Tournament', 'start': '2026-12-04T01:00:00Z', 'end': '2026-12-05T15:00:00Z'},
            # Ends at midnight local: Friday only.
            {'title': 'Evening', 'start': '2026-12-04T23:00:00Z', 'end': '2026-12-05T05:00:00Z'},
            # All day, Saturday to Monday (exclusive): Saturday and Sunday.
            {'title': 'Camp', 'start': '2026-12-05', 'end': '2026-12-08', 'allDay': True},
        ]
        rows = self.kit.with_context(lang='en_US')._pk_calendar_initial(events, tz=TZ, today=TODAY)['initial_events']
        self.assertEqual([(r['day'].day, r['title']) for r in rows], [
            (3, 'Tournament'), (4, 'Tournament'), (4, 'Evening'), (5, 'Camp'), (5, 'Tournament'), (6, 'Camp'),
        ])
        tournament = [r['time_label'] for r in rows if r['title'] == 'Tournament']
        self.assertTrue(tournament[0].startswith('8:00') and tournament[0].endswith('–'))
        self.assertEqual(tournament[1], 'All day')
        self.assertTrue(tournament[2].startswith('– 10:00'))

    def test_french(self):
        events = [{'title': 'Entraînement', 'start': '2026-12-01T14:00:00Z', 'end': '2026-12-01T15:00:00Z'},
                  {'title': 'Journée', 'start': '2026-12-02', 'allDay': True}]
        result = self.kit.with_context(lang='fr_CA')._pk_calendar_initial(events, tz=TZ, today=TODAY)
        self.assertEqual(result['initial_range']['title'], '30 nov. – 6 déc. 2026')
        first, second = result['initial_events']
        self.assertEqual((first['day_name'], first['day_date']), ('mardi', '1 décembre 2026'))
        self.assertEqual(first['time_label'], '09 h 00 – 10 h 00')
        self.assertTrue(second['today'])
        html = str(self.env['ir.qweb'].with_context(lang='fr_CA')._render('bemade_portal_kit.pk_calendar_static', result))
        # Review of 5655: no « today » highlight (FullCalendar's list has none).
        self.assertNotIn('o_pk_cal_static_today', html)
        self.assertEqual(second['time_label'], 'Toute la journée')
        empty = self.kit.with_context(lang='fr_CA')._pk_calendar_initial([], tz=TZ, today=TODAY)
        html = str(self.env['ir.qweb'].with_context(lang='fr_CA')._render(
            'bemade_portal_kit.pk_calendar_static', empty))
        self.assertIn('Aucun événement cette semaine', html)
        self.assertIn('30 nov. – 6 déc. 2026', html)

    # UC-C3
    def _render(self, values):
        values = dict({'props': json.dumps({'feedUrl': '/pk/test/feed'})}, **values)
        html = self.env['ir.qweb'].with_context(lang='en_US')._render('bemade_portal_kit.pk_calendar', values)
        return str(html)

    def test_template_static_list(self):
        events = [
            {'title': 'Practice', 'start': '2026-12-01T14:00:00Z', 'end': '2026-12-01T15:00:00Z',
             'url': '/my/event?event_id=1', 'color': '#3366cc'},
            {'title': 'Plain', 'start': '2026-12-03', 'allDay': True},
        ]
        initial = self.kit.with_context(lang='en_US')._pk_calendar_initial(events, tz=TZ, today=TODAY)
        html = self._render(initial)
        wrap = lxml_html.fragment_fromstring(html)
        static, owl = list(wrap)
        self.assertEqual(static.get('data-pk-calendar-static'), '1')
        self.assertEqual(owl.tag, 'owl-component')
        self.assertNotIn('o_pk_calendar', static.get('class'))
        self.assertEqual(static.xpath('./h2')[0].text_content(), 'Nov 30 – Dec 6, 2026')
        days = static.xpath('.//*[@data-pk-calendar-static-day]')
        self.assertEqual([d.get('data-pk-calendar-static-day') for d in days], ['2026-12-01', '2026-12-03'])
        self.assertIn('Tuesday', days[0].xpath('.//h3')[0].text_content())
        self.assertEqual(days[0].xpath('.//h3')[0].get('class'), 'o_pk_cal_static_head')
        link = days[0].xpath('.//a')[0]
        self.assertEqual((link.get('href'), link.text_content()), ('/my/event?event_id=1', 'Practice'))
        self.assertIn('#3366cc', days[0].xpath('.//*[contains(@class, "o_pk_cal_static_dot")]')[0].get('style'))
        self.assertFalse(days[1].xpath('.//a'))
        self.assertIsNone(days[1].xpath('.//*[contains(@class, "o_pk_cal_static_dot")]')[0].get('style'))
        self.assertEqual(days[1].xpath('.//*[contains(@class, "o_pk_cal_static_event")]')[0].text_content(), 'Plain')
        self.assertFalse(static.xpath('.//*[@data-pk-calendar-static-empty]'))

    def test_template_empty_week(self):
        initial = self.kit.with_context(lang='en_US')._pk_calendar_initial([], tz=TZ, today=TODAY)
        wrap = lxml_html.fragment_fromstring(self._render(initial))
        empty = wrap.xpath('.//*[@data-pk-calendar-static-empty]')
        self.assertEqual(empty[0].text_content(), 'No events this week')
        self.assertFalse(wrap.xpath('.//*[@data-pk-calendar-static-day]'))

    def test_template_unchanged_without_initial_range(self):
        html = self._render({})
        self.assertNotIn('data-pk-calendar-static', html)
        self.assertEqual(
            ' '.join(html.split()),
            '<div class="o_pk_calendar_wrap" data-pk-section="calendar"> <owl-component '
            'name="bemade_portal_kit.pk_calendar" props="{&#34;feedUrl&#34;: &#34;/pk/test/feed&#34;}"> '
            '<p class="o_pk_empty">Loading…</p> </owl-component> </div>',
        )
