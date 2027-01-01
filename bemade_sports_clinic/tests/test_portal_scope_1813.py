"""Task 1813 — portal partner, message and attachment access scoped to the
user's teams (+ the hidden-injury document check). Synthetic fixtures only.

Acceptance criteria:

* UC-1 A portal coach / therapist READS only: their own partner, the players,
  staff and organization of the teams they staff, every venue, and the
  organization of an event they cover. Never another team's players or staff,
  nor an unrelated customer / supplier / company.
* UC-2 They WRITE only their own partner and their teams' players' partners
  (contact fields); never a staff member, an organization, a venue or an
  out-of-scope partner. They never CREATE a partner (a player is still
  created, its partner through sudo).
* UC-3 A portal therapist reads / posts messages and reads attachments on the
  players, injuries, teams and events of their teams; another team's are
  refused (record rule + core document checks).
* UC-4 ``/my/patient/document/download``: a document of an injury hidden from
  coaches is a 404 for a coach and for « other » staff; a therapist gets it.
* UC-5 Over JSON-RPC (``/web/dataset/call_kw``) a coach / therapist counts a
  team-sized number of partners, not the whole address book.
* UC-6 The noupdate-safe migration (migrations/19.0.2.7.0) carries the same
  domains and permissions as the XML rules, and rewrites the old
  ``[(1, '=', 1)]`` partner rules.
"""
import base64
import importlib.util
import json
import os
from datetime import datetime, timedelta

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from .portal_cov_common import PortalCovCommon


