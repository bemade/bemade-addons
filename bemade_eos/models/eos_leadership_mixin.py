from odoo import api, fields, models

LEADERSHIP_GROUP = "bemade_eos.group_eos_leadership"


class EosLeadershipMixin(models.AbstractModel):
    """Records the leadership team manages and everyone else reads."""

    _name = "eos.leadership.mixin"
    _description = "EOS Leadership Records"

    # True: the form is read-only for everyone outside the leadership team
    _eos_readonly_for_others = True

    can_manage = fields.Boolean(compute="_compute_can_manage")

    @api.model
    def _eos_is_leadership(self):
        return self.env.su or self.env.user.has_group(LEADERSHIP_GROUP)

    @api.depends_context("uid")
    def _compute_can_manage(self):
        self.can_manage = self._eos_is_leadership()

    # No « New » / « Delete » offered to who cannot use them. Views are cached per key,
    # hence the group in it.
    @api.model
    def _get_view_cache_key(self, view_id=None, view_type="form", **options):
        key = super()._get_view_cache_key(view_id, view_type, **options)
        return key + (self._eos_is_leadership(),)

    @api.model
    def _get_view(self, view_id=None, view_type="form", **options):
        arch, view = super()._get_view(view_id, view_type, **options)
        if view_type in ("list", "form", "kanban") and not self._eos_is_leadership():
            arch.set("create", "0")
            arch.set("delete", "0")
            if view_type == "form" and self._eos_readonly_for_others:
                arch.set("edit", "0")
        return arch, view
