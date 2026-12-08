# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1804 — the clinic's to-dos on bemade_portal_kit_activities.
Synthetic fixtures only (invented names and summaries).

Acceptance criteria:

* UC-K1 The kit's domain hook (``_pk_activity_domain``) is « My to-dos »
  exactly as before, for a coach, a portal team therapist, an internal
  therapist and an unrelated user — request-free (no ``http.request``).
* UC-K2 The card gate (``pk_activity_get``) is the old open/act rule: a team
  therapist opens a colleague's to-do on a team player, a coach never opens
  another's, an out-of-scope therapist gets nothing. Task 1807: through the
  kit's ``_pk_activity_view_domain`` hook — the clinic overrides neither
  ``pk_activity_get`` nor ``_pk_activities_on_for`` (its app is registered
  ``'standalone': True``: the to-dos are on with the kit's switch off).
* UC-K3 A portal assignee gets ONE e-mail: the kit's, its « Open the to-do »
  button to ``/my/app/activities/<id>``; no Odoo notice besides.
* UC-K4 The badge (the kit's count, the clock's and the app icon's) =
  overdue + today; upcoming ones don't count.
* UC-K5 The old URLs redirect: ``/my/activities`` (``tab=planned`` →
  ``upcoming``), ``/my/activity/<id>`` and its ``/edit`` to the kit's card,
  ``/my/activity/create`` to the kit's form; the overdue-only count route
  is gone.
* UC-K6 The kit's pages in the clinic: the list is the clinic's « Activities »
  tab (one nav entry), the clock opens it (« back » to the page it was tapped
  on), a card opens the details popout, the card page lists the to-do's files
  and takes a new one (upload gated like the download). Task 1807: the kit's
  files (``/my/app/attachment/mail.activity/...``), one block.
* UC-K8 (task 1807) The card's linked records: the player, then the injury
  the to-do is about (``_pk_activity_record_links``), the injury only when
  the viewer may open it; a record the viewer may not open is plain text.
* UC-K7 The kit's create form takes a to-do on a team player (the clinic's
  ``_pk_activity_create_on``) and refuses another team's.
"""
from datetime import timedelta

from odoo import Command, fields
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from odoo.addons.bemade_sports_clinic.models.sc_app_nav import SC_APP
from odoo.addons.bemade_sports_clinic.tests.test_app_shell_switch_1538 import AppShellCommon


@tagged('post_install', '-at_install')
class TestKitActivities1804(AppShellCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.enabled', 'True')
        portal = env.ref('base.group_portal').id
        tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
        internal_tp_g = env.ref('bemade_sports_clinic.group_sports_clinic_treatment_professional').id
        new_user = env['res.users'].with_context(no_reset_password=True).create
        cls.tp_b = new_user({
            'name': 'KA TP B', 'login': 'ka.tpb@example.com', 'password': 'ka-tpb',
            'group_ids': [Command.set([portal, tp_g])],
        })
        env['sports.team.staff'].create({
            'team_id': cls.team_b.id, 'partner_id': cls.tp_b.partner_id.id, 'role': 'therapist'})
        cls.itp = new_user({
            'name': 'KA Internal TP', 'login': 'ka.itp@example.com', 'password': 'ka-itp',
            'group_ids': [Command.set([env.ref('base.group_user').id, internal_tp_g])],
        })
        env['sports.team.staff'].create({
            'team_id': cls.team_a.id, 'partner_id': cls.itp.partner_id.id, 'role': 'therapist'})
        cls.todo = env.ref('mail.mail_activity_data_todo')
        cls.today = fields.Date.context_today(cls.tp)

        def act(model, record, summary, user, delta=0, by=None):
            Activity = env['mail.activity']
            if by:
                Activity = Activity.with_user(by).sudo()
            return Activity.create({
                'res_model_id': env['ir.model']._get_id(model), 'res_id': record.id,
                'activity_type_id': cls.todo.id, 'summary': summary, 'user_id': user.id,
                'date_deadline': cls.today + timedelta(days=delta),
            })
        cls.act = staticmethod(act)
        # The fixture's TP to-dos (today): act_player / act_injury / act_team /
        # act_event. More:
        cls.tp_overdue = act('sports.patient', cls.player, 'KA overdue', cls.tp, -3)
        cls.tp_upcoming = act('sports.patient', cls.player, 'KA upcoming', cls.tp, 5)
        cls.tp_out = act('sports.patient', cls.player_b, 'KA other team', cls.tp, -1)
        cls.coach_own = act('sports.team', cls.team_a, 'KA coach own', cls.coach, -1)
        cls.coach_created = act('sports.patient', cls.player, 'KA coach created', cls.itp, 1, by=cls.coach)
        cls.itp_own = act('sports.event', cls.event, 'KA itp event', cls.itp, 0)
        cls.tp_b_own = act('sports.patient', cls.player_b, 'KA tpb own', cls.tp_b, 0)

    def _kit(self, user):
        return self.env['portal.kit'].with_user(user)

    def _mine(self, user):
        kit = self._kit(user)
        return self.env['mail.activity'].sudo().search(kit._pk_activity_domain(user))

    # -- UC-K1 -------------------------------------------------------------
    def test_domain_hook_equals_my_activities(self):
        tp_today = self.act_player | self.act_injury | self.act_team | self.act_event
        self.assertEqual(self._mine(self.tp), tp_today | self.tp_overdue | self.tp_upcoming,
                         "therapist: assigned to them in their scope (not the other team's)")
        self.assertEqual(self._mine(self.coach), self.coach_own, "coach: their own, in scope")
        self.assertEqual(self._mine(self.itp), self.coach_created | self.itp_own, "internal therapist")
        self.assertEqual(self._mine(self.plain), self.env['mail.activity'], "unrelated user: nothing")
        self.assertEqual(self._mine(self.tp_b), self.tp_b_own)

    def test_office_user_keeps_the_kit_defaults(self):
        # An internal user without a clinic role is in no app: the kit's
        # defaults (their own to-dos), never the clinic's team scope.
        office = self.env['res.users'].with_context(no_reset_password=True).create({
            'name': 'KA Office', 'login': 'ka.office@example.com',
            'group_ids': [Command.set([self.env.ref('base.group_user').id])]})
        kit = self.env['portal.kit'].with_user(office)
        self.assertFalse(kit._sc_is_app_for(office))
        self.assertEqual(kit._pk_activity_domain(office), [('user_id', '=', office.id)])
        self.assertFalse(kit._pk_activities_on_for(office))

    def test_domain_hook_needs_no_request(self):
        from odoo import http
        self.assertFalse(http.request)
        kit = self.env['portal.kit']
        for user in (self.tp, self.coach, self.itp, self.plain):
            kit.with_user(user)._pk_activity_domain(user)
            kit.with_user(user)._pk_activity_can_act(self.act_player)
            kit.with_user(user)._pk_activity_assignable_users(self.act_player)
            kit.with_user(user)._pk_activity_record_link(self.act_player)

    # -- UC-K2 -------------------------------------------------------------
    def test_no_clinic_override_of_the_kit_accessors(self):
        """Task 1807: the kit's hooks replace the clinic's overrides."""
        for name in ('pk_activity_get', '_pk_activities_on_for'):
            owners = [cls.__module__ for cls in type(self.env['portal.kit']).__mro__ if name in vars(cls)]
            self.assertTrue(owners, name)
            self.assertFalse([m for m in owners if m.startswith('odoo.addons.bemade_sports_clinic')],
                             (name, owners))

    def test_standalone_app_has_todos_without_the_switch(self):
        self.env['ir.config_parameter'].sudo().set_param('bemade_portal_kit.enabled', False)
        kit = self.env['portal.kit']
        self.assertTrue(kit._pk_apps()[SC_APP].get('standalone'))
        for user in (self.tp, self.coach, self.itp):
            self.assertTrue(kit.with_user(user)._pk_activities_on_for(user), user.login)
        self.assertFalse(kit.with_user(self.plain)._pk_activities_on_for(self.plain))
        self.assertTrue(self._kit(self.tp).pk_activity_get(self.coach_created.id, self.tp))

    def test_card_gate_is_the_act_rule(self):
        get = lambda user, act: self._kit(user).pk_activity_get(act.id, user)  # noqa: E731
        self.assertTrue(get(self.tp, self.coach_created), "a team therapist opens a colleague's")
        self.assertFalse(get(self.tp, self.tp_b_own), "another team's: nothing")
        self.assertTrue(get(self.tp, self.tp_out), "the assignee always opens their own")
        self.assertTrue(get(self.coach, self.coach_created), "the coach created it")
        self.assertFalse(get(self.coach, self.act_player), "a coach never opens another's")
        self.assertFalse(get(self.plain, self.act_player))
        self.assertTrue(self._kit(self.coach)._pk_activity_can_act(self.coach_own))
        self.assertFalse(self._kit(self.coach)._pk_activity_can_act(self.act_team))
        self.assertTrue(self._kit(self.tp)._pk_activity_can_act(self.coach_created))
        self.assertFalse(self._kit(self.tp_b)._pk_activity_can_act(self.act_player))

    def test_assignable_users_per_actor(self):
        users = self._kit(self.tp)._pk_activity_assignable_users(self.env['mail.activity'])
        self.assertTrue({self.tp, self.coach, self.tp_b, self.itp} <= set(users))
        coach_users = self._kit(self.coach)._pk_activity_assignable_users(self.env['mail.activity'])
        self.assertIn(self.tp, coach_users)
        self.assertNotIn(self.tp_b, coach_users, "a coach assigns to their teams' staff only")

    # -- UC-K3 -------------------------------------------------------------
    def test_portal_assignee_gets_one_kit_mail(self):
        last = self.env['mail.message'].sudo().search([], order='id desc', limit=1).id
        activity = self.act('sports.patient', self.player, 'KA assigned by mail', self.tp, 2, by=self.coach)
        mails = self.env['mail.mail'].sudo().search([('recipient_ids', 'in', self.tp.partner_id.ids)])
        kit_mails = mails.filtered(lambda m: '/my/app/activities/%s' % activity.id in (m.body_html or ''))
        self.assertEqual(len(kit_mails), 1)
        self.assertIn('Open the to-do', kit_mails.body_html)
        notices = self.env['mail.message'].sudo().search([
            ('message_type', '=', 'user_notification'), ('partner_ids', 'in', self.tp.partner_id.ids),
            ('id', '>', last)])
        self.assertFalse(notices, "no second (Odoo) notice")

    def test_internal_assignee_keeps_odoo_mail(self):
        activity = self.act('sports.patient', self.player, 'KA internal', self.itp, 2, by=self.tp)
        kit_mails = self.env['mail.mail'].sudo().search([
            ('recipient_ids', 'in', self.itp.partner_id.ids),
            ('body_html', 'ilike', '/my/app/activities/%s' % activity.id)])
        self.assertFalse(kit_mails)

    # -- UC-K4 -------------------------------------------------------------
    def test_badge_is_overdue_plus_today(self):
        kit = self._kit(self.tp)
        # today: act_player/injury/team/event; overdue: tp_overdue; not: upcoming
        self.assertEqual(kit.pk_activity_count(self.tp), 5)
        self.assertEqual(self._kit(self.coach).pk_activity_count(self.coach), 1)
        self._login_tp()
        resp = self.url_open('/my/app/activities/count')
        self.assertEqual(resp.json(), {'count': 5})
        _text, tree = self._get('/my/teams')
        badge = tree.xpath('//*[@data-sc-activity-clock-bar]//*[@data-pk-live-count-url]/@data-pk-live-count-url')
        self.assertEqual(badge, ['/my/app/activities/count'])

    # -- UC-K5 -------------------------------------------------------------
    def test_old_urls_redirect(self):
        self._login_tp()
        cases = {
            '/my/activities': '/my/app/activities',
            '/my/activities?tab=planned': '/my/app/activities?tab=upcoming',
            '/my/activities?sc_clock=1&sc_from=%2Fmy%2Fteams': '/my/app/activities?sc_clock=1&sc_from=%2Fmy%2Fteams',
            '/my/activity/%s' % self.act_player.id: '/my/app/activities/%s' % self.act_player.id,
            '/my/activity/%s/edit' % self.act_player.id: '/my/app/activities/%s' % self.act_player.id,
            '/my/activity/create?model=sports.patient&res_id=%s' % self.player.id:
                '/my/app/activities/new?model=sports.patient&res_id=%s' % self.player.id,
            '/my/activities?model=sports.team&res_id=%s' % self.team_a.id:
                '/my/team?team_id=%s&tab=activities' % self.team_a.id,
        }
        for old, new in cases.items():
            resp = self.url_open(old, allow_redirects=False)
            self.assertIn(resp.status_code, (301, 303), old)
            self.assertTrue(resp.headers['Location'].endswith(new), '%s -> %s' % (old, resp.headers['Location']))
        with mute_logger('odoo.http'):
            self.assertEqual(self.url_open('/my/activities/overdue/count').status_code, 404)

    # -- UC-K6 -------------------------------------------------------------
    def test_list_is_the_clinic_tab(self):
        self._login_tp()
        _text, tree = self._get('/my/app/activities')
        self.assertEqual(self._nav_keys(tree, 'o_pk_tabs'),
                         ['teams', 'players', 'notepad', 'pk_activities', 'more'])
        ids = {int(i) for i in tree.xpath('//article[@data-pk-activity]/@data-pk-activity')}
        self.assertEqual(ids, set((self.act_player | self.act_injury | self.act_team | self.act_event
                                   | self.tp_overdue | self.tp_upcoming).ids))
        popout = tree.xpath('//article[@data-pk-activity="%s"]//a[@data-sc-activity-popout]/@data-pk-sheet-url'
                            % self.act_player.id)
        self.assertEqual(popout, ['/my/activity/%s/popout' % self.act_player.id])
        self.assertTrue(tree.xpath('//*[@id="sc_activity_detail_sheet"]'))

    def test_clock_opens_overdue_and_keeps_the_way_back(self):
        self._login_tp()
        _text, tree = self._get('/my/teams')
        href = tree.xpath('//a[@data-sc-activity-clock-bar]/@href')[0]
        self.assertTrue(href.startswith('/my/app/activities?sc_clock=1&sc_from='), href)
        _text, tree = self._get(href)
        self.assertEqual(tree.xpath('//nav[@data-pk-tabs]//a[@aria-selected="true"]/@data-pk-tab'), ['overdue'])
        tabs = tree.xpath('//nav[@data-pk-tabs]//a/@href')
        self.assertTrue(all('sc_from=%2Fmy%2Fteams' in tab for tab in tabs), tabs)
        back = tree.xpath('//*[@data-pk-back]/@href') or tree.xpath('//a[contains(@class, "o_pk_back")]/@href')
        self.assertIn('/my/teams', back)

    def test_record_tabs_render_kit_cards(self):
        self._login_tp()
        _text, tree = self._get('/my/player?player_id=%s&tab=activities' % self.player.id)
        ids = {int(i) for i in tree.xpath('//section[@data-pk-tab-panel="activities"]//article/@data-pk-activity')}
        self.assertIn(self.coach_created.id, ids)
        self.assertIn(self.act_player.id, ids)
        self.assertTrue(tree.xpath('//form[@data-pk-activity-form="done"]'))
        _text, tree = self._get('/my/event/activities?event_id=%s' % self.event.id)
        ids = {int(i) for i in tree.xpath('//article/@data-pk-activity')}
        self.assertEqual(ids, set((self.act_event | self.itp_own).ids))

    def test_card_page_attachments_upload_and_download(self):
        """Task 1807: the kit's files block (one), upload / download gated by
        the to-do's open / act rule."""
        self._login_tp()
        text, tree = self._get('/my/app/activities/%s' % self.coach_created.id)
        base = '/my/app/attachment/mail.activity/%s' % self.coach_created.id
        self.assertEqual(len(tree.xpath('//section[@data-pk-attachments]')), 1)
        self.assertTrue(tree.xpath('//form[@action="%s/upload"]' % base))
        self.assertFalse(tree.xpath('//form[contains(@action, "/my/activity/")]'))
        resp = self.url_open('%s/upload' % base,
                             data={'csrf_token': self._csrf()},
                             files={'attachment': ('ka-note.txt', b'synthetic file 1804', 'text/plain')},
                             allow_redirects=False)
        self.assertEqual(resp.status_code, 303)
        attachment = self.env['ir.attachment'].sudo().search([
            ('res_model', '=', 'mail.activity'), ('res_id', '=', self.coach_created.id)])
        self.assertEqual(attachment.name, 'ka-note.txt')
        _text, tree = self._get('/my/app/activities/%s' % self.coach_created.id)
        link = '%s/%s' % (base, attachment.id)
        self.assertTrue(tree.xpath('//a[@href="%s"]' % link))
        self.assertEqual(self.url_open(link).content, b'synthetic file 1804')
        # The old download URL (notifications, bookmarks) still downloads.
        self.assertEqual(self.url_open('/my/activity/%s/attachment/%s' % (
            self.coach_created.id, attachment.id)).content, b'synthetic file 1804')
        # Another team's therapist: no upload, no download.
        self.authenticate('ka.tpb@example.com', 'ka-tpb')
        with mute_logger('odoo.http'):
            resp = self.url_open('%s/upload' % base,
                                 data={'csrf_token': self._csrf()},
                                 files={'attachment': ('x.txt', b'x', 'text/plain')}, allow_redirects=False)
            self.assertEqual(resp.status_code, 404)
            self.assertEqual(self.url_open(link).status_code, 404)

    # -- UC-K8 -------------------------------------------------------------
    def test_card_links_player_and_injury(self):
        kit = self._kit(self.tp)
        links = kit._pk_activity_record_links(self.act_injury)
        self.assertEqual([(link['model'], link['url']) for link in links], [
            ('sports.patient', '/my/player?player_id=%s' % self.player.id),
            ('sports.patient.injury', '/my/player?player_id=%s&tab=injuries&injury=%s#injury-%s' % (
                self.player.id, self.injury.id, self.injury.id)),
        ])
        self.assertEqual(links[1]['label'], 'Sprain')
        # A to-do without injury: the record alone.
        self.assertEqual(len(kit._pk_activity_record_links(self.act_player)), 1)
        # The card page shows both.
        self._login_tp()
        _text, tree = self._get('/my/app/activities/%s' % self.act_injury.id)
        models = tree.xpath('//dd[@data-pk-activity-link]//*[@data-pk-row-link]/@data-pk-row-link')
        self.assertEqual(models, ['sports.patient', 'sports.patient.injury'])

    def test_card_links_plain_text_when_not_openable(self):
        # Another team's therapist assigned a to-do on a player they do not
        # staff: the player is plain text (the to-do's res_name), the injury
        # (medical data) not named at all.
        self.act_injury.sudo().user_id = self.tp_b
        links = self._kit(self.tp_b)._pk_activity_record_links(self.act_injury)
        self.assertEqual(len(links), 1, links)
        self.assertFalse(links[0]['url'])
        self.assertEqual(links[0]['model'], 'sports.patient')

    # -- UC-K7 -------------------------------------------------------------
    def test_create_on_team_player_only(self):
        kit = self._kit(self.tp)
        self.assertEqual(kit._pk_activity_create_on(self.tp, 'sports.patient', self.player.id), self.player)
        self.assertFalse(kit._pk_activity_create_on(self.tp, 'sports.patient', self.player_b.id))
        self.assertFalse(kit._pk_activity_create_on(self.tp, 'sports.patient.injury', self.injury.id))
        self.assertEqual(kit._pk_activity_create_on(self.tp, None, None), self.tp.partner_id)
        self._login_tp()
        resp = self.url_open('/my/app/activities/create', data={
            'csrf_token': self._csrf(), 'summary': 'KA from the form', 'model': 'sports.patient',
            'res_id': self.player.id, 'user_id': self.coach.id,
            'date_deadline': fields.Date.to_string(self.today)}, allow_redirects=False)
        self.assertEqual(resp.status_code, 303)
        created = self.env['mail.activity'].search([('summary', '=', 'KA from the form')])
        self.assertEqual((created.res_model, created.res_id, created.user_id), ('sports.patient', self.player.id, self.coach))
