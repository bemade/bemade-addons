# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""19.0.3.0.0: a card is a pattern with fresh versions (task 135).

* « prédicat » → « groupe verbe » in the loaded French cards (owner, 2026-12-06): unit
  names and intros, card prompts, hints, answers and choice labels, every language. Only
  texts still saying « prédicat » change (idempotent), and this runs first, so the loader
  finds the renamed unit « Sujet, groupe verbe, complément de phrase ».
* Every existing item gets its current content as version #1 (keys, mastery rows and
  attempts are kept; nothing is deleted). Past attempts are marked as having shown
  version #1, so the next showings avoid it.
* ``mastery.last_correct`` (the cooldown) is filled from each row's latest attempt.
* The shipped variety (generators and authored versions, ``data/variety/``) is attached to
  the loaded cards, and loaded units get their curriculum codes where not linked yet.
"""
import json
import logging

from odoo import SUPERUSER_ID, api

from odoo.addons.homeschool_practice.generators import catalog
from odoo.addons.homeschool_practice.models.terminology import SQL_LIKE, rename_predicate
from odoo.addons.homeschool_practice.models.variant import load_variety

_logger = logging.getLogger(__name__)

RENAME = {
    "homeschool_practice_unit": (["name", "intro"], []),
    "homeschool_practice_item": (["prompt", "hint"], ["answer"]),
    "homeschool_practice_choice": (["label"], []),
    "homeschool_practice_item_variant": (["prompt", "hint"], ["answer"]),
}


def rename(cr):
    """Rewrite « prédicat » and « groupe du verbe » in place (jsonb translations: every language). Returns the count."""
    count = 0
    for table, (translated, plain) in RENAME.items():
        for col in translated:
            cr.execute("SELECT id, %s FROM %s WHERE %s::text LIKE ANY(%%s)" % (col, table, col), (SQL_LIKE,))
            for rid, value in cr.fetchall():
                new = {lang: rename_predicate(text) for lang, text in value.items()}
                if new != value:
                    cr.execute("UPDATE %s SET %s = %%s::jsonb WHERE id = %%s" % (table, col), (json.dumps(new), rid))
                    count += 1
        for col in plain:
            cr.execute("SELECT id, %s FROM %s WHERE %s LIKE ANY(%%s)" % (col, table, col), (SQL_LIKE,))
            for rid, value in cr.fetchall():
                if rename_predicate(value) == value:
                    continue
                cr.execute("UPDATE %s SET %s = %%s WHERE id = %%s" % (table, col), (rename_predicate(value), rid))
                count += 1
    return count


def migrate(cr, version):
    renamed = rename(cr)
    env = api.Environment(cr, SUPERUSER_ID, {})
    Item = env["homeschool.practice.item"].with_context(active_test=False)
    items = Item.search([])
    created = items._ensure_original_variant()
    # past attempts showed the original card: version #1
    cr.execute("""
        UPDATE homeschool_practice_attempt a
           SET variant_id = v.id, version_key = 'v:' || v.id
          FROM homeschool_practice_item_variant v
         WHERE v.item_id = a.item_id AND v.source = 'original' AND a.version_key IS NULL
    """)
    attempts = cr.rowcount
    cr.execute("""
        UPDATE homeschool_practice_mastery m
           SET last_correct = last.correct
          FROM (SELECT DISTINCT ON (s.student_id, a.item_id) s.student_id, a.item_id, a.correct
                  FROM homeschool_practice_attempt a
                  JOIN homeschool_practice_session s ON s.id = a.session_id
              ORDER BY s.student_id, a.item_id, a.client_ts DESC, a.id DESC) last
         WHERE m.student_id = last.student_id AND m.item_id = last.item_id
    """)
    rows = cr.rowcount
    varied = Item.browse()
    for set_name in catalog.SETS:
        varied |= load_variety(env, set_name)
    Deck = env["homeschool.practice.deck"]
    relinked = env["homeschool.practice.unit"]
    for set_name in catalog.SETS:
        relinked |= Deck._relink_unit_refs("homeschool_practice/data/%s_units.csv" % set_name)
    env.invalidate_all()
    _logger.info(
        "homeschool_practice 19.0.3.0.0: %d « prédicat » text(s) renamed; %d item(s) got version #1; "
        "%d attempt(s) marked as version #1; %d mastery row(s) got last_correct; %d loaded card(s) "
        "matched the shipped variety; %d unit(s) linked to more curriculum codes",
        renamed, len(created), attempts, rows, len(varied), len(relinked))
