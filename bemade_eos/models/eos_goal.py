from odoo import api, fields, models

GOAL_STATUSES = [
    ("on_track", "On Track"),
    ("off_track", "Off Track"),
    ("achieved", "Achieved"),
    ("missed", "Missed"),
]


class EosGoal(models.Model):
    """A goal of the company's 1-Year Plan (or of a department's)."""

    _name = "eos.goal"
    _description = "1-Year Plan Goal"
    _inherit = ["eos.leadership.mixin", "mail.thread"]
    _order = "year desc, sequence, id"

    name = fields.Char("Goal", required=True, translate=True, tracking=True)
    year = fields.Integer(required=True, default=lambda self: fields.Date.context_today(self).year,
                          tracking=True)
    measurable = fields.Text("How We'll Know", translate=True,
                             help="The measurable that tells, at year end, whether the goal is reached.")
    owner_id = fields.Many2one("res.users", default=lambda self: self.env.user, tracking=True)
    department_id = fields.Many2one(
        "hr.department", help="Leave empty for a company goal.", tracking=True)
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    status = fields.Selection(GOAL_STATUSES, required=True, default="on_track", tracking=True)
    sequence = fields.Integer(default=10)
    description = fields.Html()
    active = fields.Boolean(default=True)
    rock_ids = fields.One2many("eos.rock", "goal_id", "Rocks")
    rock_count = fields.Integer(compute="_compute_rock_count")

    @api.depends("rock_ids")
    def _compute_rock_count(self):
        counts = dict(self.env["eos.rock"]._read_group(
            [("goal_id", "in", self.ids)], ["goal_id"], ["__count"]))
        for goal in self:
            goal.rock_count = counts.get(goal, 0)

    def _compute_display_name(self):
        for goal in self:
            goal.display_name = f"{goal.year} · {goal.name}" if goal.year and goal.name else goal.name

    def action_open_rocks(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id("bemade_eos.action_eos_rock")
        action.update({
            "domain": [("goal_id", "=", self.id)],
            "context": {"default_goal_id": self.id, "default_year": self.year},
        })
        return action
