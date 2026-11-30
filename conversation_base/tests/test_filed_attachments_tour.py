# Acceptance criteria: a mail with a PDF and an image attachment, filed from
# the Inbox, shows both attachments on the filed message, downloadable, and
# its inline image still renders in the body. A browser tour opens the
# conversation; the server side proves what was filed.

from unittest.mock import patch

from odoo.addons.mail.tests.common import MailCommon, mail_new_test_user
from odoo.tests import HttpCase, tagged

from .helpers_filed_mail import raw_mail


@tagged("post_install", "-at_install")
class TestConversationFiledAttachmentsTour(HttpCase, MailCommon):
    def test_filed_mail_shows_its_files(self):
        user = mail_new_test_user(
            self.env, login="tour_files_u", name="Tour Member", groups="base.group_user"
        )
        user.group_ids += self.env.ref("base.group_system")
        transport = self.env["conversation.transport"].create({"name": "Mailbox"})
        stub = {
            "subject": "Plans du projet",
            "body": '<p>Voici : <img src="cid:logo@example.net"></p>',
            "email_from": "client@example.net",
            "to": ["team@example.com"],
            "external_id": "ext-tour-1",
            "message_id": "<plans-1@example.net>",
        }
        with patch.object(
            type(transport),
            "_fetch",
            return_value={"rfc822": raw_mail(inline=True)},
        ):
            conversation = self.env["mail.conversation"]._capture_stub(transport, stub)
        self.assertEqual(
            sorted(conversation.message_ids.attachment_ids.mapped("name")),
            ["logo.png", "photo.png", "plans.pdf"],
        )
        self.env.cr.flush()
        self.start_tour(
            "/odoo/action-conversation_base.mail_conversation_action",
            "conversation_filed_attachments_tour",
            login=user.login,
        )
