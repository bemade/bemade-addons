"""Task 1589 — activity permissions: who sees, edits, completes and cancels.
Synthetic fixtures only (invented names and summaries).

Owner decision 2026-10-12:

* Therapists (team TPs) and the assignee act (modify / complete / cancel /
  reschedule / reassign) on the activities of their team scope.
* Coaches see and act ONLY on the activities assigned to them or created by
  them — they never see any other activity (no list row, no count, no
  detail page, no download).
* Clinic administrators (and system admins) are unchanged: everything.

Acceptance criteria:

* UC-P1 (role x action matrix) view list, view detail, complete, cancel,
  reschedule, reassign, pencil save:
  coach-assignee OK, coach-creator OK, coach on another's activity refused
  (not even listed), TP in scope OK, TP out of scope refused, clinic admin OK.
* UC-P2 The coach record rule hides every other activity, including from
  ORM searches / counts made as the coach (the lists, tabs and the home
  counter search as the user).
* UC-P3 Coach writes run with sudo() only after the helper check; a refused
  act redirects with ``error=not_allowed`` and changes nothing.
* UC-P4 An activity a coach creates from the portal (sudo create) has the
  coach as ``create_uid`` — so the coach keeps seeing it once it is
  assigned to someone else.
* UC-P5 App shell: the card's Done / trash / pencil are shown only to who
  may act (task 1804: the kit's card; a refusal is the kit's 403 / 404).
* UC-P6 The noupdate-safe migration (migrations/19.0.1.59.0) carries the
  same domain as the XML rule and rewrites an old rule.
* UC-P7 The daily digest's « verifications pending » count of a coach line
  counts only the coach's own activities.
* UC-P8 (browser tour) a coach completes their own activity from the
  player's Activities tab and never sees the therapist's.
"""
import importlib.util
import os
from unittest.mock import patch

from odoo import Command, fields
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from odoo.addons.bemade_sports_clinic.tests.test_app_shell_switch_1538 import AppShellCommon