def _load_migration():
    path = os.path.join(os.path.dirname(os.path.dirname(__file__)),
                        'migrations', '19.0.2.7.0', 'post-migrate.py')
    spec = importlib.util.spec_from_file_location('bsc_migration_19_0_2_7_0', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


migration = _load_migration()


class PortalScopeCommon(PortalCovCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        portal = env.ref('base.group_portal').id
        tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
        new_user = env['res.users'].with_context(no_reset_password=True).create

        # Another team's therapist (team B, which our coach / TP do not staff).
        cls.tp_b = new_user({
            'name': 'PS TP B', 'login': 'ps.tpb@example.com', 'password': 'ps-tpb',
            'group_ids': [Command.set([portal, tp_g])],
        })
        env['sports.team.staff'].create({
            'team_id': cls.team_b.id, 'partner_id': cls.tp_b.partner_id.id, 'role': 'therapist',
        })
        # « Other » staff of team A: a plain portal user with an « other » row.
        cls.other = new_user({
            'name': 'PS Other', 'login': 'ps.other@example.com', 'password': 'ps-other',
            'group_ids': [Command.set([portal])],
        })
        env['sports.team.staff'].create({
            'team_id': cls.team_a.id, 'partner_id': cls.other.partner_id.id, 'role': 'other',
        })

        # Team B gets its own organization; team C (nobody of ours staffs it)
        # has an event our therapist covers.
        cls.org_b = env['res.partner'].create({'name': 'PS Org B', 'is_company': True})
        cls.team_b.parent_id = cls.org_b
        cls.org_c = env['res.partner'].create({'name': 'PS Org C', 'is_company': True})
        cls.team_c = env['sports.team'].create({'name': 'PS Team C', 'parent_id': cls.org_c.id})

        cls.customer = env['res.partner'].create({'name': 'PS Customer', 'email': 'cust@example.com'})
        cls.supplier_co = env['res.partner'].create({'name': 'PS Supplier Inc', 'is_company': True})
        cls.venue = env['res.partner'].create({'name': 'PS Arena', 'is_venue': True})

        start = datetime(2026, 3, 3, 18, 0)
        cls.event_b = env['sports.event'].create({
            'name': 'PS Event B', 'event_type': 'game',
            'team_ids': [Command.set([cls.team_b.id])],
            'date_start': start, 'date_end': start + timedelta(hours=2),
            'state': 'confirmed',
        })
        cls.event_c = env['sports.event'].create({
            'name': 'PS Event C', 'event_type': 'game',
            'team_ids': [Command.set([cls.team_c.id])],
            'date_start': start, 'date_end': start + timedelta(hours=2),
            'state': 'confirmed',
        })
        # Coverage only (no staff row on team C): the event's organization is
        # what the TP must read, nothing else of team C.
        env.cr.execute(
            "INSERT INTO sports_event_staff_rel (event_id, user_id) VALUES (%s, %s)",
            (cls.event_c.id, cls.tp.id))
        cls.event_c.invalidate_recordset()
        env['res.partner'].invalidate_model()

        cls.injury_b = env['sports.patient.injury'].create({
            'patient_id': cls.player_b.id, 'diagnosis': 'Strain',
        })

    def _partners_in_scope(self):
        return (self.coach.partner_id | self.tp.partner_id | self.other.partner_id
                | self.player.partner_id | self.org | self.venue)

    def _partners_out_of_scope(self):
        return (self.player_b.partner_id | self.tp_b.partner_id | self.org_b
                | self.customer | self.supplier_co)


@tagged('post_install', '-at_install', 'bsc_1813')
class TestPortalPartnerScope1813(PortalScopeCommon):

    # -- UC-1 ----------------------------------------------------------------
    def test_uc1_read_scope(self):
        inside = self._partners_in_scope()
        outside = self._partners_out_of_scope()
        for user in (self.coach, self.tp):
            Partner = self.env['res.partner'].with_user(user)
            found = Partner.search([('id', 'in', (inside | outside).ids)])
            self.assertEqual(found, inside.with_user(user),
                             f"{user.login}: exactly the team-scoped partners")
            self.assertTrue(Partner.browse(inside.ids).read(['name']))
            for partner in outside:
                with self.subTest(user=user.login, partner=partner.name), \
                        mute_logger('odoo.addons.base.models.ir_rule'), \
                        self.assertRaises(AccessError):
                    Partner.browse(partner.id).read(['name'])

    def test_uc1_team_b_organization(self):
        """The organization of a team the user does not staff is hidden."""
        for user in (self.coach, self.tp):
            self.assertFalse(self.env['res.partner'].with_user(user).search(
                [('id', '=', self.org_b.id)]))

    def test_uc1_covered_event_organization(self):
        """The TP covers event C: its organization is readable; the coach,
        who does not cover it, does not see it."""
        self.assertTrue(self.env['res.partner'].with_user(self.tp).search(
            [('id', '=', self.org_c.id)]))
        self.assertFalse(self.env['res.partner'].with_user(self.coach).search(
            [('id', '=', self.org_c.id)]))

    def test_uc1_plain_portal_user(self):
        """A plain portal user (no clinic group) keeps the core rule only."""
        Partner = self.env['res.partner'].with_user(self.plain)
        self.assertFalse(Partner.search([('id', 'in', self._partners_in_scope().ids),
                                         ('id', '!=', self.plain.partner_id.id)]))

    # -- UC-2 ----------------------------------------------------------------
    def test_uc2_write_players_only(self):
        for user in (self.coach, self.tp):
            Partner = self.env['res.partner'].with_user(user)
            Partner.browse(self.player.partner_id.id).write({'email': f'{user.id}@example.com'})
            self.assertEqual(self.player.partner_id.email, f'{user.id}@example.com')
            for partner in (self.org | self.venue | self.tp_b.partner_id | self.customer
                            | self.player_b.partner_id | (self.tp | self.coach).partner_id
                            - user.partner_id):
                with self.subTest(user=user.login, partner=partner.name), \
                        mute_logger('odoo.addons.base.models.ir_rule'), \
                        self.assertRaises(AccessError):
                    Partner.browse(partner.id).write({'email': 'x@example.com'})

    def test_uc2_no_partner_create(self):
        for user in (self.coach, self.tp):
            with self.subTest(user=user.login), \
                    mute_logger('odoo.addons.base.models.ir_model'), \
                    self.assertRaises(AccessError):
                self.env['res.partner'].with_user(user).create({'name': 'PS New'})

    def test_uc2_player_create_still_works(self):
        """The portal's player creation (sudo helper) still creates the
        player and its partner, for a therapist and a coach."""
        for user, first in ((self.tp, 'Nova'), (self.coach, 'Orla')):
            with self.subTest(user=user.login):
                player = self.env['sports.patient'].with_user(user).create_portal_patient({
                    'first_name': first, 'last_name': 'Tester',
                    'team_ids': [Command.set([self.team_a.id])],
                })
                self.assertEqual(player.sudo().partner_id.name, f'{first} Tester')

    # -- UC-3 ----------------------------------------------------------------
    def _post(self, record):
        return record.sudo().message_post(
            body='PS note', message_type='comment', subtype_xmlid='mail.mt_comment')

    def test_uc3_messages(self):
        inside = [self.player, self.injury, self.team_a, self.event]
        outside = [self.player_b, self.injury_b, self.team_b, self.event_b]
        msgs_in = self.env['mail.message'].concat(*(self._post(r) for r in inside))
        msgs_out = self.env['mail.message'].concat(*(self._post(r) for r in outside))
        Message = self.env['mail.message'].with_user(self.tp)
        found = Message.search([('id', 'in', (msgs_in | msgs_out).ids)])
        self.assertEqual(set(found.ids), set(msgs_in.ids))
        self.assertTrue(Message.browse(msgs_in.ids).read(['body']))
        for msg in msgs_out:
            with self.subTest(model=msg.model), \
                    mute_logger('odoo.addons.base.models.ir_rule'), \
                    self.assertRaises(AccessError):
                Message.browse(msg.id).read(['body'])

    def test_uc3_event_message_outside_team(self):
        """A therapist may open any event, but the messages of an event of a
        team they do not staff (and do not cover) stay hidden (task 1813)."""
        msg = self._post(self.event_b)
        self.assertFalse(self.env['mail.message'].with_user(self.tp).search(
            [('id', '=', msg.id)]))

    def test_uc3_post(self):
        for record in (self.player, self.team_a):
            msg = record.with_user(self.tp).message_post(
                body='TP post', message_type='comment', subtype_xmlid='mail.mt_comment')
            self.assertTrue(msg)
        for record in (self.player_b, self.team_b):
            with self.subTest(model=record._name), \
                    mute_logger('odoo.addons.base.models.ir_rule', 'odoo.addons.base.models.ir_model'), \
                    self.assertRaises(AccessError):
                record.with_user(self.tp).message_post(
                    body='TP post', message_type='comment', subtype_xmlid='mail.mt_comment')

    def test_uc3_attachments(self):
        Att = self.env['ir.attachment']

        def _att(record):
            return Att.create({'name': 'ps.txt', 'datas': base64.b64encode(b'ps'),
                               'res_model': record._name, 'res_id': record.id})
        att_in = _att(self.player) | _att(self.team_a) | _att(self.act_player)
        act_b = self.env['mail.activity'].create({
            'res_model_id': self.env['ir.model']._get('sports.patient').id,
            'res_id': self.player_b.id, 'summary': 'B task', 'user_id': self.tp_b.id,
            'activity_type_id': self.env.ref('mail.mail_activity_data_todo').id,
        })
        att_out = _att(self.player_b) | _att(self.team_b) | _att(act_b)
        found = Att.with_user(self.tp).search([('id', 'in', (att_in | att_out).ids)])
        self.assertEqual(set(found.ids), set(att_in.ids))
        for att in att_out:
            with self.subTest(model=att.res_model), \
                    mute_logger('odoo.addons.base.models.ir_rule'), \
                    self.assertRaises(AccessError):
                Att.with_user(self.tp).browse(att.id).read(['name'])

    def test_uc3_scope_fields_compute(self):
        """The scope helpers read back the related record's teams / users."""
        self.assertEqual(self.act_player.sc_team_ids, self.team_a)
        self.assertEqual(self.act_event.sc_team_ids, self.team_a)
        self.assertEqual(self.act_event.sc_direct_user_ids, self.tp)


@tagged('post_install', '-at_install', 'bsc_1813')
class TestPortalScopeHttp1813(PortalScopeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.injury_hidden = cls.env['sports.patient.injury'].create({
            'patient_id': cls.player.id, 'diagnosis': 'Private', 'hidden_from_coaches': True,
        })
        cls.doc_hidden = cls.env['sports.injury.document'].create({
            'name': 'PS hidden doc', 'patient_id': cls.player.id,
            'injury_id': cls.injury_hidden.id,
            'file_content': base64.b64encode(b'hidden'), 'file_name': 'hidden.txt',
        })
        cls.doc_open = cls.env['sports.injury.document'].create({
            'name': 'PS open doc', 'patient_id': cls.player.id,
            'injury_id': cls.injury.id,
            'file_content': base64.b64encode(b'open'), 'file_name': 'open.txt',
        })

    # -- UC-4 ----------------------------------------------------------------
    def test_uc4_hidden_document_download(self):
        url = f'/my/patient/document/download/{self.doc_hidden.id}'
        for login, password in (('pc.coach@example.com', 'pc-coach'),
                                ('ps.other@example.com', 'ps-other')):
            with self.subTest(login=login):
                self.authenticate(login, password)
                self.assertEqual(self.url_open(url).status_code, 404)
        self._login_tp()
        resp = self.url_open(url)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.content, b'hidden')

    def test_uc4_open_document_download_coach(self):
        """A document of a visible injury still downloads for the coach."""
        self._login_coach()
        resp = self.url_open(f'/my/patient/document/download/{self.doc_open.id}')
        self.assertEqual(resp.status_code, 200)

    # -- UC-5 ----------------------------------------------------------------
    def _rpc(self, model, method, *args, **kwargs):
        resp = self.url_open(
            f'/web/dataset/call_kw/{model}/{method}',
            data=json.dumps({'jsonrpc': '2.0', 'method': 'call', 'params': {
                'model': model, 'method': method, 'args': list(args), 'kwargs': kwargs}}),
            headers={'Content-Type': 'application/json'},
        )
        return resp.json()

    def test_uc5_jsonrpc_partner_probe(self):
        inside = self._partners_in_scope()
        outside = self._partners_out_of_scope()
        total = self.env['res.partner'].search_count([])
        for login, password, user in (('pc.coach@example.com', 'pc-coach', self.coach),
                                      ('pc.tp@example.com', 'pc-tp', self.tp)):
            with self.subTest(login=login):
                self.authenticate(login, password)
                count = self._rpc('res.partner', 'search_count', [])['result']
                self.assertLess(count, total)
                ids = self._rpc('res.partner', 'search', [('id', 'in', (inside | outside).ids)])['result']
                self.assertEqual(set(ids), set(inside.ids))
                with mute_logger('odoo.http', 'odoo.addons.base.models.ir_rule'):
                    res = self._rpc('res.partner', 'write', [self.customer.id], {'name': 'Hacked'})
                self.assertIn('error', res)
                with mute_logger('odoo.http', 'odoo.addons.base.models.ir_model'):
                    res = self._rpc('res.partner', 'create', {'name': 'Hacked'})
                self.assertIn('error', res)
        self.assertEqual(self.customer.name, 'PS Customer')


@tagged('post_install', '-at_install', 'bsc_1813')
class TestPortalScopeMigration1813(PortalScopeCommon):

    # -- UC-6 ----------------------------------------------------------------
    def test_uc6_xml_matches_migration(self):
        for xmlid, (domain, perms) in migration.RULES.items():
            with self.subTest(xmlid=xmlid):
                rule = self.env.ref(xmlid)
                self.assertEqual(migration._normalized(rule.domain_force),
                                 migration._normalized(domain))
                self.assertEqual(tuple(rule[p] for p in migration.PERMS), perms)

    def test_uc6_no_cached_user_lists(self):
        """No clinic rule reads a user.….mapped() / .ids list (#1810)."""
        rules = self.env['ir.rule'].search([]).filtered(
            lambda r: r.get_external_id().get(r.id, '').startswith('bemade_sports_clinic.'))
        for rule in rules:
            with self.subTest(rule=rule.name):
                self.assertNotIn('mapped(', rule.domain_force or '')
                self.assertNotIn('.ids', rule.domain_force or '')

    def test_uc6_migration_rewrites_old_rule(self):
        rule = self.env.ref('bemade_sports_clinic.portal_team_coach_partner_access')
        rule.write({'domain_force': "[(1, '=', 1)]", 'perm_write': True, 'perm_create': True})
        migration.migrate(self.env.cr, '19.0.2.6.1')
        self.assertEqual(migration._normalized(rule.domain_force),
                         migration._normalized(migration.PARTNER_READ))
        self.assertFalse(rule.perm_write)
        self.assertFalse(rule.perm_create)
        self.assertFalse(self.env['res.partner'].with_user(self.coach).search(
            [('id', '=', self.customer.id)]))
