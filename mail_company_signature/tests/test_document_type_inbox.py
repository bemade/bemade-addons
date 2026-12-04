"""Use case: a team inbox per document type.

A company maps document types (models) to team inboxes (purchase orders ->
purchasing@). Whoever writes on such a document, the signature (and, with
« Send from the signature address », From / Reply-To) shows the mapped inbox.

Acceptance criteria:
- AC1: a user whose Sending address is inbox A writes on a mapped document:
  the sending address is the mapped inbox B, labelled with B's team; the
  signature of the email shows B, and with the setting on From is
  "Name (Team B)" <B> and Reply-To B.
- AC2: a document type without a line: unchanged (the user's inbox A).
- AC3: the line is per company: a document of a company without a line is
  unchanged; a document without a company uses the writer's current company.
- AC4: a template's fixed sender (purchasing@) still applies on an unmapped
  document; on a mapped document the mapping wins (record rule first).
- AC5: portal authors keep their own address.
- AC6: one line per (company, document type).
- AC7: a reply to an email sent from the mapped inbox (setting on) lands back
  on the document, not as a new record through the inbox.
- AC8: Settings › Emails shows the company's lines and opens them for
  editing; internal users may read the lines, only administrators change them.
"""

from psycopg2 import IntegrityError

from odoo.exceptions import AccessError
from odoo.tests import Form, tagged
from odoo.tools import email_normalize, mute_logger

from .common_sender import SenderCommon

SIG_START = "Intégrateur"


