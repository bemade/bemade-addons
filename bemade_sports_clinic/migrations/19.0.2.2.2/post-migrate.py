"""Task 1800 — close the to-dos of the legacy removal requests the
pre-migrate cleared (they named no team, and the player had no team or
several). Each player gets a note; their open « Player Removal Request »
to-dos are marked done with the same text, in the assignee's language.
Idempotent; logs the counts.
"""
import json
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

PARAM = 'bemade_sports_clinic.t1800_untargeted_removal_ids'


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    Param = env['ir.config_parameter'].sudo()
    raw = Param.get_param(PARAM)
    if not raw:
        return
    players = env['sports.patient'].with_context(active_test=False).browse(json.loads(raw)).exists()
    closed = players._sc_close_removal_requests('_sc_removal_untargeted_feedback')
    for player in players:
        player.message_post(body=player._sc_removal_untargeted_feedback(),
                            subtype_xmlid='mail.mt_note')
    Param.search([('key', '=', PARAM)]).unlink()
    _logger.info(
        "Task 1800: %s legacy removal request(s) without a team closed; "
        "%s open to-do(s) closed.", len(players), closed)
