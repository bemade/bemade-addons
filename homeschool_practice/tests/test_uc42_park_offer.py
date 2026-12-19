# -*- coding: utf-8 -*-
"""UC-42 — The app offers « Revoir ensemble » when the learner hits the wall (task 144).

Acceptance criteria
-------------------
1. Once 2 DIFFERENT cards of the round have been missed even on their last retry (dropped
   from the round, out of retries), the answer's events carry ``offer_park`` (the unit of
   the card just dropped). A partly right ordering / matching card, dropped at once, counts.
2. At most once per round: a third dropped card does not offer again.
3. One dropped card plus misses fixed on a retry: no offer.
4. Accepting the offer parks the unit with ``parked_how = offer``. Refusing it sends
   nothing (UC-41). When the 2nd card dropped was the round's last, the round is already
   finished: accepting parks the unit and leaves the session ``done``.
5. The offer is per learner and per round: a new round may offer again.
"""
from odoo.tests import tagged

from .common import ParkCase


@tagged("post_install", "-at_install")
class TestParkOffer(ParkCase):

    def offers(self, events):
        return [e["offer_park"] for e in events if e.get("offer_park")]

    def items(self, n):
        return self.small.item_ids.sorted(lambda i: (i.step, i.id))[:n]

    def test_two_dropped_cards_offer_once(self):
        session = self.start_sums()
        a, b = self.items(2)
        events = self.play(session, wrong=a | b)
        self.assertEqual(self.offers(events), [self.small.id])
        self.assertEqual(session.park_offer_unit_id, self.small)
        # offered on the answer that dropped the second card: its third miss, the other one gone
        at = [i for i, e in enumerate(events) if e.get("offer_park")][0]
        attempts = session.attempt_ids.sorted("id")
        before = attempts[:at + 1]
        last = attempts[at].item_id
        self.assertIn(last, a | b)
        self.assertEqual(len(before.filtered(lambda t: t.item_id == last)), 3)
        self.assertEqual(len(before.filtered(lambda t: t.item_id == (a | b) - last)), 3)

    def test_third_dropped_card_does_not_offer_again(self):
        session = self.start_sums()
        events = self.play(session, wrong=self.items(3))
        self.assertEqual(len(self.offers(events)), 1)

    def test_one_dropped_and_one_fixed(self):
        session = self.start_sums()
        a, b = self.items(2)
        events, missed_b = [], False
        while session._current_item():
            item = session._current_item()
            wrong = item == a or (item == b and not missed_b)
            missed_b = missed_b or item == b
            events.append(session._answer(item, "999" if wrong else item.answer)[1])
        self.assertFalse(self.offers(events))

    def test_accepting_the_offer(self):
        session = self.start_sums()
        a, b = self.items(2)
        for events in iter(lambda: self.play(session, wrong=a | b, stop=1), []):
            if self.offers(events):
                break
        self.assertEqual(session.state, "open")
        session._park(self.small, "offer")
        self.assertEqual(session.state, "done")
        access = self.access(self.small)
        self.assertEqual((access.state, access.parked_how), ("parked", "offer"))

    def test_accepting_after_the_round_ended(self):
        session = self.start_sums()
        a, b = self.items(2)
        events = self.play(session, wrong=a | b)
        self.assertTrue(self.offers(events))
        session._finish()
        self.assertEqual(session.state, "done")
        session._park(self.small, "offer")
        self.assertEqual(session.state, "done")
        self.assertEqual(self.access(self.small).state, "parked")
        # idempotent
        session._park(self.small, "offer")
        self.assertEqual(self.access(self.small).parked_session_id, session)

    def test_partly_right_tile_card_counts(self):
        unit = self.Unit.create({"deck_id": self.sums.id, "name": "Synthetic order", "sequence": 3})
        tiles = self.PItem.browse()
        for k in range(4):
            tiles |= self.PItem.create({"unit_id": unit.id, "key": "ord-%s" % k, "step": k,
                                        "prompt": "Smallest first", "answer": "%s|%s|%s" % (k, k + 1, k + 2),
                                        "answer_mode": "order"})
        unit.action_unlock(self.student)
        session = self.start_sums(unit=unit)
        events = []
        while session._current_item():
            item = session._current_item()
            want = item.answer.split("|")
            given = "|".join([want[0], want[2], want[1]]) if item in tiles[:2] else item.answer
            events.append(session._answer(item, given)[1])
        self.assertEqual(self.offers(events), [unit.id])

    def test_a_new_round_may_offer_again(self):
        a, b = self.items(2)
        self.assertTrue(self.offers(self.play(self.start_sums(), wrong=a | b)))
        self.assertTrue(self.offers(self.play(self.start_sums(), wrong=a | b)))
