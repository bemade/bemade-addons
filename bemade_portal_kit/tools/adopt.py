# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""View xmlid adoption: a template moves from one module to another.

Task 5369 (kit P3c1) moved the first consumer's generic templates into the
kit with ``adopt_views``; task 5543 removed that one-release adoption (its
mapping, ``ADOPTED_VIEWS``, and ``load_kit_views``). The helper stays as
public API for a kit addon or a consumer that moves its own templates.

A template that moves keeps its ``ir.ui.view`` record (same id): the views
that inherit it, its translations (``arch_db``, same row) and any website
copy stay attached. Only its external id changes, ``<old_module>.<old_name>``
-> ``<target>.<new_name>``, and its ``key`` with it (a ``t-call`` resolves the
key first, then the external id).

Call it BEFORE the target module's data load (a pre-migration, or the
target's ``pre_init_hook`` when it is installed as a new dependency): the
loader looks the external id up by module and name, so without the rename it
would create a second view, and the old module's upgrade would then delete
the old one with its translations and inheriting views. When the old module
can be upgraded alone (``-u <old module>`` does not upgrade its
dependencies), its own pre-migration must adopt the views too.

``adopt_views`` is idempotent: a view already adopted (the target's external
id exists) is left alone, so whichever entry point runs first does the work
and the others find nothing to do. When the target's external id AND the
old one both exist, nothing is changed either, but a WARNING names both: the
target created its own view instead of adopting the old one, and the old
module's upgrade is about to delete the old view (no automatic repair).

``strip_translated_attributes`` removes renamed (dead) attributes from the
translations of every view.
"""
import logging
import re

_logger = logging.getLogger(__name__)


def adopt_views(cr, mapping, target):
    """Give each old view of ``mapping`` its external id and key in module
    ``target`` (task 5543: both required, no default).

    ``mapping``: ``(old_module, old_name, new_name)`` triples. Returns the
    ``(old xmlid, new xmlid, view id)`` triples adopted by this call.
    """
    adopted = []
    for old_module, old_name, new_name in mapping:
        old_xmlid = '%s.%s' % (old_module, old_name)
        new_xmlid = '%s.%s' % (target, new_name)
        cr.execute(
            "SELECT res_id FROM ir_model_data WHERE module = %s AND name = %s",
            (target, new_name),
        )
        kit_row = cr.fetchone()
        if kit_row:
            # Already adopted (or created by the target). If the old external
            # id is still there too, the target did not adopt it: say so.
            cr.execute(
                "SELECT res_id FROM ir_model_data WHERE module = %s AND name = %s AND model = 'ir.ui.view'",
                (old_module, old_name),
            )
            old_row = cr.fetchone()
            if old_row:
                _logger.warning(
                    "portal kit: view %s (id %s) not adopted: %s exists already (id %s);"
                    " the old view will be deleted with its translations and inheriting views",
                    old_xmlid, old_row[0], new_xmlid, kit_row[0],
                )
            continue
        cr.execute(
            """UPDATE ir_model_data SET module = %s, name = %s
                WHERE module = %s AND name = %s AND model = 'ir.ui.view'
            RETURNING res_id""",
            (target, new_name, old_module, old_name),
        )
        row = cr.fetchone()
        if not row:
            continue  # nothing to adopt (e.g. the old module is not installed)
        # Every view under the old key: the record and its website copies.
        cr.execute("UPDATE ir_ui_view SET key = %s WHERE key = %s", (new_xmlid, old_xmlid))
        adopted.append((old_xmlid, new_xmlid, row[0]))
        _logger.info("portal kit: view %s (id %s) adopted as %s", old_xmlid, row[0], new_xmlid)
    return adopted


def strip_translated_attributes(cr, attributes):
    """Remove ``attributes`` (renamed, so dead) from the TRANSLATIONS of every
    view's ``arch_db``; returns the number of views changed.

    Task 5370 (P4b). A translated term may hold markup (``<span
    data-x-msg="k">…</span>``). When the source renames such an attribute,
    Odoo merges the source's attributes into the existing translation but
    never drops the translation's own: the old attribute stays, dead, next to
    the new one in every non-English value. The source (``en_US``) is never
    touched. Plain SQL, for a migration. Idempotent.
    """
    if not attributes:
        return 0
    pattern = r'\s(?:%s)="[^"]*"' % '|'.join(re.escape(name) for name in attributes)
    cr.execute(
        """UPDATE ir_ui_view v
              SET arch_db = (
                  SELECT jsonb_object_agg(e.key, CASE WHEN e.key = 'en_US' THEN e.value
                                                      ELSE regexp_replace(e.value, %(re)s, '', 'g') END)
                    FROM jsonb_each_text(v.arch_db) e)
            WHERE EXISTS (SELECT 1 FROM jsonb_each_text(v.arch_db) e
                           WHERE e.key != 'en_US' AND e.value ~ %(re)s)""",
        {'re': pattern},
    )
    if cr.rowcount:
        _logger.info("portal kit: renamed attributes %s removed from the translations of %s views",
                     ', '.join(attributes), cr.rowcount)
    return cr.rowcount
