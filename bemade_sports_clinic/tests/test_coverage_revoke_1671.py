"""Task 1671 — event coverage is revoked at once when someone stops being a
treatment professional.

Acceptance criteria:
- A portal user who coaches team A and, as a treatment professional, is
  assigned to an event of team B inside the coverage window holds an
  event-coverage row on team B (and reads team B's players).
- Removing the treatment-professional group from the user form
  (``res.users.write`` on ``group_ids``) deletes that event row at once —
  no hourly reconcile — and the user no longer reads team B's players
  (team A, coached through a manual row, stays readable).
- The same happens from the group form (``res.groups.write`` on
  ``user_ids``) and when a group that implied the treatment-professional
  group stops implying it (``implied_ids``).
- A user who stays a treatment professional through another group keeps the
  row.
- An event outside the coverage window is not touched (its assignment stays,
  no row appears).
- A therapist who is TP only through an organization line loses the group
  with the line, and the adopted event row at once with it.
- No other staff row changes: another therapist's manual row and another
  therapist's event row on team B stay.

Temporary-access grants (``source = 'temp'``) are out of scope.
Synthetic fixtures only — this addon's repository is public.
"""
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, tagged

H = timedelta(hours=1)
D = timedelta(days=1)


@tagged("-at_install", "post_install")
class TestCoverageRevoke1671(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.portal = env.ref("base.group_portal")
        cls.portal_tp = env.ref("bemade_sports_clinic.group_portal_treatment_professional")
        cls.Staff = env["sports.team.staff"].with_context(active_test=False)
        org = env["res.partner"].create({"name": "Synthetic Org 1671", "is_company": True})
        cls.team_a, cls.team_b, cls.team_c = env["sports.team"].create([
            {"name": "Synthetic Team A 1671", "parent_id": org.id},
            {"name": "Synthetic Team B 1671", "parent_id": org.id},
            {"name": "Synthetic Team C 1671", "parent_id": org.id},
        ])
        cls.p_a, cls.p_b = env["sports.patient"].create([
            {"first_name": "Alpha", "last_name": "Synthetic1671",
             "team_ids": [Command.set([cls.team_a.id])]},
            {"first_name": "Bravo", "last_name": "Synthetic1671",
             "team_ids": [Command.set([cls.team_b.id])]},
        ])

        def portal_user(login):
            return env["res.users"].with_context(no_reset_password=True).create({
                "name": "Synthetic %s" % login, "login": "%s.1671@example.com" % login,
                "group_ids": [Command.set([cls.portal.id])],
            })

        cls.coach = portal_user("coach")
        cls.other_tp = portal_user("othertp")
        cls.manual_tp = portal_user("manualtp")
        # Manual rows first: a staff row reconciles the portal groups.
        env["sports.team.staff"].create([
            {"team_id": cls.team_a.id, "partner_id": cls.coach.partner_id.id, "role": "coach"},
            {"team_id": cls.team_b.id, "partner_id": cls.manual_tp.partner_id.id,
             "role": "therapist"},
        ])
        (cls.coach | cls.other_tp | cls.manual_tp).write(
            {"group_ids": [Command.link(cls.portal_tp.id)]})

        now = fields.Datetime.now().replace(microsecond=0)
        cls.event = env["sports.event"].create({
            "name": "Synthetic Game 1671",
            "date_start": now + 2 * H, "date_end": now + 5 * H,
            "team_ids": [Command.set([cls.team_b.id])],
            "assigned_staff_ids": [Command.set(
                [cls.coach.id, cls.other_tp.id, cls.manual_tp.id])],
        })
        cls.far_event = env["sports.event"].create({
            "name": "Synthetic Far Game 1671",
            "date_start": now + 60 * D, "date_end": now + 60 * D + 3 * H,
            "team_ids": [Command.set([cls.team_c.id])],
            "assigned_staff_ids": [Command.set([cls.coach.id])],
        })

    # ------------------------------------------------------------ helpers
    def _rows(self, user, team):
        return self.Staff.search([
            ("partner_id", "=", user.partner_id.id), ("team_id", "=", team.id)])

    def _can_see(self, user, patient):
        try:
            return bool(self.env["sports.patient"].with_user(user).search(
                [("id", "=", patient.id)]))
        except AccessError:
            return False

    def _snapshot_others(self):
        rows = self._rows(self.other_tp, self.team_b) | self._rows(self.manual_tp, self.team_b)
        return {r.id: (r.source, r.role, r.temporary_event_ids.ids) for r in rows}

    def assertCoverageGone(self):
        self.assertFalse(self._rows(self.coach, self.team_b),
                         "the event row is gone at once, without the hourly reconcile")
        self.assertFalse(self._can_see(self.coach, self.p_b))
        self.assertTrue(self._can_see(self.coach, self.p_a), "own team A stays readable")

    # ------------------------------------------------------------ tests
    def test_fixture_grants_event_coverage(self):
        row = self._rows(self.coach, self.team_b)
        self.assertEqual((row.source, row.is_auto_created), ("event", True))
        self.assertTrue(self._can_see(self.coach, self.p_b))
        self.assertTrue(self._can_see(self.coach, self.p_a))
        self.assertFalse(self._rows(self.coach, self.team_c), "far event: no row yet")

    def test_user_form_removal_revokes_at_once(self):
        others = self._snapshot_others()
        self.coach.write({"group_ids": [Command.unlink(self.portal_tp.id)]})
        self.assertCoverageGone()
        self.assertEqual(self._snapshot_others(), others, "no other staff row changes")
        self.assertEqual(self._rows(self.manual_tp, self.team_b).source, "manual")
        self.assertEqual(self._rows(self.other_tp, self.team_b).source, "event")

    def test_group_form_removal_revokes_at_once(self):
        others = self._snapshot_others()
        self.portal_tp.write({"user_ids": [Command.unlink(self.coach.id)]})
        self.assertNotIn(self.portal_tp, self.coach.all_group_ids)
        self.assertCoverageGone()
        self.assertEqual(self._snapshot_others(), others, "no other staff row changes")

    def test_implying_group_loses_implication(self):
        wrapper = self.env["res.groups"].create({
            "name": "Synthetic Wrapper 1671",
            "implied_ids": [Command.link(self.portal_tp.id)],
        })
        self.coach.write({"group_ids": [Command.link(wrapper.id)]})
        self.coach.write({"group_ids": [Command.unlink(self.portal_tp.id)]})
        self.assertTrue(self._rows(self.coach, self.team_b), "still TP through the wrapper")
        wrapper.write({"implied_ids": [Command.unlink(self.portal_tp.id)]})
        self.assertCoverageGone()

    def test_still_tp_through_another_group_keeps_row(self):
        wrapper = self.env["res.groups"].create({
            "name": "Synthetic Wrapper 1671",
            "implied_ids": [Command.link(self.portal_tp.id)],
        })
        self.coach.write({"group_ids": [Command.link(wrapper.id)]})
        row = self._rows(self.coach, self.team_b)
        self.coach.write({"group_ids": [Command.unlink(self.portal_tp.id)]})
        self.portal_tp.write({"user_ids": [Command.unlink(self.coach.id)]})
        self.assertIn(self.portal_tp, self.coach.all_group_ids)
        self.assertEqual(self._rows(self.coach, self.team_b), row)
        self.assertTrue(self._can_see(self.coach, self.p_b))

    def test_event_outside_window_untouched(self):
        self.coach.write({"group_ids": [Command.unlink(self.portal_tp.id)]})
        self.assertIn(self.coach, self.far_event.assigned_staff_ids)
        self.assertFalse(self._rows(self.coach, self.team_c))

    def test_unrelated_group_write_is_noop(self):
        others = self._snapshot_others()
        row = self._rows(self.coach, self.team_b)
        self.env.ref("base.group_user").write({"comment": "Synthetic note 1671"})
        self.env["res.groups"].create({"name": "Synthetic Other 1671"}).write(
            {"user_ids": [Command.link(self.coach.id)]})
        self.assertEqual(self._rows(self.coach, self.team_b), row)
        self.assertEqual(self._snapshot_others(), others)

    def test_archive_is_harmless(self):
        others = self._snapshot_others()
        self.coach.write({"active": False})
        self.assertFalse(self._rows(self.coach, self.team_b))
        self.assertEqual(self._snapshot_others(), others)

    def test_tp_only_through_org_line_loses_coverage_with_the_line(self):
        """A therapist whose TP status came only from an organization line
        loses the group when the line goes (pre-existing group reconcile),
        and with it — now at once instead of at the next hourly reconcile —
        the event row the line had adopted."""
        env = self.env
        internal_tp = env.ref("bemade_sports_clinic.group_sports_clinic_treatment_professional")
        org = self.team_b.parent_id
        user = env["res.users"].with_context(no_reset_password=True).create({
            "name": "Synthetic orgtp", "login": "orgtp.1671@example.com",
            "group_ids": [Command.set([env.ref("base.group_user").id])],
        })
        line = env["sports.organization.staff"].create({
            "organization_id": org.id, "partner_id": user.partner_id.id, "role": "therapist",
        })
        self.assertIn(internal_tp, user.group_ids)
        self.event.write({"assigned_staff_ids": [Command.link(user.id)]})
        row = self._rows(user, self.team_b)
        self.assertEqual(row.source, "org")
        line.write({"active": False})
        self.assertNotIn(internal_tp, user.all_group_ids)
        self.assertFalse(self._rows(user, self.team_b))
