from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models


class SaleOrder(models.Model):
    _inherit = ["sale.order", "base.late.notification.mixin"]
    _name = "sale.order"

    _late_config_prefix = "sale"
    _late_activity_note = (
        "This sale order is late. Please review and take appropriate action."
    )

    is_late = fields.Boolean(
        string="Late",
        compute="_compute_is_late",
        search="_search_is_late",
    )

    no_date_promised = fields.Boolean(
        compute="_compute_no_date_promised",
        inverse="_inverse_no_date_promised",
        help="No delivery date was promised to the customer for any line of this order: "
        "none of them is ever considered late. Ticking or unticking this box does the "
        "same on every line.",
    )

    @api.depends("order_line.no_date_promised", "order_line.display_type")
    def _compute_no_date_promised(self):
        for order in self:
            lines = order._get_promisable_lines()
            order.no_date_promised = bool(lines) and all(
                lines.mapped("no_date_promised")
            )

    @api.onchange("no_date_promised")
    def _inverse_no_date_promised(self):
        """Apply the order's flag to its lines.

        An unticked flag on lines that are partly ticked only reflects those lines
        (the form sends it back when a single line gets unticked), so it must not
        clear them.
        """
        for order in self:
            lines = order._get_promisable_lines()
            ticked = lines.filtered("no_date_promised")
            if order.no_date_promised:
                (lines - ticked).no_date_promised = True
            elif ticked == lines:
                ticked.no_date_promised = False

    def _get_promisable_lines(self):
        """Return the product lines: sections and notes have no delivery date."""
        return self.order_line.filtered(lambda line: not line.display_type)

    def write(self, vals):
        if not {"no_date_promised", "order_line"} & set(vals):
            return super().write(vals)
        # Handle the changes of all the lines at once, rather than line by line.
        before = {line: line.no_date_promised for line in self._get_promisable_lines()}
        res = super(
            SaleOrder, self.with_context(no_date_promised_change_handled=True)
        ).write(vals)
        changed = self._get_promisable_lines().filtered(
            lambda line: line in before and line.no_date_promised != before[line]
        )
        changed._on_no_date_promised_changed()
        return res

    def _log_no_date_promised(self, lines):
        """Note in the chatter which of the order's lines were ticked or unticked."""
        self.ensure_one()
        ticked = lines[0].no_date_promised
        if len(lines) > 1 and lines == self._get_promisable_lines():
            self.message_post(
                body=self.env._('"No Date Promised" ticked on all lines.')
                if ticked
                else self.env._('"No Date Promised" unticked on all lines.')
            )
            return
        title = (
            self.env._('"No Date Promised" ticked on:')
            if ticked
            else self.env._('"No Date Promised" unticked on:')
        )
        items = Markup().join(
            Markup("<li>%s</li>") % (line.product_id.display_name or line.name)
            for line in lines
        )
        self.message_post(body=Markup("%s<ul>%s</ul>") % (title, items))

    def _remove_late_activities(self):
        """Remove, without marking it done, the open reminder of orders not late."""
        for order in self:
            if not order.is_late:
                # The reminder usually belongs to another user.
                order.sudo()._get_open_late_activities().unlink()

    def _search_is_late(self, operator, value):
        return [("order_line.is_late", operator, value)]

    @api.depends("state", "order_line.is_late")
    def _compute_is_late(self):
        for order in self:
            order.is_late = (
                any(order.order_line.mapped("is_late")) and order.state == "sale"
            )

    @api.depends(
        "late_days_threshold", "order_line.is_late", "order_line.expected_ship_date"
    )
    def _compute_is_past_threshold(self):
        """Check if any late line of the sale order is past the threshold.

        Only lines that are themselves late count: an old line that is already
        delivered, or a service line, must not make the order past threshold.
        """
        for order in self:
            threshold_date = fields.Date.today() - timedelta(
                days=order.late_days_threshold
            )
            order.is_past_threshold = any(
                line.is_late and line.expected_ship_date < threshold_date
                for line in order.order_line  # pyright: ignore[reportAttributeAccessIssue]
            )
