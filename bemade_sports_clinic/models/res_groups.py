# Part of bemade_sports_clinic. License LGPL-3.
from odoo import models


class ResGroups(models.Model):
    _inherit = "res.groups"

    # Writes that can take a user out of a group (directly or transitively).
    _SC_MEMBERSHIP_KEYS = ("user_ids", "all_user_ids", "implied_ids", "implied_by_ids")

    def write(self, vals):
        """Task 1671: in Odoo 19 an admin can also take someone out of the
        treatment-professional group from the GROUP form (``user_ids``), or
        stop a group from implying it (``implied_ids``). Whoever stops being
        a treatment professional that way loses their event coverage rows at
        once, as from the user form (``res.users.write``).

        Guarded so ordinary group edits stay cheap: only membership /
        implication keys, and only for groups that are, or imply, a
        treatment-professional group."""
        lost_candidates = None
        if any(key in vals for key in self._SC_MEMBERSHIP_KEYS):
            Event = self.env["sports.event"]
            tp_group_ids = set(Event._treatment_professional_group_ids())
            groups = self.sudo()
            if tp_group_ids & set(groups.all_implied_ids.ids):
                users = groups.with_context(active_test=False).all_user_ids
                lost_candidates = Event._sc_tp_users(users.ids)
        res = super().write(vals)
        if lost_candidates:
            Event = self.env["sports.event"]
            lost = lost_candidates - Event._sc_tp_users(lost_candidates.ids)
            if lost:
                Event._sc_resync_coverage_for_users(lost)
        return res
