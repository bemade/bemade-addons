from odoo import api, fields, models


class MailSignatureModelAlias(models.Model):
    """A team inbox a company imposes on one document type: whoever writes
    on such a document, the signature (and the sender, with « Send from the
    signature address ») shows this inbox."""

    _name = "mail.signature.model.alias"
    _description = "Team inbox by document type"
    _order = "company_id, sequence, id"

    sequence = fields.Integer(default=10)
    company_id = fields.Many2one(
        "res.company",
        string="Company",
        required=True,
        index=True,
        ondelete="cascade",
        default=lambda self: self.env.company,
    )
    model_id = fields.Many2one(
        "ir.model",
        string="Document type",
        required=True,
        ondelete="cascade",
        domain="[('is_mail_thread', '=', True), ('transient', '=', False)]",
        help="Documents of this type show the team inbox, whoever writes on them.",
    )
    model_name = fields.Char(
        related="model_id.model", string="Model", store=True, index=True
    )
    alias_id = fields.Many2one(
        "mail.alias",
        string="Team inbox",
        required=True,
        ondelete="cascade",
        domain="[('alias_name', '!=', False), ('alias_domain_id', '!=', False)]",
        help="Address shown in the signature of the emails about these "
        "documents, and their sender when the company setting « Send from "
        "the signature address » is on. It wins over the writer's own "
        "sending address and over a template's fixed sender.",
    )

    _company_model_uniq = models.Constraint(
        "unique(company_id, model_id)",
        "A document type can only have one team inbox per company.",
    )

    @api.model
    def _mail_sender_alias(self, model_name, company):
        """The inbox imposed on ``model_name`` documents of ``company``, or an
        empty recordset."""
        line = self.sudo().search(
            [("company_id", "=", company.id), ("model_name", "=", model_name)], limit=1
        )
        return line.alias_id

    def action_remove(self):
        """Remove the line (the trash button on each row of the list)."""
        self.unlink()
        return True
