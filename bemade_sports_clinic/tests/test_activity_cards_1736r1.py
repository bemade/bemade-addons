"""Task 1736 review round 1 (owner 2026-11-01) — activity cards edited in
place, their details popout, and the event's « Cancel Event » (not an
archive). Synthetic fixtures only (this repository is public).

Use case: a therapist (or a coach, on their own activities) works through
their activities — /my/activities, a team's or a player's Activities tab,
the dashboard's « À faire » — and changes one where it is listed, like any
other card: the pencil turns the card into its edit view (summary, due
date, assignee, note; saved as they go), the red trash shows while editing
(it asks first), « Done » stays the last action. A tap on the card shows
its details in a popout; the activity page stays for deep links.

Acceptance criteria:

* AC-1 Every activity card (sc_activity_row) of a user who may act on the
  activity (``_activity_act_access``) is an edit card: pencil rightmost in
  its top bar, the trash before it, rendered hidden and edit-only; its edit
  view holds the autosave fields summary, due date, assignee (only where
  the user may reassign — ``activities.reassign`` — with the same choices
  as the detail page: the per-actor assignable users + the current
  assignee) and note, inside an inert ``<template data-pk-lazy-edit>``
  (mounted on the first pencil tap). No activity type field (read-only, as
  on the detail page).
* AC-2 No « Reschedule » / « Reassign » buttons or sheets anywhere in the
  shell (cards, detail page); « Done » is the card's only footer action and
  the detail bar's only action.
* AC-3 A user who may open but not act gets no pencil, no trash, no Done,
  no edit fields.
* AC-4 The inline fields save through /my/app/save (date, assignee, note):
  allowed for an actor, refused for anyone else (403 / 404) and for an
  assignee outside the user's list (400, nothing written).
* AC-5 /my/activities lists an activity in « All » and in its state's tab:
  the field ids stay unique on the page.
* AC-6 A tap on the card opens the details popout: the card's main link
  keeps ``/my/activity/<id>`` (new tab, no JS) and carries
  ``data-pk-sheet-open="sc_activity_detail_sheet"`` +
  ``data-pk-sheet-url="/my/activity/<id>/popout"``; the sheet is on every
  page listing cards (dashboard included).
* AC-7 /my/activity/<id>/popout answers the read-only details (summary,
  type, due date, assignee, related record link, created on / by, note,
  attachments, the state chip), no edit control; 404 for whoever may not
  open the activity.
* AC-8 Deep link: /my/activity/<id> still renders the page (its pencil card
  shows the same details, « Created by » included).
* AC-9 Event hero: « Cancel Event » is a red action button (its reason
  sheet), not an archive icon; « Restore event » is its counterpart.
* AC-10 fr_CA: « Créée par », « Assignée à », the popout's « Tâche »
  (#1804 review: « Tâches » everywhere).

Task 1804: the card is the kit's (pk_activity_card); AC-1 … AC-5 and the
card's French are covered by bemade_portal_kit_activities' suite, the page
of AC-8 is the kit's card page (/my/activity/<id> redirects there).
"""
import json

from lxml import html as lxml_html

from odoo import Command, fields
from odoo.tests import tagged
from odoo.tools.misc import mute_logger

from odoo.addons.bemade_portal_kit.tools import pk_format_date
from odoo.addons.bemade_sports_clinic.tests.test_activity_permissions_1589 import (
    ActivityPermissionsCommon,
)

FIELDS = ('summary', 'date_deadline', 'user_id', 'note')


