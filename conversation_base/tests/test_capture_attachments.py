# Acceptance criteria: a mail with a PDF and an image attachment, filed
# into a new or an existing conversation, carries both as ir.attachment
# records on the filed message, downloadable; an inline image still renders
# in the body; filing the same mail again adds no duplicate.

import base64
from email.message import EmailMessage
from unittest.mock import patch

from odoo.tests import TransactionCase

from .helpers_filed_mail import PDF, PNG, raw_mail


class TestCaptureAttachments(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Conversation = cls.env["mail.conversation"]
        cls.transport = cls.env["conversation.transport"].create({"name": "Mailbox"})

    def _capture(self, raw, **kwargs):
        stub = {
            "subject": "Plans",
            "body": "<p>Plans attached.</p>",
            "email_from": "client@example.net",
            "to": ["team@example.com"],
            "external_id": "ext-1",
            "message_id": "<plans-1@example.net>",
        }
        stub.update(kwargs.pop("stub", {}))
        with patch.object(
            type(self.transport), "_fetch", return_value={"rfc822": raw}
        ):
            return self.Conversation._capture_stub(self.transport, stub, **kwargs)

    def _message(self, conversation):
        return conversation.message_ids.filtered("attachment_ids")

    def test_new_conversation_carries_the_files(self):
        conversation = self._capture(raw_mail())
        attachments = self._message(conversation).attachment_ids
        self.assertEqual(sorted(attachments.mapped("name")), ["photo.png", "plans.pdf"])
        by_name = {a.name: a for a in attachments}
        self.assertEqual(base64.b64decode(by_name["plans.pdf"].datas), PDF)
        self.assertEqual(by_name["plans.pdf"].res_model, "mail.conversation")
        self.assertEqual(by_name["plans.pdf"].res_id, conversation.id)

    def test_existing_conversation_carries_the_files(self):
        target = self.Conversation.create({"name": "Existing"})
        self._capture(raw_mail(), mode="existing", target=target)
        self.assertEqual(
            sorted(self._message(target).attachment_ids.mapped("name")),
            ["photo.png", "plans.pdf"],
        )

    def test_inline_image_still_renders_in_body(self):
        conversation = self._capture(
            raw_mail(inline=True),
            stub={"body": '<p>Look: <img src="cid:logo@example.net"></p>'},
        )
        message = self._message(conversation)
        logo = message.attachment_ids.filtered(lambda a: a.name == "logo.png")
        self.assertTrue(logo)
        self.assertNotIn("cid:", message.body)
        self.assertIn("/web/image/%s?access_token=" % logo.id, message.body)

    def test_filing_again_adds_no_duplicate(self):
        target = self.Conversation.create({"name": "Existing"})
        self._capture(raw_mail(), mode="existing", target=target)
        self._capture(raw_mail(), mode="existing", target=target)
        self.assertEqual(len(target.message_ids.filtered("attachment_ids")), 1)
        attachments = self.env["ir.attachment"].search(
            [("res_model", "=", "mail.conversation"), ("res_id", "=", target.id)]
        )
        self.assertEqual(len(attachments), 2)

    def test_mail_without_files_is_filed_as_before(self):
        message = EmailMessage()
        message["Subject"] = "Hello"
        message.set_content("Hello")
        conversation = self._capture(message.as_bytes())
        self.assertFalse(self._message(conversation))
        self.assertEqual(len(conversation.message_ids.filtered("body")), 1)

    def test_unreadable_transport_still_files_theraw_mail(self):
        # The base transport cannot fetch: filing goes ahead, without files.
        conversation = self.Conversation._capture_stub(
            self.transport,
            {"subject": "Hello", "body": "<p>Hi</p>", "external_id": "x"},
        )
        self.assertTrue(conversation)
