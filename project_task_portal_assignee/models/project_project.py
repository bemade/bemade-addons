from odoo import _, api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Command

from odoo.addons.project.models.project_task import CLOSED_STATES

# Project visibilities under which portal users can be collaborators.
PORTAL_VISIBILITIES = ("invited_users", "portal")


class ProjectProject(models.Model):
    _inherit = "project.project"

    allow_collaborator_assignees = fields.Boolean(
        string="Collaborators can be assigned",
        help="Portal users who collaborate on this project can be assigned to "
        "its tasks.",
    )

    @api.constrains("allow_collaborator_assignees", "privacy_visibility")
    def _check_allow_collaborator_assignees(self):
        for project in self:
            if (
                project.allow_collaborator_assignees
                and project.privacy_visibility not in PORTAL_VISIBILITIES
            ):
                raise ValidationError(
                    _(
                        "Collaborators can be assigned only on a project shared "
                        "with portal users (%(project)s).",
                        project=project.display_name,
                    )
                )

    def write(self, vals):
        if (
            vals.get("privacy_visibility")
            and vals["privacy_visibility"] not in PORTAL_VISIBILITIES
        ):
            # Removing portal users from a project must always work: the
            # option goes with them rather than blocking the change.
            vals = dict(vals, allow_collaborator_assignees=False)
        watched = {"allow_collaborator_assignees", "privacy_visibility", "collaborator_ids"}
        before = (
            {project: project._portal_assignable_users() for project in self}
            if watched & vals.keys()
            else {}
        )
        res = super().write(vals)
        for project, users in before.items():
            project._unassign_portal_users(users - project._portal_assignable_users())
        return res

    def _unassign_portal_users(self, users):
        """Unassign ``users`` from this project's open tasks, with a note on
        each: their access to the project was removed. Never refuses."""
        self.ensure_one()
        if not users:
            return
        tasks = (
            self.env["project.task"]
            .sudo()
            .search(
                [
                    ("project_id", "=", self.id),
                    ("user_ids", "in", users.ids),
                    ("state", "not in", list(CLOSED_STATES)),
                ]
            )
        )
        for task in tasks:
            removed = task.user_ids & users
            task.write({"user_ids": [Command.unlink(user.id) for user in removed]})
            task.message_post(
                body=_(
                    "%(users)s unassigned: their access to the project was removed.",
                    users=", ".join(removed.mapped("name")),
                ),
                subtype_xmlid="mail.mt_note",
            )

    def _portal_assignable_users(self):
        """Portal users that may be assigned to this project's tasks."""
        self.ensure_one()
        project = self.sudo()
        if (
            not project.allow_collaborator_assignees
            or project.privacy_visibility not in PORTAL_VISIBILITIES
        ):
            return self.env["res.users"]
        users = project.collaborator_ids.partner_id.user_ids.filtered(
            lambda user: user.share and user.active
        )
        return self.env["res.users"].browse(users.ids)
