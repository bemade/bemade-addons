from odoo import api, fields, models
from odoo.exceptions import AccessError, ValidationError

ROCK_STATUSES = [
    ("on_track", "On Track"),
    ("off_track", "Off Track"),
    ("done", "Done"),
    ("not_done", "Not Done"),
]
CLOSED_STATUSES = ("done", "not_done")


class EosRock(models.Model):
    """A company or team rock: one priority, one owner, done by the end of the quarter."""

    _name = "eos.rock"
    _description = "Rock"
    _inherit = ["eos.quarter.mixin", "eos.leadership.mixin", "mail.thread", "mail.activity.mixin"]
    _order = "year desc, quarter desc, sequence, id"

    _eos_readonly_for_others = False  # rock owners update status and notes

    # what a rock owner who is not in the leadership team may change on their own rocks
    OWNER_FIELDS = frozenset({"status", "notes"})

    name = fields.Char("Rock", required=True, tracking=True)
    owner_id = fields.Many2one(
        "res.users", required=True, default=lambda self: self.env.user, tracking=True, index=True)
    department_id = fields.Many2one(
        "hr.department", tracking=True,
        help="Leave empty for a company rock; set it for a team rock.")
    is_company_rock = fields.Boolean(compute="_compute_is_company_rock", store=True)
    goal_id = fields.Many2one(
        "eos.goal", "Supports Goal", tracking=True, index=True,
        domain="[('year', '=', year)]", help="The 1-Year Plan goal this rock moves forward.")
    measurable = fields.Text("Done When", help="What, at the end of the quarter, proves the rock is done.")
    status = fields.Selection(
        ROCK_STATUSES, required=True, default="on_track", tracking=True, group_expand=True)
    notes = fields.Html()
    company_id = fields.Many2one("res.company", required=True, default=lambda self: self.env.company)
    sequence = fields.Integer(default=10)
    active = fields.Boolean(default=True)
    color = fields.Integer(compute="_compute_color")

    @api.depends("department_id")
    def _compute_is_company_rock(self):
        for rock in self:
            rock.is_company_rock = not rock.department_id

    @api.depends("status")
    def _compute_color(self):
        colors = {"on_track": 10, "off_track": 1, "done": 10, "not_done": 1}
        for rock in self:
            rock.color = colors.get(rock.status, 0)

    def _compute_display_name(self):
        for rock in self:
            quarter = f"Q{rock.quarter} {rock.year}" if rock.quarter and rock.year else ""
            rock.display_name = f"{rock.name} ({quarter})" if quarter and rock.name else rock.name

    @api.constrains("status", "date_start")
    def _check_closed_after_start(self):
        for rock in self:
            if rock.status in CLOSED_STATUSES and not rock._quarter_started():
                raise ValidationError(self.env._(
                    "A rock is marked done or not done only once its quarter has started (%(rock)s).",
                    rock=rock.display_name))

    def write(self, vals):
        if not self._eos_is_leadership():
            # rock owners: status and notes of their own rocks (the record rule limits
            # them to their rocks; this limits the fields)
            if set(vals) - self.OWNER_FIELDS - {"message_main_attachment_id"}:
                raise AccessError(self.env._(
                    "Only the leadership team changes a rock; its owner updates its status and notes."))
            if any(rock.owner_id != self.env.user for rock in self):
                raise AccessError(self.env._("Only the owner of a rock updates its status."))
        return super().write(vals)
