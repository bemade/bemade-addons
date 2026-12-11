from odoo import fields, models


class ResUsersHomeMenuApp(models.Model):
    """Whether one top-level app shows on one user's home screen.

    Display preference only: it never grants or removes access. One line per
    app the user can open is kept by ``res.users._home_menu_sync_apps``.
    """

    _name = "res.users.home.menu.app"
    _description = "Home Screen App"
    _order = "sequence, id"

    user_id = fields.Many2one(
        "res.users", required=True, ondelete="cascade", index=True, readonly=True
    )
    menu_id = fields.Many2one(
        "ir.ui.menu",
        string="App",
        required=True,
        ondelete="cascade",
        readonly=True,
        domain=[("parent_id", "=", False)],
    )
    sequence = fields.Integer(related="menu_id.sequence", store=True)
    web_icon_data = fields.Binary(related="menu_id.web_icon_data", string="Icon")
    visible = fields.Boolean(
        string="Shown", default=True, help="Show this app on the home screen."
    )

    _sql_constraints = [
        (
            "user_menu_uniq",
            "UNIQUE(user_id, menu_id)",
            "An app is listed only once per user.",
        ),
    ]

    def write(self, vals):
        res = super().write(vals)
        if "visible" in vals:
            self.user_id._home_menu_notify()
        return res
