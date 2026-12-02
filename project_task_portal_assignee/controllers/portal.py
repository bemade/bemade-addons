from odoo import _
from odoo.http import request

from odoo.addons.project.controllers.portal import ProjectCustomerPortal


class PortalAssigneeCustomerPortal(ProjectCustomerPortal):
    def _get_my_tasks_searchbar_filters(self, project_domain=None, task_domain=None):
        filters = super()._get_my_tasks_searchbar_filters(project_domain, task_domain)
        filters["my"] = {
            "label": _("My Tasks"),
            "domain": [
                ("project_id", "!=", False),
                ("is_template", "=", False),
                ("user_ids", "in", [request.env.uid]),
            ],
        }
        return filters
