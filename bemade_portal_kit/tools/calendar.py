# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5655 (kit 1.23): the calendar's first view, drawn by the server.

The calendar (``pk_calendar``) needs FullCalendar and a feed request before
it shows anything. A consumer that passes this week's events gets them at
once as a plain day-by-day list (template ``pk_calendar_static``), replaced
by the real calendar when it is ready; the calendar takes its first feed
answer from the same events (props ``initialEvents`` / ``initialRange``).

* ``pk_calendar_week(tz, today)``: the week of ``today`` (Monday first) in
  time zone ``tz``: ``{start, end}`` dates (``end`` the next Monday,
  exclusive) and ``utc_start`` / ``utc_end`` (naive UTC datetimes, the
  bounds to query the events with).
* ``pk_calendar_initial(events, tz, today, lang)``: ``{initial_events,
  initial_range, props}`` from a list of FullCalendar event dicts (the
  feed's own payload: ``title``, ``start``, ``end``, ``allDay``, ``url``,
  ``color``; ISO strings, ``date`` or naive-UTC ``datetime`` values).

Dates and times are formatted by babel in ``lang``'s locale, never by hand.
"""
import re
from datetime import date, datetime, time, timedelta

import pytz
from babel.dates import format_date, format_interval, format_skeleton, format_time

from odoo.tools.misc import babel_locale_parse

_COLOR_RE = re.compile(r'^(#[0-9a-fA-F]{3,8}|[a-zA-Z]{3,20})$')
_URL_RE = re.compile(r'^(/(?!/)|https?://)', re.IGNORECASE)
_ONE_DAY = timedelta(days=1)


def _tz(tz):
    try:
        return pytz.timezone(tz or 'UTC')
    except pytz.UnknownTimeZoneError:
        return pytz.UTC


def pk_calendar_week(tz=None, today=None):
    """The week (Monday to Sunday) of ``today`` in ``tz`` (default UTC)."""
    zone = _tz(tz)
    if today is None:
        today = datetime.now(zone).date()
    start = today - timedelta(days=today.weekday())
    end = start + timedelta(days=7)

    def utc(day):
        return zone.localize(datetime.combine(day, time.min)).astimezone(pytz.UTC).replace(tzinfo=None)

    return {'start': start, 'end': end, 'today': today, 'utc_start': utc(start), 'utc_end': utc(end)}


def pk_calendar_when(value, zone):
    """A feed value as a ``date`` (all day) or an aware datetime in
    ``zone``; None when missing or unreadable. A naive datetime (or ISO
    string without an offset) is UTC, as Odoo stores it."""
    if value in (None, False, ''):
        return None
    if isinstance(value, str):
        text = value.strip()
        try:
            if len(text) == 10:
                return date.fromisoformat(text)
            if text.endswith(('Z', 'z')):
                text = text[:-1] + '+00:00'
            value = datetime.fromisoformat(text)
        except ValueError:
            return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = pytz.UTC.localize(value)
        return value.astimezone(zone)
    if isinstance(value, date):
        return value
    return None


def _json_value(value):
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = pytz.UTC.localize(value)
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _rows(event, zone, week, locale, all_day_label):
    """The rows of ``event`` in the week: one per day it covers."""
    start = pk_calendar_when(event.get('start'), zone)
    if start is None:
        return []
    end = pk_calendar_when(event.get('end'), zone)
    all_day = bool(event.get('allDay', event.get('all_day'))) or not isinstance(start, datetime)
    if all_day:
        first = start.date() if isinstance(start, datetime) else start
        stop = (end.date() if isinstance(end, datetime) else end) if end else None
        if not stop or stop <= first:
            stop = first + _ONE_DAY  # exclusive, as in FullCalendar
        last = stop - _ONE_DAY
    else:
        if not isinstance(end, datetime) or end < start:
            end = start
        first = start.date()
        # An event ending at midnight does not reach the next day.
        last = (end - timedelta(microseconds=1)).date() if end > start else first
    url = event.get('url') or ''
    color = event.get('color') or event.get('backgroundColor') or ''
    common = {
        'title': str(event.get('title') or ''),
        'url': url if isinstance(url, str) and _URL_RE.match(url) else False,
        'color': color if isinstance(color, str) and _COLOR_RE.match(color) else False,
        'all_day': all_day,
    }
    rows = []
    day = max(first, week['start'])
    while day <= last and day < week['end']:
        if all_day or first < day < last:
            label, sort = all_day_label, time.min
        else:
            begin = format_time(start.time(), 'short', locale=locale) if day == first else ''
            finish = format_time(end.time(), 'short', locale=locale) if day == last and end > start else ''
            if begin and finish:
                label = f'{begin} – {finish}' if begin != finish else begin
            elif begin:
                label = f'{begin} –' if last > first else begin
            else:
                label = f'– {finish}'
            sort = start.time() if day == first else time.min
        rows.append(dict(common, day=day, time_label=label, sort=(day, not all_day, sort)))
        day += _ONE_DAY
    return rows


def pk_calendar_initial(events, tz=None, today=None, lang=None, all_day_label='All day'):
    """The calendar's first view of the week of ``today`` (see the module
    docstring). ``initial_events``: the rows of the static list, sorted by
    day, all-day first, then by time and title; each ``{title, url, color,
    all_day, day, day_name, day_date, today, time_label}``.
    ``initial_range``: ``{start, end}`` (Monday, Sunday), ``title`` (e.g.
    « 30 nov. – 6 déc. 2026 »). ``props``: ``{initialEvents,
    initialRange}`` for the calendar component (JSON-safe; the range's end
    is the next Monday, exclusive, as FullCalendar counts it)."""
    zone = _tz(tz)
    week = pk_calendar_week(tz, today)
    locale = babel_locale_parse(lang or 'en_US')
    rows = []
    for event in events or []:
        rows.extend(_rows(event, zone, week, locale, all_day_label))
    rows.sort(key=lambda row: (row['sort'], row['title'].casefold()))
    for row in rows:
        del row['sort']
        row['day_name'] = format_date(row['day'], 'EEEE', locale=locale)
        row['day_date'] = format_skeleton('MMMMd', row['day'], locale=locale)
        row['today'] = row['day'] == week['today']
    sunday = week['end'] - _ONE_DAY
    return {
        'initial_events': rows,
        'initial_range': {
            'start': week['start'],
            'end': sunday,
            'title': format_interval(week['start'], sunday, 'yMMMd', locale=locale),
        },
        'props': {
            'initialEvents': [{key: _json_value(value) for key, value in event.items()} for event in events or []],
            'initialRange': {'start': week['start'].isoformat(), 'end': week['end'].isoformat()},
        },
    }
