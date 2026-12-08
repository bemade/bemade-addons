"""Task 1652 — the red medical pills on player cards open the player page's
popup. Synthetic fixtures only.

Acceptance criteria covered here (with test_medical_card_pills_1630, whose
CARD-2 now asserts the button + its single page-level sheet):

* UC-1 Team dashboard and /my/players: each red card pill is a button naming
  its sheet; the sheet is on the page ONCE (a player in two lists), outside
  every read fragment. Task 1806: ONE shared sheet per family, its body
  fetched on open (``/my/player/<id>/medical/<family>/body``).
* UC-2 A therapist's sheet has the edit pencil; a coach's has none.
* UC-3 A non-urgent player has no card pill and no card sheet.
* UC-4 (tour, phone) the pill is as tall as the status pill beside it; a tap
  opens the popup without toggling / following the card; the therapist sets
  « Not urgent »: the popup saves, the card refreshes, the pill is gone.
"""
from lxml import html as lxml_html

from odoo.tests import tagged

from odoo.addons.bemade_sports_clinic.tests.test_medical_card_pills_1630 import MedicalCards1630Common


@tagged('post_install', '-at_install')
class TestCardMedPills1652(MedicalCards1630Common):

    def setUp(self):
        super().setUp()
        self._switch(True)

    def _page(self, url):
        resp = self.url_open(url)
        self.assertEqual(resp.status_code, 200, url)
        return lxml_html.fromstring(resp.text)

    def _body(self, player, key):
        resp = self.url_open('/my/player/%s/medical/%s/body' % (player.id, key))
        self.assertEqual(resp.status_code, 200, (player.id, key))
        return lxml_html.fromstring('<div>%s</div>' % resp.text)

    def test_sheets_once_outside_fragments(self):
        # Task 1806: ONE shared sheet per family, empty (its body is fetched
        # on open from the pill's data-pk-sheet-url).
        self._login_tp()
        with self._presence():
            for url in (self.team_url, '/my/players'):
                tree = self._page(url)
                for key in ('allergy', 'medical_alert'):
                    sheet_id = 'sc_med_card_%s' % key
                    sheets = tree.xpath('//dialog[@id="%s"]' % sheet_id)
                    self.assertEqual(len(sheets), 1, (url, key))
                    self.assertFalse(sheets[0].xpath('ancestor::*[@data-pk-fragment]'), (url, key))
                    self.assertFalse(sheets[0].xpath('.//*[contains(@class, "o_sc_med_sheet")]'), (url, key))
                    self.assertTrue(sheets[0].xpath('.//*[@data-sc-med-head-slot]'), (url, key))
                    self.assertTrue(tree.xpath(
                        '//button[@data-pk-sheet-open="%s"][@data-pk-sheet-url="/my/player/%s/medical/%s/body"]'
                        % (sheet_id, self.player.id, key)), (url, key))
                # No per-player popup any more.
                self.assertFalse(tree.xpath('//dialog[starts-with(@id, "sc_med_card_allergy_")]'), url)

    def test_editable_for_therapist_read_only_for_coach(self):
        self._login_tp()
        body = self._body(self.player, 'allergy')
        self.assertTrue(body.xpath('//button[@data-pk-edit-toggle]'))
        self.assertTrue(body.xpath('//form[@data-sc-med-add]'))
        self.assertTrue(body.xpath('//*[@data-sc-med-head-src][@hidden]//*[@data-sc-med-head]'))
        self._login_coach()
        body = self._body(self.player, 'allergy')
        self.assertTrue(body.xpath('//*[contains(@class, "o_sc_med_sheet")]'))
        self.assertFalse(body.xpath('//button[@data-pk-edit-toggle] | //form'))

    def test_non_urgent_player_has_pills_and_sheets(self):
        # Review round 2 (owner 2026-10-27): a therapist sees the pills of
        # every card (yellow / grey too), each opening its popup.
        self._login_tp()
        tree = self._page('/my/players')
        for key in ('allergy', 'medical_alert'):
            self.assertEqual(len(tree.xpath('//button[@data-pk-sheet-url="/my/player/%s/medical/%s/body"]'
                                            % (self.other.id, key))), 1)
            self.assertEqual(len(tree.xpath('//dialog[@id="sc_med_card_%s"]' % key)), 1)
            self.assertTrue(self._body(self.other, key).xpath('//*[contains(@class, "o_sc_med_sheet")]'))

@tagged('post_install', '-at_install')
class TestCardMedPillsTour1652(MedicalCards1630Common):
    browser_size = '390x844'

    def setUp(self):
        super().setUp()
        self._switch(True)

    def test_tap_edit_refresh(self):
        self.start_tour('/my/players', 'sc_1652_card_pill', login='pc.tp@example.com')
        self.player.invalidate_recordset()
        self.assertEqual(self.player.allergy_level, 'minor')
