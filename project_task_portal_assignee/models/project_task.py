from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Command


class ProjectTask(models.Model):
    _inherit = "project.task"

    # Core: [('share', '=', False), ('active', '=', True)]. The portal
    # collaborators the project allows are offered too.
    user_ids = fields.Many2many(
        domain="[('active', '=', True), '|', ('share', '=', False), "
        "('id', 'in', portal_assignable_user_ids)]",
    )
    portal_assignable_user_ids = fields.Many2many(
        "res.users",
        string="Assignable Portal Users",
        compute="_compute_portal_assignable_user_ids",
    )

    portal_is_assignee = fields.Boolean(
        string="Assigned to Me",
        compute="_compute_portal_self_assignment",
    )
    portal_can_assign_self = fields.Boolean(
        string="Can Assign Myself",
        compute="_compute_portal_self_assignment",
    )

    @property
    def TASK_PORTAL_READABLE_FIELDS(self):
        # The web client loads portal_assignable_user_ids with any view that
        # shows user_ids (its domain uses it); core refuses portal reads of
        # fields outside this set.
        return super().TASK_PORTAL_READABLE_FIELDS | {
            "portal_assignable_user_ids",
            "portal_is_assignee",
            "portal_can_assign_self",
        }

    @api.depends_context("uid")
    @api.depends("user_ids", "portal_assignable_user_ids")
    def _compute_portal_self_assignment(self):
        user = self.env.user
        for task in self:
            task_sudo = task.sudo()
            task.portal_is_assignee = user in task_sudo.user_ids
            task.portal_can_assign_self = (
                not task.portal_is_assignee
                and user in task_sudo.portal_assignable_user_ids
            )

    def action_assign_me(self):
        """Add the current user to the assignees ("Assign me").

        Portal users cannot write ``user_ids`` (core); this checks they can
        edit the task, then adds only themselves. The assignment check still
        applies (the project must allow them).
        """
        self.check_access("write")
        user = self.env.user
        self.sudo().write({"user_ids": [Command.link(user.id)]})
        return self._portal_reload_action()

    def action_unassign_me(self):
        """Remove the current user from the assignees ("Unassign me")."""
        self.check_access("write")
        self.sudo().write({"user_ids": [Command.unlink(self.env.user.id)]})
        return self._portal_reload_action()

    def _portal_reload_action(self):
        # Assigning also changes the followers, which the chatter does not
        # re-fetch after a button: restore the view so it shows them.
        return {"type": "ir.actions.client", "tag": "soft_reload"}

    @api.depends(
        "project_id.allow_collaborator_assignees",
        "project_id.privacy_visibility",
        "project_id.collaborator_ids.partner_id",
    )
    def _compute_portal_assignable_user_ids(self):
        for task in self:
            task.portal_assignable_user_ids = (
                task.project_id._portal_assignable_users()
                if task.project_id
                else False
            )

    @api.model_create_multi
    def create(self, vals_list):
        tasks = super().create(vals_list)
        tasks._check_portal_assignees()
        return tasks

    def write(self, vals):
        check = "user_ids" in vals or "project_id" in vals
        before = {task: task.sudo().user_ids for task in self} if check else {}
        res = super().write(vals)
        if check:
            # A task moving to another project must allow all its portal
            # assignees there; otherwise only the newly added ones are checked.
            self._check_portal_assignees(None if "project_id" in vals else before)
        return res

    def _check_portal_assignees(self, users_before=None):
        """Refuse portal assignees the task's project does not allow.

        ``users_before`` maps each task to its assignees before the write; only
        portal users added since then are checked, so assignments made before
        the module was installed survive unrelated writes.
        """
        users_before = users_before or {}
        for task in self.sudo():
            portal_users = task.user_ids.filtered("share")
            portal_users -= users_before.get(task, self.env["res.users"])
            if not portal_users:
                continue
            allowed = (
                task.project_id._portal_assignable_users()
                if task.project_id
                else self.env["res.users"]
            )
            refused = portal_users - allowed
            if refused:
                raise ValidationError(
                    _(
                        "%(users)s cannot be assigned to tasks of %(project)s: "
                        "only portal users who collaborate on a project that "
                        "allows it can be.",
                        users=", ".join(refused.mapped("name")),
                        project=task.project_id.display_name or _("a private task"),
                    )
                )
