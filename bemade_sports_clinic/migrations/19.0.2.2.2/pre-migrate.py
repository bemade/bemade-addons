"""Task 1800 — a removal request always names its team.

Runs before the ``CHECK (NOT pending_removal OR pending_removal_team_id IS NOT
NULL)`` constraint is created. Predicate (never ids — this repository is
public): ``pending_removal = True`` and no ``pending_removal_team_id``, active
or archived players alike.

* The player has exactly one team: the request gets that team (it can only
  have been about it).
* Otherwise (no team, or several): the flag is cleared here; the post-migrate
  closes the open to-dos of these players and posts a note. Their ids are
  handed over in an ``ir.config_parameter`` (the ORM is not used before the
  schema update).

Idempotent; logs the counts.
"""
import json
import logging

_logger = logging.getLogger(__name__)

PARAM = 'bemade_sports_clinic.t1800_untargeted_removal_ids'


def migrate(cr, version):
    if not version:
        return
    cr.execute("""
        WITH legacy AS (
            SELECT p.id, array_agg(r.team_id) FILTER (WHERE r.team_id IS NOT NULL) AS teams
              FROM sports_patient p
              LEFT JOIN sports_team_patient_rel r ON r.patient_id = p.id
             WHERE p.pending_removal AND p.pending_removal_team_id IS NULL
             GROUP BY p.id
        )
        UPDATE sports_patient p
           SET pending_removal_team_id = legacy.teams[1]
          FROM legacy
         WHERE p.id = legacy.id AND cardinality(legacy.teams) = 1
        RETURNING p.id
    """)
    targeted = len(cr.fetchall())
    cr.execute("""
        UPDATE sports_patient
           SET pending_removal = false
         WHERE pending_removal AND pending_removal_team_id IS NULL
        RETURNING id
    """)
    cleared = sorted(row[0] for row in cr.fetchall())
    if cleared:
        cr.execute("SELECT value FROM ir_config_parameter WHERE key = %s", (PARAM,))
        row = cr.fetchone()
        ids = sorted(set(json.loads(row[0]) if row else []) | set(cleared))
        cr.execute("""
            INSERT INTO ir_config_parameter (key, value, create_date, write_date)
            VALUES (%s, %s, now() at time zone 'UTC', now() at time zone 'UTC')
            ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value
        """, (PARAM, json.dumps(ids)))
    _logger.info(
        "Task 1800: %s removal request(s) without a team given the player's only team; "
        "%s cleared (no team, or several).", targeted, len(cleared))
