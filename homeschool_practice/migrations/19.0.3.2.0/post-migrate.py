# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""19.0.3.2.0: ordering and matching cards (task 137).

The new cards (« Ordonner des fractions », « Fraction, nombre décimal, pourcentage », « Les
fractions équivalentes », « Infinitif ou verbe conjugué » and five units of « La géométrie »)
are added to every family's loaded copy of their unit, by key, with their generators; the
learners who have the unit unlocked get them introduced (the unit is already taught). A
family that has not loaded a deck gets nothing (the loader brings the cards with it).
Idempotent: a deck that already has a key keeps its card.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

NEW_CARDS = {
    "math_fractions": ["or-15", "or-16", "or-17", "or-18", "fd-16", "fd-17", "fd-18", "eq-17"],
    "grammar_fr_56": ["inf-17"],
    "math_geometry": ["fp-17", "tr-17", "q-17", "c-17", "a-17"],
}


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Deck = env["homeschool.practice.deck"]
    created = env["homeschool.practice.item"]
    for set_name, keys in NEW_CARDS.items():
        created |= Deck._seed_cards("homeschool_practice/data/%s_units.csv" % set_name,
                                    "homeschool_practice/data/%s_cards.csv" % set_name, keys)
    env.invalidate_all()
    _logger.info("homeschool_practice 19.0.3.2.0: %d ordering / matching card(s) added in %d deck(s)",
                 len(created), len(created.deck_id))
