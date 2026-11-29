# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1796: « Booking emails » moves from ``res_users.sc_booking_email_pref``
to the kit's notification kind ``sc_booking_emails``: all -> each,
none -> off; digest is the default and needs no row. Idempotent (an existing
row is kept)."""
import logging

_logger = logging.getLogger(__name__)

KIND = 'sc_booking_emails'


def migrate(cr, version):
    cr.execute("""
        INSERT INTO portal_kit_notification_pref (user_id, kind, mode, push, create_uid, create_date,
                                                  write_uid, write_date)
        SELECT u.id, %s, CASE u.sc_booking_email_pref WHEN 'all' THEN 'each' ELSE 'off' END, false,
               1, now() at time zone 'UTC', 1, now() at time zone 'UTC'
          FROM res_users u
         WHERE u.sc_booking_email_pref IN ('all', 'none')
           AND NOT EXISTS (SELECT 1 FROM portal_kit_notification_pref p
                            WHERE p.user_id = u.id AND p.kind = %s)
    """, (KIND, KIND))
    _logger.info("Task 1796: %s booking e-mail choice(s) moved to %s", cr.rowcount, KIND)
