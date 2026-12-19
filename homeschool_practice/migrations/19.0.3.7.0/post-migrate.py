# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""19.0.3.7.0: « tap the words » grammar cards (task 143).

In every family that loaded the French grammar decks, the new cards are added by key, with
their generators, next to the existing cards of their unit:

* « Grammaire »: « Le verbe » (vb-15, vb-16), « Le sujet » (sj-15 … sj-18) and « Nom,
  déterminant ou adjectif » (cm-17, cm-18, cm-19);
* « Syntaxe et ponctuation »: « Sujet, groupe verbe, complément de phrase » (spc-16, spc-17,
  spc-18) and « Le complément de phrase » (cp-17, cp-18).

A learner who has one of these units unlocked meets its new cards (the unit is taught
already). No unit is created, nothing is unlocked or locked. Idempotent: a card whose key is
in the deck already is left alone.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

SETS = [
    ("homeschool_practice/data/grammar_fr_units.csv", "homeschool_practice/data/grammar_fr_cards.csv",
     ["vb-15", "vb-16", "sj-15", "sj-16", "sj-17", "sj-18", "cm-17", "cm-18", "cm-19"]),
    ("homeschool_practice/data/grammar_fr_56_units.csv", "homeschool_practice/data/grammar_fr_56_cards.csv",
     ["spc-16", "spc-17", "spc-18", "cp-17", "cp-18"]),
]


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Deck = env["homeschool.practice.deck"]
    total = 0
    for units, cards, keys in SETS:
        total += len(Deck._seed_cards(units, cards, keys))
    env.flush_all()
    env.invalidate_all()
    _logger.info("homeschool_practice 19.0.3.7.0: %d tap-the-words card(s) added", total)
