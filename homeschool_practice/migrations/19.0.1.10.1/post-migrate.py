# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""19.0.1.10.1: the « ce » ou « se » unit teaches the ce → cette / ces trick.

The grammar decks are loaded by ``deck._load_choice_csv`` (a method, not XML data), so the
upgrade does not touch the units already loaded. Every unit named « « ce » ou « se » » (all
companies) gets the intro of ``data/grammar_fr_units.csv``; its cards that carry the old unit
hint (or none) get the new one. A card with its own hint keeps it. Idempotent.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

UNIT = "« ce » ou « se »"
OLD_HINT = "Devant un verbe, c'est « se » (je me…, tu te…). Devant un nom, c'est « ce »."


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    units = env["homeschool.practice.deck"]._refresh_unit_texts(
        "homeschool_practice/data/grammar_fr_units.csv", UNIT, old_hints=[OLD_HINT])
    _logger.info("homeschool_practice 19.0.1.10.1: %d « ce » ou « se » unit(s) given the ce → cette / ces trick",
                 len(units))
