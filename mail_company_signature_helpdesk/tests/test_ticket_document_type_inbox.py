"""Use case: tickets and the company's team inbox by document type.

Acceptance criteria (company signature policy on):
- AC1: a ticket whose team has an inbox shows the team's inbox, even when the
  company maps « Ticket » to another inbox.
- AC2: a ticket of a team without an inbox, with a « Ticket » line: the
  line's inbox, whoever writes (it beats the agent's own sending address).
- AC3: no line and no team inbox: the agent's own rule (unchanged).
"""

from odoo.tests import tagged

from .common import TicketSenderCommon


@tagged("post_install", "-at_install")
class TestTicketDocumentTypeInbox(TicketSenderCommon):
    def setUp(self):
        super().setUp()
        self.env.invalidate_all()
        self.quiet_ticket = self.env["helpdesk.ticket"].create(
            {"name": "Quiet ticket", "team_id": self.no_alias_team.id, "partner_id": self.customer.id}
        )

    def _map_tickets(self):
        self.env["mail.signature.model.alias"].sudo().create(
            {
                "company_id": self.company.id,
                "model_id": self.env["ir.model"]._get_id("helpdesk.ticket"),
                "alias_id": self.sac_alias.id,
            }
        )
        self.env.flush_all()

    def test_ac1_team_inbox_first(self):
        self._map_tickets()
        info = self.agent_sendas._mail_sender_info(self.ticket)
        self.assertEqual(info["email"], self.care_email)
        self.assertEqual(info["label"], "Care Test")

    def test_ac2_line_for_teams_without_inbox(self):
        self._map_tickets()
        for agent in (self.agent, self.agent_sendas):
            info = agent._mail_sender_info(self.quiet_ticket)
            self.assertEqual(info["email"], self.sac_email)
            self.assertEqual(info["source"], "record")

    def test_ac3_nothing_mapped_unchanged(self):
        self.assertEqual(self.agent_sendas._mail_sender_address(self.quiet_ticket), self.buying_email)
        self.assertEqual(self.agent._mail_sender_address(self.quiet_ticket), "desk.agent@example.com")
