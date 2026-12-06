# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""19.0.2.0.0: short sessions (sittings); a run is a « ronde » for the learner.

* The new learner settings take their defaults (one sitting a day, 3 quests per sitting, a
  60-minute gap, no target time): every learner keeps today's one-list day. No learner is
  switched to sitting mode here; no reward rule or long-term goal is created. Quests already
  drawn (today's included) are left as they are.
* The quest templates and badges a learner reads (``noupdate`` data) now say « ronde » for
  one run: their English and French names change **only** where a family kept the shipped
  name (a renamed record is left alone). Idempotent.
"""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)

# xml id: (old English, new English, new French)
RENAMES = {
    "quest_deck_session": ("{target} session{s}: {deck}", "{target} round{s}: {deck}", "{target} ronde{s} : {deck}"),
    "quest_subject_sessions": ("{target} session{s} of {subject}", "{target} round{s} of {subject}",
                               "{target} ronde{s} de {subject}"),
    "quest_unit_session": ("A session on {unit}", "A round on {unit}", "Une ronde : {unit}"),
    "quest_review_session": ("A review session", "A review round", "Une ronde de révision"),
    "quest_perfect": ("{target} perfect session{s}", "{target} perfect round{s}", "{target} ronde{s} parfaite{s}"),
    "badge_perfect_1": ("First perfect session", "First perfect round", "Première ronde parfaite"),
    "badge_perfect_10": ("10 perfect sessions", "10 perfect rounds", "10 rondes parfaites"),
    "badge_sessions_10": ("10 sessions", "10 rounds", "10 rondes"),
    "badge_sessions_50": ("50 sessions", "50 rounds", "50 rondes"),
    "badge_sessions_100": ("100 sessions", "100 rounds", "100 rondes"),
}


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    french = [code for code, _name in env["res.lang"].get_installed() if code.startswith("fr")]
    renamed = 0
    for xmlid, (old, new, fr) in RENAMES.items():
        record = env.ref("homeschool_practice.%s" % xmlid, raise_if_not_found=False)
        if not record or record.with_context(lang="en_US").name not in (old, new):
            continue
        if record.with_context(lang="en_US").name == old:
            record.with_context(lang="en_US").name = new
        # update_field_translations: a plain write in French would also overwrite en_US when
        # English is not an active language
        if french:
            record.update_field_translations("name", {code: fr for code in french})
        renamed += 1
    _logger.info("homeschool_practice 19.0.2.0.0: %d learner-facing name(s) now say « ronde »", renamed)