@tagged("post_install", "-at_install")
class TestDocumentTypeInbox(SenderCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        IrModel = cls.env["ir.model"]
        cls.orders_team = cls.env["hr.department"].create({"name": "Orders Team"})
        cls.orders_alias = cls.env["mail.alias"].create(
            {
                "alias_name": "orders-test",
                "alias_domain_id": cls.mail_alias_domain.id,
                "alias_model_id": IrModel._get_id("hr.job"),
                "alias_parent_model_id": IrModel._get_id("hr.department"),
                "alias_parent_thread_id": cls.orders_team.id,
            }
        )
        cls.orders_email = "orders-test@%s" % cls.alias_domain
        cls.Line = cls.env["mail.signature.model.alias"]

    def _map(self, model="res.partner", alias=None, company=None):
        line = self.Line.sudo().create(
            {
                "company_id": (company or self.company_a).id,
                "model_id": self.env["ir.model"]._get_id(model),
                "alias_id": (alias or self.orders_alias).id,
            }
        )
        self.env.flush_all()
        return line

    # AC1 -------------------------------------------------------------
    def test_ac1_mapping_beats_user_sending_address(self):
        self._set_alias(self.u_full, self.alias)
        self._map()
        info = self.u_full._mail_sender_info(self.document)
        self.assertEqual(info["email"], self.orders_email)
        self.assertEqual(info["label"], "Orders Team")
        self.assertEqual(info["source"], "record")
        self.assertFalse(info["personal"])

    def test_ac1_signature_shows_mapped_inbox(self):
        self._enable()
        self._set_alias(self.u_full, self.alias)
        self._map()
        _message, mail = self._post(self.u_full)
        signature = self._signature_part(mail.body_html, SIG_START)
        self.assertMentions(signature, self.orders_email)
        self.assertNotMentions(signature, self.alias_email)

    def test_ac1_from_with_setting(self):
        self._setting()
        self._set_alias(self.u_full, self.alias)
        self._map()
        message, mail = self._post(self.u_full)
        expected = '"Sig sig_full (Orders Team)" <%s>' % self.orders_email
        self.assertEqual(message.email_from, expected)
        self.assertEqual(mail.email_from, expected)
        self.assertEqual(email_normalize(mail.reply_to), self.orders_email)

    # AC2 -------------------------------------------------------------
    def test_ac2_unmapped_model_unchanged(self):
        self._set_alias(self.u_full, self.alias)
        self._map(model="hr.department")
        self.assertEqual(self.u_full._mail_sender_address(self.document), self.alias_email)
        self.assertEqual(self.u_full._mail_sender_address(self.team_record), self.orders_email)

    # AC3 -------------------------------------------------------------
    def test_ac3_per_company(self):
        self._set_alias(self.u_full, self.alias)
        self._map(company=self.company_b)
        self.assertEqual(self.u_full._mail_sender_address(self.document), self.alias_email)
        document_b = self.env["res.partner"].create({"name": "Doc B", "company_id": self.company_b.id})
        self.assertEqual(self.u_full._mail_sender_address(document_b), self.orders_email)

    def test_ac3_no_company_uses_current_company(self):
        self._set_alias(self.u_full, self.alias)
        self._map()
        shared = self.env["res.partner"].create({"name": "Shared Doc", "company_id": False})
        self.assertEqual(
            self.u_full._mail_sender_address(shared.with_user(self.u_full)), self.orders_email
        )
        self.assertEqual(
            self.u_b._mail_sender_address(shared.with_user(self.u_b)),
            self.u_b._mail_sender_address(),
            "user of company B: no line for B",
        )

    # AC4 -------------------------------------------------------------
    def test_ac4_template_fixed_sender(self):
        self._set_alias(self.u_full, self.alias)
        self._map(model="hr.department")
        self.assertEqual(
            self.u_full._mail_sender_address(self.document, self.fixed_from), self.fixed_from
        )
        self.assertEqual(
            self.u_full._mail_sender_address(self.team_record, self.fixed_from), self.orders_email
        )

    # AC5 -------------------------------------------------------------
    def test_ac5_portal_personal(self):
        self._map()
        info = self.u_portal._mail_sender_info(self.document)
        self.assertEqual(info["email"], "sig_portal@example.com")
        self.assertTrue(info["personal"])

    # AC6 -------------------------------------------------------------
    def test_ac6_one_line_per_company_and_model(self):
        self._map()
        self._map(company=self.company_b)
        with mute_logger("odoo.sql_db"), self.assertRaises(IntegrityError), self.cr.savepoint():
            self._map(alias=self.alias)

    # AC7 -------------------------------------------------------------
    def test_ac7_reply_comes_back_on_document(self):
        self._setting()
        self._map()
        sent, mail = self._post(self.u_noemp)
        self.assertEqual(email_normalize(mail.reply_to), self.orders_email)
        raw = "\r\n".join(
            [
                f"From: Sender Supplier <{self.external.email}>",
                f"To: {self.orders_email}",
                "Subject: RE: Sender Document",
                "Message-ID: <doc-type-inbox-1@supplier.example.com>",
                f"In-Reply-To: {sent.message_id}",
                f"References: {sent.message_id}",
                "MIME-Version: 1.0",
                'Content-Type: text/plain; charset="utf-8"',
            ]
        ) + "\r\n\r\nPrice attached.\r\n"
        with self.mock_mail_gateway():
            thread_id = self.env["mail.thread"].message_process(None, raw)
        self.assertEqual(thread_id, self.document.id)
        self.assertFalse(self.env["hr.job"].search([("name", "ilike", "Sender Document")]))
        reply = self.document.message_ids.filtered(lambda m: m.message_type == "email")
        self.assertEqual(reply.parent_id, sent)

    # AC8 -------------------------------------------------------------
    def test_ac8_settings(self):
        line = self._map()
        form = Form(self.env["res.config.settings"])  # the settings view loads
        self.assertEqual(len(form.mail_sender_model_alias_ids), 1)
        settings = self.env["res.config.settings"].create({})
        self.assertEqual(settings.mail_sender_model_alias_ids, line)
        action = settings.action_open_mail_sender_model_aliases()
        self.assertEqual(action["res_model"], "mail.signature.model.alias")
        self.assertEqual(self.Line.search(action["domain"]), line)
        self.assertEqual(action["context"]["default_company_id"], self.company_a.id)
        # The list the button opens is editable: add a line through it.
        new = self.Line.with_context(action["context"]).create(
            {"model_id": self.env["ir.model"]._get_id("hr.department"), "alias_id": self.alias.id}
        )
        self.assertEqual(new.company_id, self.company_a)
        self.assertEqual(new.model_name, "hr.department")

    def test_ac8_remove_line(self):
        """A line can be removed from the list the settings button opens: each
        row carries a remove button (Barry, round 4: « no way to remove »)."""
        line = self._map()
        views = self.Line.get_views([(False, "list")])
        self.assertIn('name="action_remove"', views["views"]["list"]["arch"])
        line.action_remove()
        self.assertFalse(line.exists())
        self.assertFalse(self.Line._mail_sender_alias("res.partner", self.company_a))
        # Only settings administrators may remove one.
        other = self._map(model="hr.job")
        with self.assertRaises(AccessError):
            other.with_user(self.u_full).action_remove()

    def test_ac8_access(self):
        line = self._map()
        self.assertEqual(self.Line.with_user(self.u_full).search([]), line)
        with self.assertRaises(AccessError):
            line.with_user(self.u_full).write({"alias_id": self.alias.id})
        with self.assertRaises(AccessError):
            self.Line.with_user(self.u_full).create(
                {"model_id": self.env["ir.model"]._get_id("hr.job"), "alias_id": self.alias.id}
            )
