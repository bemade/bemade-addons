# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1815: every treatment note written before this version is past any
grace period — it is SIGNED, stamped as of its last write, by its author
(initials from the author's name; no professional title existed yet).
Nothing else changes. Injuries get ``active`` (all true) from the field's
default."""
import logging

from odoo.addons.bemade_sports_clinic.models.treatment_note import sc_initials

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute("""
        SELECT n.id, p.name
          FROM sports_treatment_note n
          LEFT JOIN res_users u ON u.id = n.user_id
          LEFT JOIN res_partner p ON p.id = u.partner_id
         WHERE n.state IS DISTINCT FROM 'signed'
    """)
    rows = cr.fetchall()
    by_initials = {}
    for note_id, name in rows:
        by_initials.setdefault(sc_initials(name), []).append(note_id)
    for initials, ids in by_initials.items():
        cr.execute("""
            UPDATE sports_treatment_note
               SET state = 'signed',
                   signed_on = COALESCE(write_date, create_date),
                   signed_by_id = user_id,
                   signed_initials = %s
             WHERE id IN %s
        """, [initials or None, tuple(ids)])
    _logger.info("Task 1815: %s treatment note(s) signed (they predate the 2-minute grace)", len(rows))
