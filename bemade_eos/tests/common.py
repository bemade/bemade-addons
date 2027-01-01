from odoo.tests import TransactionCase, new_test_user


class EosCase(TransactionCase):
    """Synthetic company: a leader, a rock owner, an employee."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.leader = new_test_user(
            cls.env, login="eos_leader", name="Synthetic Leader",
            groups="base.group_user,bemade_eos.group_eos_leadership")
        cls.owner = new_test_user(cls.env, login="eos_owner", name="Synthetic Owner", groups="base.group_user")
        cls.employee = new_test_user(
            cls.env, login="eos_employee", name="Synthetic Employee", groups="base.group_user")
        cls.department = cls.env["hr.department"].create({"name": "Synthetic Service Team"})
        cls.goal = cls.env["eos.goal"].with_user(cls.leader).create({
            "name": "Grow recurring revenue", "year": 2026, "measurable": "+15 % over last year"})
        cls.rock = cls.env["eos.rock"].with_user(cls.leader).create({
            "name": "Launch the maintenance plan offer", "year": 2026, "quarter": "1",
            "owner_id": cls.owner.id, "goal_id": cls.goal.id, "measurable": "Offer published"})
