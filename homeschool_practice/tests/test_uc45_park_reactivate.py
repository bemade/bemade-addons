# -*- coding: utf-8 -*-
"""UC-45 — A parent puts a parked unit back into practice (task 144).

Acceptance criteria
-------------------
1. **Réactiver** (backend, on the learner's practice access list and in Practice ›
   « À revoir ensemble »): the row is ``unlocked`` again, its first unlock date kept, the
   parking details cleared. Manager only, like Unlock: anyone else gets an AccessError.
2. The menu's action lists the parked rows (default filter: parked) of the parent's
   families.
3. Auto-unlock never reopens a parked unit by itself (it is skipped like a unit a parent
   locked again).
4. A parked unit can still be locked by a parent; « Unlock units taught » on it unlocks it.
"""
from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import ParkCase


@tagged("post_install", "-at_install")
class TestParkReactivate(ParkCase):

    def park(self, unit=None):
        session = self.start_sums(unit=unit)
        session._park(unit or self.small, "button")
        return self.access(unit or self.small)

    def test_reactivate(self):
        access = self.park()
        first = access.unlocked_on
        access.action_reactivate()
        self.assertEqual(access.state, "unlocked")
        self.assertEqual(access.unlocked_on, first)
        self.assertFalse(access.parked_on or access.parked_how or access.parked_session_id)
        self.assertEqual(self.small._unlocked_for(self.student), self.small)

    def test_manager_only(self):
        access = self.park()
        teacher = self.resource_user(self.student)
        with self.assertRaises(AccessError):
            access.with_user(teacher).action_reactivate()
        manager = new_test_user(self.env, login="hs_parent_144", groups="homeschool.group_homeschool_manager")
        access.with_user(manager).action_reactivate()
        self.assertEqual(access.state, "unlocked")

    def test_menu_action(self):
        access = self.park()
        action = self.env.ref("homeschool_practice.action_unit_access_parked")
        self.assertEqual(action.res_model, "homeschool.practice.unit.access")
        self.assertIn("search_default_parked", action.context)
        found = self.env["homeschool.practice.unit.access"].search([("state", "=", "parked")])
        self.assertEqual(found, access)
        self.assertTrue(self.env.ref("homeschool_practice.menu_practice_parked").action)

    def test_auto_unlock_skips_a_parked_unit(self):
        t2, t3, t4 = (self.deck.unit_ids.filtered(lambda u, n=n: u.sequence == n) for n in (2, 3, 4))
        self.deck.auto_unlock_at = 50
        (t2 | t3).action_unlock(self.student)
        self.access(t3).write({"state": "parked"})
        self.Mastery.search([("student_id", "=", self.student.id), ("unit_id", "=", t2.id)]).unlink()
        self.Mastery.create([{"student_id": self.student.id, "item_id": i.id, "box": 4} for i in t2.item_ids])
        t2._auto_unlock_next(self.student)
        self.assertEqual(self.access(t3).state, "parked")

    def test_lock_and_unlock_a_parked_unit(self):
        access = self.park()
        self.small.action_unlock(self.student)
        self.assertEqual(access.state, "unlocked")
        self.park()
        access.action_lock_row()
        self.assertEqual(access.state, "locked")
