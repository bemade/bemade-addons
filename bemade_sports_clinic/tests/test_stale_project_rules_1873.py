# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1873 — drop the stale portal-therapist project rules.

Acceptance criteria:

* Older databases still hold four noupdate ``ir.rule`` records left over
  from the clinic's old project integration:
  ``bemade_sports_clinic.project_task_portal_tp_rule``,
  ``bemade_sports_clinic.project_project_portal_tp_rule``,
  ``bemade_sports_clinic.project_task_stage_portal_tp_rule`` and
  ``bemade_sports_clinic.project_tags_portal_tp_rule``. The upgrade
  deletes the rules and their xmlids.
* Nothing else is touched: other rules on the same models stay.
* Run again on a database without them, it does nothing (idempotent).
"""
from odoo.tests import TransactionCase, tagged

from odoo.addons.bemade_sports_clinic.hooks import (
    SC_STALE_PROJECT_RULE_XMLIDS,
    sc_drop_stale_project_rules,
)


@tagged('post_install', '-at_install')
class TestStaleProjectRules1873(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'project.task' not in cls.env:
            cls.skipTest(cls, "project is not installed")
        group = cls.env.ref('bemade_sports_clinic.group_portal_treatment_professional')
        cls.models = {
            'project_task_portal_tp_rule': 'project.task',
            'project_project_portal_tp_rule': 'project.project',
            'project_task_stage_portal_tp_rule': 'project.task.type',
            'project_tags_portal_tp_rule': 'project.tags',
        }
        cls.rules = cls.env['ir.rule']
        for name, model in cls.models.items():
            if cls.env.ref(f'bemade_sports_clinic.{name}', raise_if_not_found=False):
                continue  # a DB that already holds them (older copy)
            rule = cls.env['ir.rule'].create({
                'name': f'Stale rule {name}',
                'model_id': cls.env['ir.model']._get_id(model),
                'groups': [(6, 0, group.ids)],
                'domain_force': "[('id', '=', 0)]",
            })
            cls.env['ir.model.data'].create({
                'module': 'bemade_sports_clinic',
                'name': name,
                'model': 'ir.rule',
                'res_id': rule.id,
                'noupdate': True,
            })
            cls.rules |= rule
        cls.keeper = cls.env['ir.rule'].create({
            'name': 'Unrelated project rule',
            'model_id': cls.env['ir.model']._get_id('project.task'),
            'domain_force': "[(1, '=', 1)]",
        })

    def _xmlid_count(self):
        return self.env['ir.model.data'].search_count([
            ('module', '=', 'bemade_sports_clinic'),
            ('name', 'in', list(SC_STALE_PROJECT_RULE_XMLIDS)),
        ])

    def test_xmlid_list_matches_the_stale_rules(self):
        self.assertEqual(set(SC_STALE_PROJECT_RULE_XMLIDS), set(self.models))

    def test_drops_rules_and_xmlids(self):
        self.assertEqual(self._xmlid_count(), 4)
        dropped = sc_drop_stale_project_rules(self.env)
        self.assertEqual(dropped, 4)
        self.assertEqual(self._xmlid_count(), 0)
        self.assertFalse(self.rules.exists())
        for name in self.models:
            self.assertFalse(self.env.ref(f'bemade_sports_clinic.{name}', raise_if_not_found=False))

    def test_leaves_other_rules(self):
        sc_drop_stale_project_rules(self.env)
        self.assertTrue(self.keeper.exists())

    def test_idempotent(self):
        sc_drop_stale_project_rules(self.env)
        self.assertEqual(sc_drop_stale_project_rules(self.env), 0)
        self.assertEqual(self._xmlid_count(), 0)

    def test_dangling_xmlid_is_dropped(self):
        """An xmlid whose rule was already deleted by hand still goes."""
        self.env.cr.execute("DELETE FROM ir_rule WHERE id = %s", [self.rules[:1].id])
        self.env.invalidate_all()
        sc_drop_stale_project_rules(self.env)
        self.assertEqual(self._xmlid_count(), 0)