def _load_migration():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                        'migrations', '19.0.1.59.0', 'post-migrate.py')
    spec = importlib.util.spec_from_file_location('bsc_migration_19_0_1_59_0', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


migration = _load_migration()


def _load_migration_1813():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                        'migrations', '19.0.2.7.0', 'post-migrate.py')
    spec = importlib.util.spec_from_file_location('bsc_migration_19_0_2_7_0_1589', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


migration_1813 = _load_migration_1813()


class ActivityPermissionsCommon(AppShellCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        portal = env.ref('base.group_portal').id
        tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
        admin_g = env.ref('bemade_sports_clinic.group_sports_clinic_admin').id
        new_user = env['res.users'].with_context(no_reset_password=True).create
        # A therapist of ANOTHER team (out of scope for team A's activities).
        cls.tp_b = new_user({
            'name': 'PP TP B', 'login': 'pp.tpb@example.com', 'password': 'pp-tpb',
            'group_ids': [Command.set([portal, tp_g])],
        })
        env['sports.team.staff'].create({
            'team_id': cls.team_b.id, 'partner_id': cls.tp_b.partner_id.id, 'role': 'therapist',
        })
        # A clinic administrator staffing no team.
        cls.clinic_admin = new_user({
            'name': 'PP Clinic Admin', 'login': 'pp.admin@example.com', 'password': 'pp-admin',
            'group_ids': [Command.set([admin_g])],
        })
        todo = env.ref('mail.mail_activity_data_todo')
        patient_model = env['ir.model']._get('sports.patient').id

        def vals(summary, user, res_id=None):
            return {
                'res_model_id': patient_model, 'res_id': res_id or cls.player.id,
                'activity_type_id': todo.id, 'summary': summary, 'user_id': user.id,
            }
        Activity = env['mail.activity']
        # Assigned to the coach (created by someone else).
        cls.act_coach_assigned = Activity.create(vals('Coach assigned task', cls.coach))
        # Created by the coach the way the portal does it (sudo keeps the
        # uid), assigned to the therapist.
        cls.act_coach_created = Activity.with_user(cls.coach).sudo().create(
            vals('Coach created task', cls.tp))
        # Assigned to the coach but on another team's player: out of scope.
        cls.act_coach_out_of_scope = Activity.create(
            vals('Coach other team task', cls.coach, res_id=cls.player_b.id))
        # cls.act_player / act_injury / act_team / act_event: the TP's,
        # created by the superuser — a coach never sees them.
        cls.coach_own = cls.act_coach_assigned | cls.act_coach_created
        cls.tp_only = cls.act_player | cls.act_injury | cls.act_team | cls.act_event

    # -- helpers ---------------------------------------------------------
    def _login(self, who):
        logins = {
            'coach': ('pc.coach@example.com', 'pc-coach'),
            'tp': ('pc.tp@example.com', 'pc-tp'),
            'tp_b': ('pp.tpb@example.com', 'pp-tpb'),
            'admin': ('pp.admin@example.com', 'pp-admin'),
        }
        self.authenticate(*logins[who])

    def _post(self, url, **data):
        data['csrf_token'] = self._csrf()
        return self.url_open(url, data=data, allow_redirects=False)

    def _save(self, record, field, value):
        record.invalidate_recordset()
        return self.url_open('/my/app/save/%s/%s' % (record._name, record.id), data={
            'field': field, 'value': value, 'csrf_token': self._csrf(),
            'write_date': fields.Datetime.to_string(record.write_date)}, allow_redirects=False)

    @staticmethod
    def _open(activity):
        """Still open: neither deleted (cancel) nor archived (done)."""
        activity.invalidate_recordset()
        return bool(activity.exists() and activity.active)

    def _detail_status(self, activity):
        # Task 1804: the card is the kit's.
        return self.url_open('/my/app/activities/%s' % activity.id, allow_redirects=False).status_code

    @staticmethod
    def _row_ids(tree):
        return {int(i) for i in tree.xpath('//article[@data-pk-activity]/@data-pk-activity')}


@tagged('post_install', '-at_install')
class TestActivityPermissions1589(ActivityPermissionsCommon):

    # -- UC-P2 -----------------------------------------------------------
    def test_coach_rule_hides_others(self):
        Activity = self.env['mail.activity'].with_user(self.coach)
        domain = [('res_model', 'in', ('sports.patient', 'sports.team', 'sports.event'))]
        self.assertEqual(Activity.search(domain), self.coach_own)
        self.assertEqual(Activity.search_count(domain), 2)
        # The therapist still sees the whole team-A scope.
        tp_seen = self.env['mail.activity'].with_user(self.tp).search(domain)
        self.assertEqual(tp_seen, self.coach_own | self.tp_only)
        # The counters on the player / team / event follow the rule.
        self.assertEqual(self.player.with_user(self.coach).activity_count, 2)
        self.assertEqual(self.team_a.with_user(self.coach).activity_count, 0)

    def test_coach_lists_only_own(self):
        self._switch(True)
        self._login('coach')
        _text, tree = self._get('/my/player?player_id=%s&tab=activities' % self.player.id)
        self.assertEqual(self._row_ids(tree), set(self.coach_own.ids))
        _text, tree = self._get('/my/team?team_id=%s&tab=activities' % self.team_a.id)
        self.assertNotIn(self.act_team.id, self._row_ids(tree))
        # « My to-dos » (task 1804: the kit's list): assigned to the coach in scope.
        _text, tree = self._get('/my/app/activities')
        self.assertEqual(self._row_ids(tree), {self.act_coach_assigned.id})

    def test_tp_lists_scope(self):
        self._switch(True)
        self._login('tp')
        _text, tree = self._get('/my/player?player_id=%s&tab=activities' % self.player.id)
        self.assertEqual(self._row_ids(tree),
                         set((self.coach_own | self.act_player | self.act_injury).ids))

    # -- UC-P1: detail -----------------------------------------------------
    @mute_logger('odoo.http', 'odoo.addons.base.models.ir_rule')
    def test_detail_matrix(self):
        self._switch(True)
        cases = [
            ('coach', self.act_coach_assigned, 200),
            ('coach', self.act_coach_created, 200),
            ('coach', self.act_player, 404),
            ('coach', self.act_team, 404),
            ('coach', self.act_event, 404),
            ('coach', self.act_coach_out_of_scope, 404),
            ('tp', self.act_player, 200),
            ('tp', self.act_coach_assigned, 200),
            # Task 1589: team / event activities of the scope open for a TP
            # (the #1586 view rule only knew patients).
            ('tp', self.act_team, 200),
            ('tp', self.act_event, 200),
            ('tp_b', self.act_player, 404),
            ('tp_b', self.act_team, 404),
            ('admin', self.act_player, 200),
            ('admin', self.act_team, 200),
            ('admin', self.act_coach_out_of_scope, 200),
        ]
        for who, activity, expected in cases:
            self._login(who)
            with self.subTest(who=who, activity=activity.summary):
                self.assertEqual(self._detail_status(activity), expected)

    # -- UC-P1 / UC-P3: complete (task 1804: the kit's done route; a
    # to-do outside the viewer's scope answers 404, a non-actor 403) -------
    def _complete(self, activity, **extra):
        return self._post('/my/app/activities/%s/done' % activity.id,
                          feedback='Synthetic feedback', **extra)

    def test_coach_completes_own(self):
        self._switch(True)
        self._login('coach')
        for activity in self.coach_own:
            resp = self._complete(activity, return_url='/my/app/activities')
            self.assertEqual(resp.status_code, 303)
            self.assertFalse(self._open(activity))
        # The done message is authored by the coach (sudo keeps the uid).
        message = self.env['mail.message'].search([
            ('model', '=', 'sports.patient'), ('res_id', '=', self.player.id),
            ('mail_activity_type_id', '!=', False)], order='id desc', limit=1)
        self.assertEqual(message.author_id, self.coach.partner_id)

    @mute_logger('odoo.http')
    def test_complete_refused(self):
        self._switch(True)
        for who, activity in (('coach', self.act_player), ('coach', self.act_coach_out_of_scope),
                              ('tp_b', self.act_player)):
            self._login(who)
            resp = self._complete(activity)
            self.assertIn(resp.status_code, (403, 404))
            self.assertTrue(self._open(activity), who)

    def test_complete_allowed_tp_and_admin(self):
        self._switch(True)
        self._login('tp')
        self._complete(self.act_coach_assigned)
        self.assertFalse(self._open(self.act_coach_assigned))
        self._login('admin')
        self._complete(self.act_coach_out_of_scope)
        self.assertFalse(self._open(self.act_coach_out_of_scope))

    # -- UC-P1 / UC-P3: delete (the kit's, with « Undo ») ------------------
    def test_cancel_matrix(self):
        self._switch(True)
        refused = [('coach', self.act_player), ('coach', self.act_team),
                   ('tp_b', self.act_coach_assigned)]
        with mute_logger('odoo.http'):
            for who, activity in refused:
                self._login(who)
                resp = self._post('/my/app/activities/%s/delete' % activity.id)
                self.assertIn(resp.status_code, (403, 404))
                self.assertTrue(self._open(activity), who)
        allowed = [('coach', self.act_coach_assigned), ('coach', self.act_coach_created),
                   ('tp', self.act_team), ('admin', self.act_event)]
        for who, activity in allowed:
            self._login(who)
            resp = self._post('/my/app/activities/%s/delete' % activity.id)
            self.assertEqual(resp.status_code, 303)
            self.assertFalse(activity.exists(), who)

    # -- UC-P1: reschedule (task 1807: the kit's « Postpone ») ------------
    def _postpone(self, activity, day):
        return self._post('/my/app/activities/%s/postpone' % activity.id, when='date', date=day,
                          return_url='/my/app/activities')

    @mute_logger('odoo.http')
    def test_reschedule_matrix(self):
        new_day = '2031-03-04'
        self._login('coach')
        # The creator (not the assignee) may reschedule.
        resp = self._postpone(self.act_coach_created, new_day)
        self.assertEqual(resp.status_code, 303)
        self.act_coach_created.invalidate_recordset()
        self.assertEqual(fields.Date.to_string(self.act_coach_created.date_deadline), new_day)
        before = self.act_player.date_deadline
        resp = self._postpone(self.act_player, new_day)
        self.assertIn(resp.status_code, (403, 404))
        self.act_player.invalidate_recordset()
        self.assertEqual(self.act_player.date_deadline, before)
        # A TP in scope reschedules an activity assigned to someone else.
        self._login('tp')
        self.assertEqual(self._postpone(self.act_coach_assigned, new_day).status_code, 303)
        self.act_coach_assigned.invalidate_recordset()
        self.assertEqual(fields.Date.to_string(self.act_coach_assigned.date_deadline), new_day)

    # -- UC-P1: reassign (task 1804: the kit card's assignee field) ---------
    def test_reassign_matrix(self):
        self._switch(True)
        self._login('coach')
        self.assertEqual(self._save(self.act_coach_assigned, 'user_id', self.tp.id).status_code, 200)
        self.assertEqual(self.act_coach_assigned.user_id, self.tp)
        with mute_logger('odoo.http'):
            self.assertIn(self._save(self.act_player, 'user_id', self.coach.id).status_code, (403, 404))
            self.assertEqual(self.act_player.user_id, self.tp)
            self._login('tp_b')
            self.assertIn(self._save(self.act_player, 'user_id', self.tp_b.id).status_code, (403, 404))
        self.assertEqual(self.act_player.user_id, self.tp)
        self._login('tp')
        self.assertEqual(self._save(self.act_coach_created, 'user_id', self.coach.id).status_code, 200)
        self.assertEqual(self.act_coach_created.user_id, self.coach)

    # -- UC-P1: pencil save -----------------------------------------------
    def test_pencil_matrix(self):
        self._switch(True)
        self._login('coach')
        self.assertEqual(self._save(self.act_coach_assigned, 'summary', 'Coach pencil').status_code, 200)
        self.assertEqual(self.act_coach_assigned.summary, 'Coach pencil')
        self.assertEqual(self._save(self.act_coach_created, 'note', 'Synthetic coach note').status_code, 200)
        with mute_logger('odoo.http'):
            self.assertIn(self._save(self.act_player, 'summary', 'Nope').status_code, (403, 404))
            self._login('tp_b')
            self.assertIn(self._save(self.act_player, 'summary', 'Nope').status_code, (403, 404))
        self.assertEqual(self.act_player.summary, 'Player task')
        self._login('tp')
        self.assertEqual(self._save(self.act_coach_assigned, 'summary', 'TP pencil').status_code, 200)
        self._login('admin')
        self.assertEqual(self._save(self.act_team, 'summary', 'Admin pencil').status_code, 200)

    # -- UC-P4 -----------------------------------------------------------
    def test_portal_created_activity_keeps_coach_uid(self):
        self._switch(True)
        self._login('coach')
        resp = self._post('/my/activity/save', model='sports.patient', res_id=self.player.id,
                          summary='Coach portal created', user_id=self.tp.id,
                          date_deadline='2031-01-02',
                          return_url='/my/player?player_id=%s&tab=activities' % self.player.id)
        self.assertIn('success=activity_created', resp.headers['Location'])
        created = self.env['mail.activity'].search([('summary', '=', 'Coach portal created')])
        self.assertEqual(len(created), 1)
        self.assertEqual(created.create_uid, self.coach)
        self.assertEqual(created.user_id, self.tp)
        # Assigned to the therapist, still the coach's: visible and actionable.
        self.assertEqual(self._detail_status(created), 200)
        self.assertIn(created, self.env['mail.activity'].with_user(self.coach).search([]))

    # -- UC-P5 -----------------------------------------------------------
    def test_shell_buttons_follow_act_rule(self):
        self._switch(True)
        self._login('coach')
        _text, tree = self._get('/my/app/activities/%s' % self.act_coach_created.id)
        card = '//article[@data-pk-activity="%s"]' % self.act_coach_created.id
        self.assertTrue(tree.xpath(card + '//button[@data-pk-action="activity.done"]'))
        self.assertTrue(tree.xpath(card + '//*[@data-pk-action="activity.delete"]'))
        self.assertTrue(tree.xpath(card + '[@data-pk-edit-card]'))
        # Someone who may open but not act (forced) gets no Done / trash / pencil.
        Kit = type(self.env['portal.kit'])
        with patch.object(Kit, '_pk_activity_can_act', return_value=False):
            _text, tree = self._get('/my/app/activities/%s' % self.act_coach_created.id)
            self.assertFalse(tree.xpath(card + '//button[@data-pk-action="activity.done"]'))
            self.assertFalse(tree.xpath(card + '[@data-pk-edit-card]'))
            _text, tree = self._get('/my/player?player_id=%s&tab=activities' % self.player.id)
            self.assertTrue(self._row_ids(tree))
            self.assertFalse(tree.xpath('//article[@data-pk-activity]//*[@data-pk-action="activity.done"]'))
        _text, tree = self._get('/my/player?player_id=%s&tab=activities' % self.player.id)
        self.assertTrue(tree.xpath(
            '//article[@data-pk-activity="%s"]//*[@data-pk-action="activity.done"]'
            % self.act_coach_assigned.id))

    # -- UC-P6 -----------------------------------------------------------
    def test_migration_domain_matches_xml_and_rewrites(self):
        # Task 1810: the coach domain now joins on user.id; the current
        # migration carrying it is 19.0.2.7.0 (19.0.1.59.0 set the older,
        # list-based form and is superseded on any database it ran on).
        rule = self.env.ref(migration.RULE_XMLID)
        domain = migration_1813.RULES[migration.RULE_XMLID][0]
        self.assertEqual(migration._normalized(rule.domain_force),
                         migration._normalized(domain))
        old = "[('res_model', '=', 'sports.team')]"
        rule.write({'domain_force': old, 'perm_write': True})
        migration_1813.migrate(self.env.cr, '19.0.2.6.1')
        rule.invalidate_recordset()
        self.assertEqual(migration._normalized(rule.domain_force),
                         migration._normalized(domain))
        self.assertFalse(rule.perm_write)
        self.assertTrue(rule.perm_read)

    # -- UC-P7 -----------------------------------------------------------
    def test_digest_coach_verify_count(self):
        verify = self.env['mail.activity'].create({
            'res_model_id': self.env['ir.model']._get('sports.patient').id,
            'res_id': self.player.id, 'injury_id': self.injury.id,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
            'summary': 'Verify injury (synthetic)', 'user_id': self.tp.id,
        })
        domain = self.injury._verify_activity_domain()
        total = self.env['mail.activity'].search_count(domain)
        self.assertGreaterEqual(total, 1)
        self.assertEqual(self.tp._digest_pending_verify_count(self.team_a, 'tp'), total)
        self.assertEqual(self.coach._digest_pending_verify_count(self.team_a, 'coach'), 0)
        verify.user_id = self.coach
        self.assertEqual(self.coach._digest_pending_verify_count(self.team_a, 'coach'), 1)


@tagged('post_install', '-at_install')
class TestActivityPermissions1589Tour(ActivityPermissionsCommon):
    """UC-P8 (static/tests/tours/sc_app_activity_permissions_tours.js)."""
    browser_size = '390x844'

    def test_coach_completes_own_tour(self):
        self._switch(True)
        self.start_tour('/my/player?player_id=%s&tab=activities' % self.player.id,
                        'sc_1589_coach_own_activities', login='pc.coach@example.com')
        self.assertFalse(self._open(self.act_coach_assigned))
        self.assertTrue(self._open(self.act_coach_created))
        self.assertTrue(self._open(self.act_player))
