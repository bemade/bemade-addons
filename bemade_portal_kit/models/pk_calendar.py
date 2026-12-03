# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5655 (kit 1.23): the calendar's first view (``tools/calendar.py``)
on ``portal.kit``, in the viewer's time zone and language."""
from odoo import _, api, models

from ..tools.calendar import pk_calendar_initial, pk_calendar_week


class PortalKit(models.AbstractModel):
    _inherit = 'portal.kit'

    @api.model
    def _pk_calendar_tz(self, tz=None):
        return tz or self.env.context.get('tz') or self.env.user.tz or 'UTC'

    @api.model
    def _pk_calendar_week(self, tz=None, today=None):
        """This week (Monday first) in the viewer's time zone: ``{start,
        end, today, utc_start, utc_end}`` (``end`` exclusive; the ``utc_``
        bounds are naive UTC datetimes to query the week's events with)."""
        return pk_calendar_week(self._pk_calendar_tz(tz), today)

    @api.model
    def _pk_calendar_initial(self, events, tz=None, today=None):
        """``{initial_events, initial_range, props}`` for the template
        ``pk_calendar`` (``initial_events``, ``initial_range``) and its
        component (``props``: merge into the calendar's props) from the
        week's ``events`` (the feed's payload for ``_pk_calendar_week()``).
        Times in ``tz`` (default: the viewer's), texts in the request's
        language."""
        return pk_calendar_initial(
            events, tz=self._pk_calendar_tz(tz), today=today, lang=self.env.lang or 'en_US',
            all_day_label=_('All day'))
