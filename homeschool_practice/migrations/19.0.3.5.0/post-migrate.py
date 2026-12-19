# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""19.0.3.5.0: « Une fraction d'une unité » (task 144).

The fraction-of-a-unit conversion cards (1/2 km, 1/4 kg, 3/4 L…) get their own unit in
« Les conversions », so they can be taught (and set aside « to go over together ») apart
from the unit conversions themselves. In every family that loaded the deck:

* the unit is created where missing (name, sequence, intro and curriculum codes from
  ``data/math_conversions_units.csv``);
* the 8 cards ``km-14 kg-05 kg-06 kg-09 l-04 l-05 l-08 l-11``, found by key in that deck,
  archived ones included, move into it (step = their order in the shipped file); their
  versions and mastery rows follow (``unit_id`` is a stored related field there);
* every learner with « kg et g » or « L et mL » unlocked gets the new unit unlocked (its
  first unlock date: the earliest of those two), so no family loses cards it practised.
  Other learners find it locked, like any concept unit (teach first).

Idempotent.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

UNITS = "homeschool_practice/data/math_conversions_units.csv"
DECK = "Les conversions"
UNIT = "Une fraction d'une unité"
KEYS = ["km-14", "kg-05", "l-04", "kg-06", "l-05", "kg-09", "l-08", "l-11"]  # the shipped order
SOURCES = ["kg et g", "L et mL"]


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Deck = env["homeschool.practice.deck"].with_context(active_test=False)
    Item = env["homeschool.practice.item"].with_context(active_test=False)
    Access = env["homeschool.practice.unit.access"]
    created = Deck._seed_units(UNITS, [UNIT])
    moved = unlocked = 0
    for deck in Deck.search([("name", "=", DECK)]):
        unit = deck.unit_ids.filtered(lambda u: u.name == UNIT)[:1]
        if not unit:
            continue
        for step, key in enumerate(KEYS):
            item = Item.search([("deck_id", "=", deck.id), ("key", "=", key)], limit=1)
            if item and item.unit_id != unit:
                item.write({"unit_id": unit.id, "step": step})
                moved += 1
        sources = deck.unit_ids.filtered(lambda u: u.name in SOURCES)
        rows = Access.search([("unit_id", "in", sources.ids), ("state", "=", "unlocked")])
        for student in rows.student_id:
            if Access.search_count([("student_id", "=", student.id), ("unit_id", "=", unit.id)]):
                continue  # already decided for him (unlocked, locked or set aside): kept
            mine = rows.filtered(lambda r, s=student: r.student_id == s)
            first = min((d for d in mine.mapped("unlocked_on") if d), default=False)
            Access.create({"student_id": student.id, "unit_id": unit.id, "unlocked_on": first,
                           "unlocked_by": mine.unlocked_by[:1].id})
            unit.action_unlock(student)  # superuser: introduces the unit's cards he has not met yet
            unlocked += 1
    env.flush_all()
    env.invalidate_all()
    _logger.info("homeschool_practice 19.0.3.5.0: unit « %s » added in %d deck(s), %d card(s) moved, "
                 "unlocked for %d learner(s)", UNIT, len(created), moved, unlocked)
