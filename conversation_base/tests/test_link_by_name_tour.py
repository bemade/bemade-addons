# Acceptance criteria: on a conversation's Linked Records tab, a user adds a
# link by choosing a type of record and then the record by name; the list
# shows the record's name. A browser tour drives the real form; the server
# side proves what was stored.

from odoo.addons.mail.tests.common import MailCommon, mail_new_test_user
from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestConversationLinkByNameTour(HttpCase, MailCommon):
    def test_link_a_record_by_type_then_name(self):
        user = mail_new_test_user(
            self.env, login="tour_link_u", name="Tour Member", groups="base.group_user"
        )
        user.group_ids += self.env.ref("base.group_system")
        partner = self.env["res.partner"].create({"name": "Marie Roy"})
        conversation = self.env["mail.conversation"].create({"name": "Demande de prix"})
        self.env.cr.flush()
        self.start_tour(
            "/odoo/action-conversation_base.mail_conversation_action",
            "conversation_link_by_name_tour",
            login=user.login,
        )
        link = conversation.link_ids
        self.assertEqual((link.res_model, link.res_id), ("res.partner", partner.id))
