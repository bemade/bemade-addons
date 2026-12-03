from odoo.fields import Command
from odoo.tests import TransactionCase, new_test_user
from odoo.tools.safe_eval import safe_eval


class PortalAssigneeCommon(TransactionCase):
    """Two portal-shared projects, an internal project user and three portal
    users: ``portal_full`` (full-access collaborator of ``project``),
    ``portal_limited`` (limited-access collaborator of ``project``) and
    ``portal_outsider`` (collaborator of nothing)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=False))
        cls.internal = new_test_user(
            cls.env,
            login="pta_internal",
            groups="base.group_user,project.group_project_user",
            name="Internal Ida",
        )
        cls.portal_full = new_test_user(
            cls.env, login="pta_portal_full", groups="base.group_portal",
            name="Portal Paula",
        )
        cls.portal_limited = new_test_user(
            cls.env, login="pta_portal_limited", groups="base.group_portal",
            name="Portal Lena",
        )
        cls.portal_outsider = new_test_user(
            cls.env, login="pta_portal_outsider", groups="base.group_portal",
            name="Portal Otto",
        )
        Project = cls.env["project.project"].with_context(mail_create_nolog=True)
        cls.project = Project.create(
            {"name": "Shared Project", "privacy_visibility": "portal"}
        )
        cls.other_project = Project.create(
            {"name": "Other Project", "privacy_visibility": "portal"}
        )
        cls.env["project.collaborator"].create(
            [
                {
                    "project_id": cls.project.id,
                    "partner_id": cls.portal_full.partner_id.id,
                    "limited_access": False,
                },
                {
                    "project_id": cls.project.id,
                    "partner_id": cls.portal_limited.partner_id.id,
                    "limited_access": True,
                },
            ]
        )

    @classmethod
    def _allow(cls, project):
        project.allow_collaborator_assignees = True

    def _offered_users(self, task):
        """Users the Assignees field offers on ``task``: its domain evaluated
        with the record's values, as the web client does."""
        domain = safe_eval(
            task._fields["user_ids"].domain,
            {
                "portal_assignable_user_ids": task.portal_assignable_user_ids.ids,
            },
        )
        return self.env["res.users"].search(domain)

    def _task(self, project=None, users=None, **vals):
        vals.setdefault("name", "Task")
        if project is not None:
            vals["project_id"] = project.id
        # Always explicit: core assigns the creating user by default.
        vals["user_ids"] = [Command.set(users.ids if users else [])]
        return self.env["project.task"].create(vals)
