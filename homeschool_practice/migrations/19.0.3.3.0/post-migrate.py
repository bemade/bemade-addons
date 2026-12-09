# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""19.0.3.3.0: « Des phrases plus complexes » (task 136).

The new unit of « Syntaxe et ponctuation » is added to every family's loaded copy of the
deck (matched by deck name, placed after « Le complément de phrase »), with the curriculum
links of « Sujet, groupe verbe, complément de phrase », then its 14 cards and their
generators. It stays locked for every learner until a parent marks the lesson given. A
family that has not loaded the deck gets nothing (the loader brings the unit with it).
Idempotent.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

UNITS = "homeschool_practice/data/grammar_fr_56_units.csv"
CARDS = "homeschool_practice/data/grammar_fr_56_cards.csv"
UNIT = "Des phrases plus complexes"
KEYS = ["spx-%02d" % i for i in range(1, 15)]


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Deck = env["homeschool.practice.deck"]
    units = Deck._seed_units(UNITS, [UNIT], links_from="Sujet, groupe verbe, complément de phrase")
    items = Deck._seed_cards(UNITS, CARDS, KEYS)
    env.invalidate_all()
    _logger.info("homeschool_practice 19.0.3.3.0: unit « %s » added in %d deck(s), %d card(s)",
                 UNIT, len(units), len(items))
