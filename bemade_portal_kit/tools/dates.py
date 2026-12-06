# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5696 (kit 1.25): a date as a reader sees it, in their language.

Odoo formats a date with the language's ``date_format``, ISO
(``2026-12-04``) for fr_CA and en_CA. The kit shows every date it renders
with babel's ``medium`` style instead: « 4 déc. 2026 » in French,
« Dec 4, 2026 » in English.

* ``pk_locale(lang)``: the babel locale of an Odoo language code
  (``fr_CA``, ``sr@latin``…), ``en_US`` when unknown.
* ``pk_format_date(env, value, lang=None, fmt='medium', tz=None)``: ``value``
  (a ``date``, a naive-UTC ``datetime`` as Odoo stores it, their ISO
  strings, or False) formatted in ``lang`` (default ``env.lang``, then
  ``en_US``); a datetime is the date in ``tz`` (default the context's, then
  the user's, then UTC). Empty: ''.

* ``pk_format_datetime(env, value, lang=None, tz=None)`` (task 5703, kit
  1.27): a date with its time, babel's ``medium`` date and ``short`` time
  joined by « · », no seconds: « 4 déc. 2026 · 10 h 32 » in fr_CA,
  « 4 déc. 2026 · 10:32 » in fr_FR, « Dec 4, 2026 · 10:32 a.m. » in en_CA.
  Same values and time zone as ``pk_format_date``; a plain date is its date
  alone. Empty or unreadable: ''.

QWeb: the shell's render helpers bind them to the request as
``pk_date(value, fmt='medium')`` and ``pk_datetime(value)``
(``controllers/pk_app.pk_render_helpers``).
"""
from datetime import date, datetime

import babel
import pytz
from babel.dates import format_date as babel_format_date
from babel.dates import format_time as babel_format_time

from odoo import fields


def pk_locale(lang):
    """The babel locale of the Odoo language code ``lang`` (en_US when
    unknown or empty)."""
    if lang:
        try:
            return babel.Locale.parse(lang.split('@')[0])
        except (ValueError, TypeError, babel.UnknownLocaleError):
            pass
    return babel.Locale.parse('en_US')


def _zone(env, tz):
    name = tz or env.context.get('tz') or env.user.tz or 'UTC'
    try:
        return pytz.timezone(name)
    except pytz.UnknownTimeZoneError:
        return pytz.UTC


def _parse(value):
    """A date / naive-UTC datetime from ``value`` (or its ISO string); None
    when empty or unreadable."""
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
        try:
            value = fields.Datetime.to_datetime(value) if len(value) > 10 else fields.Date.to_date(value)
        except ValueError:
            return None
    return value if isinstance(value, date) else None


def _localize(env, value, tz):
    if value.tzinfo is None:
        value = pytz.UTC.localize(value)
    return value.astimezone(_zone(env, tz))


def _as_date(env, value, tz):
    value = _parse(value)
    if isinstance(value, datetime):
        return _localize(env, value, tz).date()
    return value


def pk_format_date(env, value, lang=None, fmt='medium', tz=None):
    """``value`` as a reader sees it in ``lang`` ('' when empty)."""
    if not value:
        return ''
    day = _as_date(env, value, tz)
    if day is None:
        return ''
    return babel_format_date(day, fmt, locale=pk_locale(lang or env.lang))


def pk_format_datetime(env, value, lang=None, tz=None):
    """``value`` with its time as a reader sees it in ``lang`` and ``tz``:
    « 4 déc. 2026 · 10 h 32 » ('' when empty)."""
    if not value:
        return ''
    value = _parse(value)
    if value is None:
        return ''
    locale = pk_locale(lang or env.lang)
    if not isinstance(value, datetime):
        return babel_format_date(value, 'medium', locale=locale)
    local = _localize(env, value, tz)
    return '%s · %s' % (
        babel_format_date(local.date(), 'medium', locale=locale),
        babel_format_time(local.time(), 'short', locale=locale),
    )
