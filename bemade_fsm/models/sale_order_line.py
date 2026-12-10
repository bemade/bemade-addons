from odoo import fields, models, api, _, Command
from odoo.tools import float_compare


class SaleOrderLine(models.Model):
    _inherit = "sale.order.line"
    valid_equipment_ids = fields.One2many(
        comodel_name="fsm.equipment", related="order_id.valid_equipment_ids"
    )

    visit_ids = fields.One2many(
        comodel_name="bemade_fsm.visit",
        inverse_name="so_section_id",
        string="Visits",
        copy=False,
    )

    visit_id = fields.Many2one(
        comodel_name="bemade_fsm.visit",
        compute="_compute_visit_id",
        string="Visit",
        ondelete="cascade",
        store=True,
    )

    is_fully_delivered = fields.Boolean(
        string="Fully Delivered",
        compute="_compute_is_fully_delivered",
        help=(
            "Indicates whether a line or all the lines in a section have been entirely"
            " delivered."
        ),
    )

    is_fully_delivered_and_invoiced = fields.Boolean(
        string="Fully Invoiced",
        compute="_compute_is_fully_invoiced",
        help=(
            "Indicates whether a line or all the lines in a section have been entirely"
            " delivered and invoiced."
        ),
    )

    equipment_ids = fields.Many2many(
        string="Equipment to Service",
        comodel_name="fsm.equipment",
        relation="bemade_fsm_equipment_sale_order_line_rel",
        column1="sale_order_line_id",
        column2="equipment_id",
    )

    is_field_service = fields.Boolean(compute="_compute_is_field_service", store=True)

    is_fsm = fields.Boolean(
        string="Is FSM",
        compute="_compute_is_fsm",
        store=True,
    )

    section_line_ids = fields.One2many(
        comodel_name="sale.order.line",
        compute="_compute_section_line_ids",
    )

    @api.depends("visit_ids")
    def _compute_visit_id(self):
        for rec in self:
            rec.visit_id = rec.visit_ids and rec.visit_ids[0]

    @api.depends("product_id")
    def _compute_is_field_service(self):
        for rec in self:
            rec.is_field_service = rec.product_id.is_field_service

    @api.model_create_multi
    def create(self, vals_list):
        recs = super().create(vals_list)
        for rec in recs:
            if rec.order_id.default_equipment_ids and not rec.equipment_ids:
                rec.equipment_ids = rec.order_id.default_equipment_ids
        return recs

    def copy(self, default=None):
        new_line = super().copy(default)
        for visit in self.visit_ids:
            visit.copy({
                "so_section_id": new_line.id,
                "sale_order_id": new_line.order_id.id,
            })
        return new_line

    def _timesheet_create_task(self, project):
        """Generate task for the given so line, and link it.
                :param project: record of project.project in which the task should be created
                :return task: record of the created task

        Override to add the logic needed to implement task templates and equipment linkages.
        """

        def _create_task_from_template(project, template, parent, sequence=0):
            """Recursively generates the task and any subtasks from a project.task.template.

            :param project: project.project record to set on the task's project_id field.
            :param template: project.task.template to use to create the task.
            :param parent: project.task to set as the parent to this task.
            :param sequence: ordinal among siblings, used so the created child_ids
                preserve template order (project.task._order ends in "id desc", so
                siblings sharing the template's default 0 sequence would otherwise
                come back reversed).
            """
            values = _timesheet_create_task_prepare_values_from_template(
                project, template, parent
            )
            values["sequence"] = sequence
            task = self.env["project.task"].sudo().create(values)
            subtasks = []
            for seq, t in enumerate(template.subtasks):
                subtask = _create_task_from_template(project, t, task, sequence=seq)
                subtasks.append(subtask)

            # We don't want to see the sub-tasks on the SO
            if task.child_ids:
                task.child_ids.write(
                    {
                        "sale_order_id": None,
                        "sale_line_id": None,
                    }
                )

            return task

        def _timesheet_create_task_prepare_values_from_template(
            project, template, parent
        ):
            """Copies the values from a project.task.template over to the set of values used to create a project.task.

            :param project: project.project record to set on the task's project_id field.
                Pass the project.project model or an empty recordset to leave task project_id blank.
                DO NOT pass False or None as this will cause an error in _timesheet_create_task_prepare_values(project).
            :param template: project.task.template to use to create the task.
            :param parent: project.task to set as the parent to this task.
            """
            vals = self._timesheet_create_task_prepare_values(project)
            vals["name"] = template.name
            vals["description"] = (
                template.description or "" if parent else vals["description"]
            )
            vals["parent_id"] = parent and parent.id
            vals["user_ids"] = template.assignees.ids
            vals["tag_ids"] = template.tags.ids
            vals["allocated_hours"] = template.planned_hours
            vals["sequence"] = template.sequence
            # Use shipping address for FSM tasks for consistency
            if project and project.is_fsm:
                vals["partner_id"] = self.order_id.partner_shipping_id.id
            else:
                vals["partner_id"] = self.order_id.partner_id.id
            if template.equipment_ids:
                vals["equipment_ids"] = template.equipment_ids.ids
            return vals

        tmpl = self.product_id.bemade_task_template_id
        if not tmpl:
            task = super()._timesheet_create_task(project)
            # For FSM tasks without a template, update partner_id to use shipping address
            if project.is_fsm and task:
                task.partner_id = self.order_id.partner_shipping_id.id
        else:
            task = _create_task_from_template(project, tmpl, None)
            self.write({"task_id": task.id})
            # post message on task
            task_msg = _(
                "This task has been created from: <a href=# data-oe-model=sale.order"
                " data-oe-id=%(so_id)d>%(so_name)s</a> (%(product_name)s)"
            ) % {
                "so_id": self.order_id.id,
                "so_name": self.order_id.name,
                "product_name": self.product_id.name,
            }
            task.message_post(body=task_msg)

        if not task.equipment_ids and self.equipment_ids:
            task.equipment_ids = self.equipment_ids.ids
        return task

    def _timesheet_service_generation(self):
        super()._timesheet_service_generation()
        visit_lines = self.filtered(lambda line: line.visit_id)
        # Service lines added later to a confirmed order, under a visit that
        # has no task yet (a visit added after confirmation): the visit gets
        # its task now, on its first service line, as it would have at
        # confirmation.
        new_service_lines = self.filtered(
            lambda line: not line.display_type and line.task_id
        )
        parent_sections = new_service_lines._get_parent_visit_sections()
        late_visit_lines = (
            self.env["sale.order.line"]
            .union(*parent_sections)
            .filtered(lambda section: not section.visit_id.task_id)
            - visit_lines
        )
        # A service line added later under a visit that already has its task
        # keeps its own task (unchanged behaviour) but shares the visit's work
        # order number instead of taking the next visit's one.
        for line, section in zip(new_service_lines, parent_sections):
            visit_task = section.visit_id.task_id
            if section not in visit_lines and visit_task and not line.task_id.parent_id:
                line.task_id.work_order_number = visit_task.work_order_number
        for line in visit_lines | late_visit_lines:
            section_lines = line.get_section_line_ids()
            if line in late_visit_lines:
                # Only the lines being processed now: tasks that already exist
                # under the section keep their place and number.
                section_lines &= self
            task_ids = section_lines.mapped("task_id")
            if not task_ids:
                continue
            if len(set([task.project_id for task in task_ids])) > 1:
                # Can't group up the tasks if they're part of different projects
                return
            project_id = task_ids[0].project_id
            line.visit_id.task_id = line._generate_task_for_visit_line(
                project_id,
                line._get_visit_position(),
                sum(task_ids.mapped("allocated_hours")),
            )
            task_ids.write(
                {
                    "parent_id": line.visit_id.task_id.id,
                    "work_order_number": line.visit_id.task_id.work_order_number,
                }
            )
        visit_tasks = (visit_lines | late_visit_lines).visit_ids.task_id
        (self.mapped("task_id") | visit_tasks).filtered(
            "is_fsm"
        ).synchronize_name_fsm()

    def _get_parent_visit_sections(self):
        """Return, for each line, the visit section it sits under (the closest
        section above it when that section is a visit's), or an empty record.

        The result has one entry per line, in order (empty records included),
        so it can be zipped with ``self``; its distinct sections are obtained
        with ``.filtered(...)`` or set operators.
        """
        result = []
        for line in self:
            section = self.env["sale.order.line"]
            for order_line in line.order_id.order_line.sorted(
                lambda l: (l.sequence, l.id)
            ):
                if order_line == line:
                    break
                if order_line.display_type == "line_section":
                    section = order_line
            result.append(section if section.visit_id else section.browse())
        return result

    def _get_visit_position(self):
        """1-based position of this visit section among the order's visits."""
        self.ensure_one()
        visit_sections = self.order_id.order_line.filtered("visit_id").sorted(
            lambda l: (l.sequence, l.id)
        )
        return list(visit_sections).index(self) + 1

    def _generate_task_for_visit_line(
        self, project, visit_no: int, allocated_hours: int
    ):
        self.ensure_one()

        allocated_hours = sum(
            self.get_section_line_ids().task_id.mapped("allocated_hours")
        )
        task = self.env["project.task"].create(
            {
                "name": (
                    f"{self.order_id.name} - "
                    + _("Visit")
                    + f" {visit_no} - {self.name}"
                ),
                "project_id": project.id,
                "equipment_ids": (
                    self.get_section_line_ids().mapped("equipment_ids").ids
                ),
                "sale_order_id": self.order_id.id,
                "partner_id": self.order_id.partner_shipping_id.id,
                "visit_id": self.visit_id.id,
                "allocated_hours": allocated_hours,
                "date_deadline": self.visit_id.approx_date,
                "user_ids": False,  # Force to empty or it uses the current user
            }
        )
        return task

    @api.depends(
        "display_type",
        "product_uom_qty",
        "qty_delivered",
        "order_id.order_line.sequence",
        "order_id.order_line.display_type",
        "order_id.order_line.product_uom_qty",
        "order_id.order_line.qty_delivered",
    )
    def _compute_is_fully_delivered(self):
        for rec in self:
            rec.is_fully_delivered = rec._iterate_items_compute_bool(
                lambda line: line._qty_reached(line.qty_delivered)
            )

    @api.depends(
        "is_fully_delivered",
        "qty_invoiced",
        "order_id.order_line.qty_invoiced",
    )
    def _compute_is_fully_invoiced(self):
        for rec in self:
            rec.is_fully_delivered_and_invoiced = (
                rec.is_fully_delivered
                and rec._iterate_items_compute_bool(
                    lambda line: line._qty_reached(line.qty_invoiced)
                )
            )

    def _qty_reached(self, qty):
        """True when ``qty`` covers the ordered quantity of this product line."""
        self.ensure_one()
        return (
            float_compare(
                qty,
                self.product_uom_qty,
                precision_rounding=self.product_uom_id.rounding or 0.01,
            )
            >= 0
        )

    def get_section_line_ids(self):
        """Return a recordset of sale.order.line records that are in this sale order section."""
        self.ensure_one()
        assert (
            self.display_type == "line_section"
        ), "Cannot get section lines for a non-section."
        found = False
        lines = []
        for line in self.order_id.order_line.sorted(lambda line: line.sequence):
            if line == self:
                found = True
                continue
            if not found:
                continue
            if line.display_type == "line_section":  # Stop when we hit the next section
                break
            else:
                lines.append(line)
        return self.env["sale.order.line"].union(*lines)

    @api.depends("display_type", "order_id.order_line")
    def _compute_section_line_ids(self):
        for rec in self:
            if rec.display_type == "line_section":
                rec.section_line_ids = [Command.set(rec.get_section_line_ids().ids)]
            else:
                rec.section_line_ids = False

    def _fsm_delivered_on_validation(self):
        """True for a line whose delivered quantity is set by « Mark as done »
        on its field service task (industry_fsm_stock ``_validate_stock``):
        any service policy but timesheets and milestones, and not a line
        delivered through stock moves or re-invoiced expenses."""
        self.ensure_one()
        return self.qty_delivered_method not in (
            "stock_move",
            "analytic",
            "milestones",
        ) and self.product_id.service_policy not in (
            "delivered_timesheet",
            "delivered_milestones",
        )

    def _get_header_product_lines(self):
        """Product lines under this section (or subsection) header: the lines
        that follow it, in order, up to the next section (for a subsection,
        up to the next section or subsection). Notes, subsection headers and
        down payments are left out."""
        self.ensure_one()
        stop_types = (
            ("line_section",)
            if self.display_type == "line_section"
            else ("line_section", "line_subsection")
        )
        lines = self.env["sale.order.line"]
        found = False
        for line in self.order_id.order_line.sorted(lambda l: (l.sequence, l.id)):
            if line == self:
                found = True
                continue
            if not found:
                continue
            if line.display_type in stop_types:
                break
            if not line.display_type and not line.is_downpayment:
                lines |= line
        return lines

    def _iterate_items_compute_bool(self, single_line_func):
        """Apply ``single_line_func`` to a product line, or to every product
        line of a section / subsection (True only if it holds for all of them,
        False for a header with no product line). Notes are always True."""
        self.ensure_one()
        if not self.display_type:
            return bool(single_line_func(self))
        if self.display_type == "line_note":
            return True
        lines = self._get_header_product_lines()
        return bool(lines) and all(single_line_func(line) for line in lines)

    @api.depends("product_id.type", "product_id.service_tracking")
    def _compute_is_fsm(self):
        for rec in self:
            rec.is_fsm = (
                rec.product_id.type == "service"
                and rec.product_id.service_tracking == "task_global_project"
            )
