from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    company_signature_enforced = fields.Boolean(
        related="company_id.company_signature_enforced", readonly=False
    )
    company_signature_template = fields.Html(
        related="company_id.company_signature_template", readonly=False
    )
    company_signature_notice = fields.Html(
        related="company_id.company_signature_notice", readonly=False
    )
    company_signature_notice_until = fields.Date(
        related="company_id.company_signature_notice_until", readonly=False
    )
    mail_send_from_signature_address = fields.Boolean(
        related="company_id.mail_send_from_signature_address", readonly=False
    )
    mail_sender_model_alias_ids = fields.One2many(
        related="company_id.mail_sender_model_alias_ids"
    )

    def action_open_mail_sender_model_aliases(self):
        """The company's team inboxes by document type, editable."""
        self.ensure_one()
        company = self.company_id
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Team inbox by document type"),
            "res_model": "mail.signature.model.alias",
            "view_mode": "list",
            "views": [(False, "list")],
            "domain": [("company_id", "=", company.id)],
            "context": {"default_company_id": company.id},
            "target": "current",
        }
