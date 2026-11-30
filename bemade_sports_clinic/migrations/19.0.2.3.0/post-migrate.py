# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1796: the kit's chat and notification preferences.

* the morning summary choice moves from ``res_users.digest_daily_enabled``
  to the kit's notification kind ``sc_daily_summary``: a pref row (mode
  ``off``) only for the users who had turned it off — the default
  (« digest ») needs no row. Idempotent (an existing row is kept);
* the team staff channels are created (``portal.kit._pk_chat_sync``, the
  same as the kit's nightly sync). This upgrade installs
  ``bemade_portal_kit_chat`` (a new dependency), loaded before the clinic.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

KIND = 'sc_daily_summary'


def migrate(cr, version):
    cr.execute("""
        INSERT INTO portal_kit_notification_pref (user_id, kind, mode, push, create_uid, create_date,
                                                  write_uid, write_date)
        SELECT u.id, %s, 'off', false, 1, now() at time zone 'UTC', 1, now() at time zone 'UTC'
          FROM res_users u
         WHERE u.digest_daily_enabled IS NOT TRUE
           AND NOT EXISTS (SELECT 1 FROM portal_kit_notification_pref p
                            WHERE p.user_id = u.id AND p.kind = %s)
    """, (KIND, KIND))
    _logger.info("Task 1796: %s morning summary choice(s) moved to %s", cr.rowcount, KIND)
    env = api.Environment(cr, SUPERUSER_ID, {})
    before = env['discuss.channel'].with_context(active_test=False).search_count(
        [('pk_managed_key', '=like', 'sc_team_%')])
    env['portal.kit']._pk_chat_sync()
    after = env['discuss.channel'].with_context(active_test=False).search_count(
        [('pk_managed_key', '=like', 'sc_team_%')])
    _logger.info("Task 1796: %s team staff channel(s) (%s created)", after, after - before)
