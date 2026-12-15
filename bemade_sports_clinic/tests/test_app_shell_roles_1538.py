"""Task 1538 — portal app shell: multi-role resolution and the declarative
registries (nav + visibility). Synthetic fixtures only.

Acceptance criteria covered here:

* UC-R1 A user's roles are resolved as a SET from groups and staff rows
  (coach, head_coach, therapist, head_therapist, doctor, clinic_admin,
  internal); nothing in the templates branches on groups.
* UC-R2 Nav visibility = union of ``include`` over the user's roles minus any
  ``exclude`` — a coach who is also a therapist sees both roles' entries, and
  an entry excluded for ``coach`` stays hidden for that same user (exclude
  wins).
* UC-R3 The reserved roles (teacher, secretary; task 1231: parent and player
  are the client app's) resolve to
  nothing today; mapping ``parent`` to a group (test-only) is enough for its
  entries to show / hide as declared — no template edit (AC6).
* UC-R4 ``sc_can(key)`` answers from the visibility registry, raises on an
  unknown key, and every field key hidden from a role is ALSO unreadable for
  that role server-side (the registry decides what is shown, never what is
  allowed).
"""
from odoo import Command
from odoo.tests import TransactionCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_hook, pk_hooks
from odoo.addons.bemade_sports_clinic.models import sc_app_roles as registry
from odoo.addons.bemade_sports_clinic.models.sc_app_nav import SC_APP


