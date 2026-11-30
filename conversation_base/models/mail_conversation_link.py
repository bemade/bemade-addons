from odoo import api, fields, models


class MailConversationLink(models.Model):
    """Reifies the generic link between a conversation and a business
    record. Unlike native chatter (one ``res_model``/``res_id`` per
    thread), a conversation can be linked to any number of records, and a
    record can be the subject of any number of conversations -- this table
    is the join, enumerable from either side.
    """

    _name = "mail.conversation.link"
    _description = "Conversation Link"

    conversation_id = fields.Many2one(
        "mail.conversation",
        required=True,
        ondelete="cascade",
        index=True,
    )
    res_model = fields.Char("Record Model", required=True, index=True)
    res_id = fields.Many2oneReference(
        "Record",
        model_field="res_model",
        required=True,
        index=True,
    )
    reason = fields.Selection(
        [
            ("direct", "Direct"),
            ("reference", "Reference"),
            ("manual", "Manual"),
        ],
        default="direct",
        required=True,
    )

    record_type = fields.Selection(
        selection="_selection_res_model",
        compute="_compute_record_type",
        inverse="_inverse_record_type",
        help="The kind of record this conversation is linked to. Picked "
        "from the same list as the Inbox's Link to a Record window.",
    )

    _conversation_record_uniq = models.Constraint(
        "UNIQUE(conversation_id, res_model, res_id)",
        "This conversation is already linked to this record.",
    )

    @api.model
    def _conversations_for_record(self, res_model, res_id):
        """Enumerate the conversations linked to a given business record."""
        links = self.search(
            [("res_model", "=", res_model), ("res_id", "=", res_id)]
        )
        return links.conversation_id

    @api.model
    def _selection_res_model(self):
        """Business models a user may link a conversation to: chatter
        (``mail.thread``) models the current user can read. The single
        source of the list, shared with the Inbox's Link to a Record
        window. ``ir.model`` is read with sudo because ordinary internal
        users have no access to it; readability of each model is still
        checked as the user."""
        models = self.env["ir.model"].sudo().search(
            [("transient", "=", False), ("is_mail_thread", "=", True)]
        )
        return [
            (model.model, model.name)
            for model in models.sorted("name")
            if model.model in self.env and self.env[model.model].has_access("read")
        ]

    @api.depends("res_model")
    def _compute_record_type(self):
        # A link to a model outside the list (made by code, or whose
        # module is gone) has no type to show: its record still does.
        offered = {model for model, _name in self._selection_res_model()}
        for link in self:
            link.record_type = link.res_model if link.res_model in offered else False

    def _inverse_record_type(self):
        for link in self:
            if link.record_type:
                link.res_model = link.record_type

    @api.onchange("record_type")
    def _onchange_record_type(self):
        # A record id only means something for the type it was picked
        # from; never carry it over to another type.
        if self.record_type != self.res_model:
            self.res_model = self.record_type
            self.res_id = False
