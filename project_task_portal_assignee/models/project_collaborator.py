from odoo import models


class ProjectCollaborator(models.Model):
    _inherit = "project.collaborator"

    def unlink(self):
        before = {
            project: project._portal_assignable_users()
            for project in self.project_id
        }
        res = super().unlink()
        for project, users in before.items():
            project._unassign_portal_users(users - project._portal_assignable_users())
        return res
