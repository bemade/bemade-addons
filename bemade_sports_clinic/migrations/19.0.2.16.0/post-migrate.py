# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1231: fill ``sports.patient.contact.sc_parent_access`` (new stored
field) with the age / consent rule, as the daily cron does."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env["sports.patient.contact"]._cron_sc_family_access()
    env.flush_all()
    cr.execute("SELECT count(*) FILTER (WHERE sc_parent_access), count(*) FROM sports_patient_contact")
    allowed, total = cr.fetchone()
    _logger.info("task 1231: parent access set on %s of %s contacts", allowed, total)
