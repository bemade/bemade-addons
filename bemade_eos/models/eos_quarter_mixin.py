from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models

QUARTERS = [("1", "Q1"), ("2", "Q2"), ("3", "Q3"), ("4", "Q4")]


def quarter_of(day):
    """``(year, quarter)`` of a date, the quarter as a selection key ("1"…"4")."""
    return day.year, str((day.month - 1) // 3 + 1)


def quarter_bounds(year, quarter):
    """First and last day of a calendar quarter."""
    start = date(int(year), 3 * (int(quarter) - 1) + 1, 1)
    return start, start + relativedelta(months=3, days=-1)


def next_quarter(year, quarter):
    """``(year, quarter)`` that follows."""
    return (int(year) + 1, "1") if quarter == "4" else (int(year), str(int(quarter) + 1))


class EosQuarterMixin(models.AbstractModel):
    """A record that belongs to a calendar quarter: year + quarter → start and end dates."""

    _name = "eos.quarter.mixin"
    _description = "EOS Quarter"

    year = fields.Integer(
        required=True, default=lambda self: quarter_of(fields.Date.context_today(self))[0])
    quarter = fields.Selection(
        QUARTERS, required=True, default=lambda self: quarter_of(fields.Date.context_today(self))[1])
    date_start = fields.Date("Quarter Start", compute="_compute_quarter_dates", store=True)
    date_end = fields.Date("Due", compute="_compute_quarter_dates", store=True,
                           help="End of the quarter: a rock is done by then.")

    @api.depends("year", "quarter")
    def _compute_quarter_dates(self):
        for record in self:
            if record.year and record.quarter:
                record.date_start, record.date_end = quarter_bounds(record.year, record.quarter)
            else:
                record.date_start = record.date_end = False

    def _quarter_started(self):
        """True when the record's quarter has begun (today in the user's timezone)."""
        self.ensure_one()
        return bool(self.date_start) and self.date_start <= fields.Date.context_today(self)
