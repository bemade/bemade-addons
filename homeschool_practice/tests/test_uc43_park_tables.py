# -*- coding: utf-8 -*-
"""UC-43 — Never on the times tables (task 144).

Acceptance criteria
-------------------
1. On a deck with ``quest_daily`` set (the times tables), the card payload says the unit
   cannot be set aside (``can_park`` false): the screen shows no « Revoir ensemble » button.
   On another deck it is true and names the unit (``unit_id``).
2. No offer on such a deck, however many cards are dropped.
3. ``/session/park`` is refused there (the model raises; the route answers an error), and
   the unit stays unlocked.
"""
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .common import ParkCase, ParkHttpCase


@tagged("post_install", "-at_install")
class TestParkTables(ParkCase):

    def setUp(self):
        super().setUp()
        self.deck.quest_daily = True
        self.t7.action_unlock(self.student)

    def test_no_offer_on_tables(self):
        session = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        items = self.t7.item_ids.sorted(lambda i: (i.step, i.id))[:3]
        events = self.play(session, wrong=items)
        self.assertFalse([e for e in events if e.get("offer_park")])
        self.assertFalse(session.park_offer_unit_id)

    def test_park_refused_on_tables(self):
        session = self.Session._start(self.student, self.deck, kind="unit", unit=self.t7)
        with self.assertRaises(UserError):
            session._park(self.t7, "button")
        self.assertEqual(session.state, "open")
        self.assertEqual(self.access(self.t7).state, "unlocked")


@tagged("post_install", "-at_install")
class TestParkTablesApi(ParkHttpCase):

    def test_payload_flag(self):
        self.deck.quest_daily = True
        self.authenticate("hs_learner", "hs_learner")
        tables = self.call("/session/start", deck_id=self.deck.id)
        self.assertIs(tables["item"]["can_park"], False)
        sums = self.call("/session/start", deck_id=self.sums.id)
        self.assertIs(sums["item"]["can_park"], True)
        self.assertIn(sums["item"]["unit_id"], (self.small | self.big).ids)
        self.assertEqual(self.call("/home")["labels"]["park"], "Revoir ensemble")

    @mute_logger("odoo.http")
    def test_route_refused(self):
        self.deck.quest_daily = True
        self.authenticate("hs_learner", "hs_learner")
        res = self.call("/session/start", deck_id=self.deck.id)
        t7 = self.deck.unit_ids.filtered(lambda u: u.sequence == 7)
        body = self.raw("/session/park", session_id=res["session_id"], unit_id=t7.id)
        self.assertIn("error", body)
        self.assertEqual(self.access(t7).state, "unlocked")