class ActivityCards1736r1Common(ActivityPermissionsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.act_player.write({'note': '<p>SC1736r1 synthetic note</p>'})

    # -- helpers -----------------------------------------------------------
    @staticmethod
    def _card(tree, activity):
        cards = tree.xpath('//article[@data-pk-activity="%s"]' % activity.id)
        assert cards, 'no card for %s' % activity.id
        return cards[0]

    @staticmethod
    def _props(node):
        return [json.loads(p) for p in node.xpath('.//owl-component/@props')]

    @staticmethod
    def _icons(card):
        group = card.xpath('.//*[@data-pk-card-icons]')[0]
        kinds = []
        for el in group.iter('button', 'a'):
            classes = (el.get('class') or '').split()
            kinds += [k for k in ('o_pk_card_trash', 'o_pk_card_edit') if k in classes]
        return kinds


@tagged('post_install', '-at_install')
class TestActivityCards1736r1(ActivityCards1736r1Common):

    # -- AC-1 / AC-2 -------------------------------------------------------
    # Task 1804: AC-1 … AC-5 (the edit card, its fields, the inline saves,
    # the unique ids) are the kit's card's (bemade_portal_kit_activities'
    # suite); the popout (AC-6 / AC-7) and the deep link stay the clinic's.

    # -- AC-6 / AC-7 -------------------------------------------------------
    def test_popout_link_and_body(self):
        self._switch(True)
        self._login('coach')
        _text, tree = self._get('/my/player?player_id=%s&tab=activities' % self.player.id)
        card = self._card(tree, self.act_coach_created)
        link = card.xpath('.//a[contains(@class, "o_pk_link_row_main")]')[0]
        self.assertEqual(link.get('href'), '/my/app/activities/%s' % self.act_coach_created.id)
        self.assertEqual(link.get('data-pk-sheet-open'), 'sc_activity_detail_sheet')
        self.assertEqual(link.get('data-pk-sheet-url'), '/my/activity/%s/popout' % self.act_coach_created.id)
        self.assertEqual(link.get('aria-haspopup'), 'dialog')
        sheet = tree.xpath('//dialog[@id="sc_activity_detail_sheet"]')
        self.assertEqual(len(sheet), 1)
        # The body.
        attachment = self.env['ir.attachment'].create({
            'name': 'sc1736r1-synthetic.txt', 'raw': b'synthetic',
            'res_model': 'mail.activity', 'res_id': self.act_coach_created.id})
        self.act_coach_created.write({'note': '<p>SC1736r1 coach note</p>'})
        resp = self.url_open('/my/activity/%s/popout' % self.act_coach_created.id)
        self.assertEqual(resp.status_code, 200)
        body = lxml_html.fromstring(resp.text)
        root = body.xpath('//*[@data-pk-section="activity.popout"]')
        self.assertTrue(root)
        text = ' '.join(root[0].text_content().split())
        for expected in ('Coach created task', 'Due Date', 'Assigned To', 'PC TP', 'Created',
                         'Added by', 'PC Coach', 'SC1736r1 coach note', 'sc1736r1-synthetic.txt'):
            self.assertIn(expected, text)
        self.assertTrue(root[0].xpath('.//*[@data-pk-section="activity.related"]//a[@href]'),
                        'the related record link')
        # Task 1807: the kit's file list (download only) and URLs, the dates
        # in the reader's language, « Open the to-do » to the kit's card.
        self.assertTrue(root[0].xpath('.//a[@href="/my/app/attachment/mail.activity/%s/%s"][@download]'
                                      % (self.act_coach_created.id, attachment.id)))
        self.assertEqual(len(root[0].xpath('.//section[@data-pk-attachments]')), 1)
        self.assertIn(pk_format_date(self.env, self.act_coach_created.date_deadline), text)
        self.assertNotIn(str(self.act_coach_created.date_deadline), text)
        self.assertEqual(root[0].xpath('.//a[@data-sc-activity-open]/@href'),
                         ['/my/app/activities/%s' % self.act_coach_created.id])
        self.assertTrue(root[0].xpath('.//*[contains(@class, "o_pk_chip")]'), 'the state chip')
        # Read-only: no control, no in-place refresh keys.
        self.assertFalse(root[0].xpath('.//owl-component | .//button | .//form | .//input'))
        self.assertFalse(root[0].xpath('.//*[@data-pk-fragment or @data-pk-display]'))

    def test_popout_refused(self):
        self._switch(True)
        self._login('coach')
        with mute_logger('odoo.http'):
            self.assertEqual(self.url_open('/my/activity/%s/popout' % self.act_player.id).status_code, 404)
            self._login('tp_b')
            self.assertEqual(self.url_open('/my/activity/%s/popout' % self.act_player.id).status_code, 404)
            self.assertEqual(self.url_open('/my/activity/999999/popout').status_code, 404)

    # -- AC-8 --------------------------------------------------------------
    def test_deep_link_page(self):
        # Task 1804: the old page redirects to the kit's card page.
        self._switch(True)
        self._login('coach')
        _text, tree = self._get('/my/activity/%s' % self.act_coach_created.id)
        card = tree.xpath('//article[@data-pk-activity="%s"]' % self.act_coach_created.id)[0]
        text = ' '.join(card.text_content().split())
        self.assertIn('Created by', text)
        self.assertIn('PC Coach', text)
        self.assertTrue(card.xpath('.//*[@data-pk-fragment="mail.activity:%s:read"]' % self.act_coach_created.id))
        self.assertIn('activity.done', card.xpath('.//button/@data-pk-action'))

    # -- AC-9 --------------------------------------------------------------
    def test_event_cancel_is_its_own_action(self):
        self._switch(True)
        self._login('tp')
        _text, tree = self._get('/my/event/%s' % self.event.id)
        hero = tree.xpath('//section[@data-pk-section="event.hero"]')[0]
        self.assertFalse(hero.xpath('.//*[@data-pk-card-icons]//*[@data-sc-action="event.cancel"]'))
        self.assertFalse(hero.xpath('.//*[contains(@class, "o_pk_card_archive")]'))
        cancel = hero.xpath('.//*[contains(@class, "o_pk_actions_row")]/button[@data-sc-action="event.cancel"]')
        self.assertEqual(len(cancel), 1)
        self.assertIn('o_pk_btn_danger', cancel[0].get('class'))
        self.assertEqual(cancel[0].get('data-pk-sheet-open'), 'sc_event_cancel_sheet')
        self.assertTrue(hero.xpath('.//*[@data-pk-card-icons]//a[contains(@class, "o_pk_card_clock")]'))


@tagged('post_install', '-at_install')
class TestActivityCards1736r1I18n(ActivityCards1736r1Common):
    """AC-10 — website-aware (the project CI installs website)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env['res.lang']._activate_lang('fr_CA')
        env['ir.module.module']._load_module_terms(['bemade_portal_kit', 'bemade_portal_kit_activities', 'bemade_sports_clinic'], ['fr_CA'], overwrite=True)
        if env['ir.module.module']._get('website').state == 'installed':
            fr_lang = env['res.lang']._lang_get('fr_CA')
            for website in env['website'].sudo().search([]):
                website.language_ids = [Command.link(fr_lang.id)]
        cls.coach.write({'lang': 'fr_CA'})

    def test_french(self):
        self._switch(True)
        self._login('coach')
        self.opener.cookies.set('frontend_lang', 'fr_CA')
        _text, tree = self._get('/my/player?player_id=%s&tab=activities' % self.player.id)
        self.assertEqual(tree.xpath('//dialog[@id="sc_activity_detail_sheet"]//h2/text()'), ['Tâche'])
        resp = self.url_open('/my/activity/%s/popout' % self.act_coach_created.id)
        text = ' '.join(lxml_html.fromstring(resp.text).text_content().split())
        self.assertIn('Créée par', text)
        self.assertIn('Assignée à', text)
        self.assertIn('Créée le', text)
        self.assertIn("Date d'échéance", text)