@tagged('post_install', '-at_install')
class TestAppShellRoles1538(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.team = env['sports.team'].create({'name': 'Roles Team'})
        portal = env.ref('base.group_portal').id
        coach_g = env.ref('bemade_sports_clinic.group_portal_team_coach').id
        tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id

        def _user(login, groups):
            return env['res.users'].with_context(no_reset_password=True).create({
                'name': login, 'login': '%s@example.com' % login,
                'group_ids': [Command.set(groups)],
            })

        cls.coach = _user('roles.coach', [portal, coach_g])
        cls.tp = _user('roles.tp', [portal, tp_g])
        cls.both = _user('roles.both', [portal, coach_g, tp_g])
        cls.plain = _user('roles.plain', [portal])
        cls.head_coach = _user('roles.headcoach', [portal, coach_g])
        env['sports.team.staff'].create({
            'team_id': cls.team.id, 'partner_id': cls.head_coach.partner_id.id,
            'role': 'head_coach',
        })
        # A test-only group standing in for a future « parent » role.
        cls.parent_group = env['res.groups'].create({'name': 'Test parent 1538'})
        env['ir.model.data'].create({
            'module': 'bemade_sports_clinic', 'name': 'test_group_parent_1538',
            'model': 'res.groups', 'res_id': cls.parent_group.id,
        })
        cls.parent = _user('roles.parent', [portal, cls.parent_group.id])
        cls.coach_parent = _user('roles.coachparent', [portal, coach_g, cls.parent_group.id])

    # -- UC-R1 -----------------------------------------------------------
    def test_roles_resolved_as_a_set(self):
        self.assertEqual(self.coach._sc_app_roles(), frozenset({'coach'}))
        self.assertEqual(self.tp._sc_app_roles(), frozenset({'therapist'}))
        self.assertEqual(self.both._sc_app_roles(), frozenset({'coach', 'therapist'}))
        # Task 1795 (deliberate update): a portal user without a clinic role
        # is a client (the client app's catch-all role).
        self.assertEqual(self.plain._sc_app_roles(), frozenset({'client'}))
        self.assertEqual(self.head_coach._sc_app_roles(), frozenset({'coach', 'head_coach'}))
        admin_roles = self.env.ref('base.user_admin')._sc_app_roles()
        self.assertIn('internal', admin_roles)

    def test_app_roles_exclude_internal_only(self):
        """A plain internal user (no clinic role) is not an app user."""
        app_roles = self.env['portal.kit'].pk_app_roles(SC_APP)
        self.assertFalse(frozenset({'internal'}) & app_roles)
        self.assertTrue(frozenset({'coach'}) & app_roles)
        for reserved in registry.RESERVED_ROLES:
            self.assertIn(reserved, app_roles)
        # The nav shorthand for « every app role » is that same set.
        self.assertEqual(registry.EVERYONE, app_roles & frozenset(registry.ALL_ROLES))

    # -- UC-R2 -----------------------------------------------------------
    def _keys(self, roles, placement, ctx=None):
        return [e['key'] for e in self.env['portal.kit'].pk_visible_nav(roles, placement, ctx or {}, app=SC_APP)]

    def test_tabs_union_of_roles(self):
        coach_tabs = self._keys(self.coach._sc_app_roles(), 'tab')
        tp_tabs = self._keys(self.tp._sc_app_roles(), 'tab')
        both_tabs = self._keys(self.both._sc_app_roles(), 'tab')
        self.assertEqual(coach_tabs, ['teams', 'players', 'pk_activities', 'more'])
        self.assertEqual(tp_tabs, ['teams', 'players', 'notepad', 'pk_activities', 'more'])
        self.assertEqual(both_tabs, tp_tabs)
        self.assertEqual(self._keys(self.plain._sc_app_roles(), 'tab'), [])

    def test_exclude_wins_over_include(self):
        entry = {
            'key': 'test_tp_not_coach', 'label': 'x', 'icon': 'more', 'url': '/x',
            'include': frozenset({'therapist'}), 'exclude': frozenset({'coach'}),
            'requires': None, 'placement': ('tab',), 'sequence': 35,
        }
        with pk_hook(self.env, '_pk_nav', lambda nav: list(nav) + [entry]):
            self.assertIn('test_tp_not_coach', self._keys(self.tp._sc_app_roles(), 'tab'))
            self.assertNotIn('test_tp_not_coach', self._keys(self.both._sc_app_roles(), 'tab'))
            self.assertNotIn('test_tp_not_coach', self._keys(self.coach._sc_app_roles(), 'tab'))

    # Task 5196: the « bookings » entry and its ``requires`` gate moved to
    # bemade_sports_clinic_bookings (its own ``portal.kit._pk_nav``); its
    # test is there (test_bookings_portal_kit_5196).

    # -- UC-R3 -----------------------------------------------------------
    def test_reserved_roles_resolve_to_nothing_today(self):
        for reserved in ('teacher', 'secretary'):
            self.assertIn(reserved, registry.RESERVED_ROLES)
            self.assertEqual(self.env['portal.kit'].pk_roles()[reserved]['groups'], ())
        # Task 1231 (deliberate update): « parent » / « player » are the
        # client app's family roles, mapped to their groups.
        roles = self.env['portal.kit'].pk_roles()
        for family, xmlid in (('parent', 'bemade_sports_clinic.group_portal_parent'),
                              ('player', 'bemade_sports_clinic.group_portal_player')):
            self.assertIn(family, registry.FAMILY_ROLES)
            self.assertEqual(roles[family]['groups'], (xmlid,))
            self.assertEqual(roles[family]['app'], 'fitcrew_client')
        # Task 1795 (deliberate update): without a parent group, the user is
        # a plain portal user — the client app's catch-all role.
        self.assertEqual(self.parent._sc_app_roles(), frozenset({'client'}))

    def test_parent_mapping_is_data_only(self):
        parent_entry = {
            'key': 'test_parent_kids', 'label': 'x', 'icon': 'players', 'url': '/x',
            'include': frozenset({'parent'}), 'exclude': frozenset(),
            'requires': None, 'placement': ('tab',), 'sequence': 25,
        }
        no_parent_entry = {
            'key': 'test_not_parent', 'label': 'y', 'icon': 'more', 'url': '/y',
            'include': frozenset({'coach'}), 'exclude': frozenset({'parent'}),
            'requires': None, 'placement': ('tab',), 'sequence': 26,
        }
        # Task 1231 (deliberate update): the real « parent » role is the
        # client app's; this test keeps a hypothetical STAFF-app parent to
        # prove a mapping is data only.
        mapping = {'parent': {'groups': ('bemade_sports_clinic.test_group_parent_1538',), 'app': SC_APP}}
        with pk_hooks(self.env,
                      _pk_roles=lambda roles: dict(roles, **mapping),
                      _pk_nav=lambda nav: list(nav) + [parent_entry, no_parent_entry]):
            self.assertEqual(self.parent._sc_app_roles(), frozenset({'parent'}))
            parent_tabs = self._keys(self.parent._sc_app_roles(), 'tab')
            # Task 1231 (deliberate update): the staff app's « Plus » is no
            # longer declared for « parent » (EVERYONE excludes the family
            # roles); the parent sees its own entry.
            self.assertEqual(parent_tabs, ['test_parent_kids'])
            coach_parent_tabs = self._keys(self.coach_parent._sc_app_roles(), 'tab')
            self.assertIn('test_parent_kids', coach_parent_tabs)
            self.assertIn('teams', coach_parent_tabs)
            self.assertNotIn('test_not_parent', coach_parent_tabs)
            self.assertIn('test_not_parent', self._keys(self.coach._sc_app_roles(), 'tab'))

    # -- UC-R4 -----------------------------------------------------------
    def test_sc_can_matches_registry(self):
        coach_roles = self.coach._sc_app_roles()
        tp_roles = self.tp._sc_app_roles()
        can = self.env['portal.kit'].pk_can
        # Task 1630: the medical pills for every staff role, « Other medical
        # history » for therapists only.
        self.assertTrue(can('patient.medical_alerts', coach_roles))
        self.assertTrue(can('patient.medical_alerts', tp_roles))
        self.assertFalse(can('patient.medical_history', coach_roles))
        self.assertTrue(can('patient.medical_history', tp_roles))
        # Task 1624: the dashboard widgets replaced the home's fixed sections.
        self.assertTrue(can('dashboard.indicators', coach_roles))
        self.assertFalse(can('dashboard.todo.verify', coach_roles))
        self.assertTrue(can('dashboard.todo.verify', tp_roles))
        self.assertFalse(can('home.clinic_teaser', coach_roles))
        self.assertTrue(can('home.clinic_teaser', tp_roles))
        with self.assertRaises(KeyError):
            can('no.such.key', tp_roles)

    def test_hidden_field_keys_are_denied_by_acl(self):
        """Every field key hidden from a role is unreadable for that role."""
        personas = {'coach': self.coach, 'therapist': self.tp}
        checked = 0
        for key, spec in self.env['portal.kit'].pk_visibility().items():
            if not spec.get('field'):
                continue
            model = self.env[spec['model']]
            field = model._fields[spec['field']]
            for role, user in personas.items():
                shown = self.env['portal.kit'].pk_can(key, user._sc_app_roles())
                readable = model.with_user(user)._has_field_access(field, 'read')
                if not shown:
                    self.assertFalse(
                        readable, "%s is hidden from %s but readable" % (key, role))
                    checked += 1
        self.assertGreaterEqual(checked, 4)
