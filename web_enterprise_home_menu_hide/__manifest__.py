{
    "name": "Home Menu: Hide Apps per User",
    "version": "18.0.1.0.0",
    "summary": "Let each user hide the home-screen app icons they don't use",
    "description": """
Home Menu: Hide Apps per User
=============================

Lets each internal user hide the app icons they never use from their own
Odoo Enterprise home screen. It is a display preference, not access control.

* A "Home Screen" tab in the user's preferences lists the top-level apps the
  user can open, each with a show/hide toggle. A "Show all" button brings
  every app back in one click.
* Only the icon grid changes. Typing on the home screen still finds hidden
  apps, they still open from their URL, and access rights, groups and record
  rules are never changed.
* Each user's choice affects only their own home screen. Apps added later, or
  that the user gains access to later, are shown by default.
* Users who manage access rights can view and change any user's hidden apps
  from the user form, and see them as a column in the users list, to restore
  an app someone hid by mistake. The change reaches that user's open sessions
  right away.
* Drag-and-drop reordering of the visible icons keeps working and never
  changes which apps are hidden.
""",
    "category": "Hidden",
    "author": "Bemade Inc.",
    "maintainer": "Marc Durepos <marc@bemade.org>",
    "website": "https://www.bemade.org",
    "license": "LGPL-3",
    "depends": ["web_enterprise", "bus"],
    "data": [
        "security/ir.model.access.csv",
        "security/security.xml",
        "views/res_users_views.xml",
    ],
    "post_init_hook": "post_init_hook",
    "assets": {
        "web.assets_backend": [
            "web_enterprise_home_menu_hide/static/src/**/*",
        ],
        "web.assets_unit_tests": [
            "web_enterprise_home_menu_hide/static/tests/**/*",
        ],
    },
    "installable": True,
    "auto_install": False,
}
