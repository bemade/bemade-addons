# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""19.0.3.6.0: number line and shading cards (task 142).

In every family that loaded « Les fractions »:

* the new unit « Les décimaux sur la droite » is created where missing (sequence 8; intro,
  hint and curriculum codes from ``data/math_fractions_units.csv``). It stays LOCKED for
  every learner: no access row is created, a parent unlocks it once the lesson is given;
* the new cards are added by key, with their generators: shading and « Quelle fraction est
  coloriée ? » in « Lire une fraction », two-strip shading and a number line in « Les
  fractions équivalentes », number lines in « Ordonner des fractions », and the four
  decimal lines of the new unit. A learner who has one of the existing units unlocked meets
  its new cards (the unit is taught already); nobody meets the decimals unit's.

Nothing is unlocked. Idempotent.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

UNITS = "homeschool_practice/data/math_fractions_units.csv"
CARDS = "homeschool_practice/data/math_fractions_cards.csv"
UNIT = "Les décimaux sur la droite"
KEYS = ["lf-17", "lf-18", "lf-19", "lf-20", "eq-18", "eq-19", "or-19", "or-20", "or-21",
        "dl-01", "dl-02", "dl-03", "dl-04"]


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Deck = env["homeschool.practice.deck"]
    units = Deck._seed_units(UNITS, [UNIT])
    items = Deck._seed_cards(UNITS, CARDS, KEYS)
    env.flush_all()
    env.invalidate_all()
    _logger.info("homeschool_practice 19.0.3.6.0: unit « %s » added in %d deck(s), %d card(s) added",
                 UNIT, len(units), len(items))
