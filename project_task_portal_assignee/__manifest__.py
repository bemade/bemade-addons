{
    "name": "Project Task Portal Assignee",
    "version": "19.0.1.0.0",
    "category": "Services/Project",
    "summary": "Assign a project's portal collaborators to its tasks",
    "description": """
Project Task Portal Assignee
============================

Lets a project's portal collaborators be assigned to its tasks, on the
projects that allow it. Installing the module changes nothing until a project
allows it.

* Each project has a "Collaborators can be assigned" option, off by
  default. It can be turned on only on a project whose visibility includes
  portal users ("Invited internal and portal users" or "All internal users
  and invited portal users").
* On such a project, a task's Assignees accept the project's portal
  collaborators as well as internal users. No new field: the standard
  Assignees field.
* A portal user can be an assignee only on a project that allows it and has
  them as a collaborator, checked on the server (create, write). Moving a
  task to a project where its portal assignee could not be assigned is
  refused.
* Internal users assign and unassign portal collaborators like anyone else.
* A portal collaborator who can edit a task through project sharing sees its
  assignees, can assign and unassign themselves, and cannot assign anyone
  else.
* Removing access always works. When a portal user stops being a
  collaborator of the project, when the project's visibility stops including
  portal users, or when the option is turned off, they are unassigned from
  the project's open tasks and a note is posted on each.
* Who sees what stays core: a collaborator with full access sees every task
  of the project, one with limited access sees the tasks they follow, and an
  assignee follows their tasks. The portal task list gets a "My tasks"
  filter, and the standard assignment notification is e-mailed.

Out of scope: anything across servers (see bemade_odoo_bridge), the Portal Kit
app shell.
""",
    "author": "Bemade Inc.",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "depends": ["project"],
    "data": [
        "views/project_views.xml",
    ],
    "installable": True,
    "application": False,
    "auto_install": False,
}
