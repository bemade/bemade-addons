# Acceptance criteria: on a conversation's Linked Records tab a user adds a
# link by choosing the type of record and then the record by name; the list
# shows the record's name; the types offered are the Inbox's Link to a
# Record window's, from one list; existing links keep working.

from odoo.fields import Command
from odoo.tests import Form, TransactionCase


class TestLinkedRecords(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.conversation = cls.env["mail.conversation"].create({"name": "Quote"})
        cls.partner = cls.env["res.partner"].create({"name": "Marie Roy"})

    def test_link_added_by_type_then_record(self):
        with Form(self.conversation) as form:
            with form.link_ids.new() as line:
                line.record_type = "res.partner"
                line.res_id = self.partner.id
        link = self.conversation.link_ids
        self.assertEqual(len(link), 1)
        self.assertEqual((link.res_model, link.res_id), ("res.partner", self.partner.id))
        self.assertEqual(link.record_type, "res.partner")

    def test_record_shown_by_name(self):
        link = self.env["mail.conversation.link"].create(
            {
                "conversation_id": self.conversation.id,
                "res_model": "res.partner",
                "res_id": self.partner.id,
            }
        )
        [values] = link.web_read(
            {"res_id": {"fields": {"display_name": {}}}, "record_type": {}}
        )
        self.assertEqual(values["res_id"]["display_name"], "Marie Roy")
        self.assertEqual(values["record_type"], "res.partner")

    def test_changing_type_forgets_the_record(self):
        with Form(self.conversation) as form:
            with form.link_ids.new() as line:
                line.record_type = "res.partner"
                line.res_id = self.partner.id
                line.record_type = "res.users"
                self.assertFalse(line.res_id)

    def test_link_to_model_outside_the_list_keeps_working(self):
        offered = {model for model, _name in self.env["mail.conversation.link"]._selection_res_model()}
        self.assertNotIn("res.country", offered)
        country = self.env["res.country"].search([], limit=1)
        link = self.env["mail.conversation.link"].create(
            {
                "conversation_id": self.conversation.id,
                "res_model": "res.country",
                "res_id": country.id,
            }
        )
        self.assertFalse(link.record_type)
        [values] = link.web_read({"res_id": {"fields": {"display_name": {}}}})
        self.assertEqual(values["res_id"]["display_name"], country.display_name)

    def test_plain_internal_user_is_offered_types(self):
        user = self.env["res.users"].create(
            {
                "name": "Plain User",
                "login": "plain_link_user@example.com",
                "group_ids": [Command.set([self.env.ref("base.group_user").id])],
            }
        )
        offered = self.env["mail.conversation.link"].with_user(user)._selection_res_model()
        self.assertIn("res.partner", dict(offered))
