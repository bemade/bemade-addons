"""Task 1673 — locked rows tell nothing but the identity.

Acceptance criteria:

* UC-1 The broadened Joueurs name search shows a player the therapist cannot
  open with the name and team names only: no stage dot / chip, no match /
  practice pills, no injury count.
* UC-2 The status filters (match / practice) apply to the therapist's own
  players only: a locked player never answers « match: no ».
* UC-3 The add panel's suggestions show the date of birth of an openable
  player only; a locked one shows its teams, no date of birth. A request
  row is offered « Request to add », not « Add to team ».
"""
from lxml import html as lxml_html

from odoo.tests import tagged

from .attach_common_1673 import Attach1673Common


@tagged('post_install', '-at_install', 'bsc_1673')
class TestLockedRows1673(Attach1673Common):

    def _locked_row(self, tree, player):
        rows = tree.xpath('//*[@data-sc-row-locked and @data-sc-player-id="%s"]' % player.id)
        self.assertEqual(len(rows), 1)
        return rows[0]

    # -- UC-1 ---------------------------------------------------------------
    def test_locked_row_identity_only(self):
        self._login_tp()
        tree = lxml_html.fromstring(self.url_open('/my/players?last_name=Quillam').text)
        row = self._locked_row(tree, self.player_c)
        self.assertFalse(row.xpath('.//*[contains(@class, "o_pk_dot")]'))
        self.assertFalse(row.xpath('.//*[contains(@class, "o_pk_status_pill") or contains(@class, "o_sc_injury_count")]'))
        text = row.text_content()
        self.assertIn('AT Team C', text)
        self.assertNotIn('injur', text.lower())

    # -- UC-2 ---------------------------------------------------------------
    def test_status_filter_own_players_only(self):
        self._login_tp()
        tree = lxml_html.fromstring(
            self.url_open('/my/players?last_name=Quillam&match_status=no').text)
        self.assertFalse(tree.xpath('//*[@data-sc-player-id="%s"]' % self.player_c.id))

    # -- UC-3 ---------------------------------------------------------------
    def test_add_panel_suggestions(self):
        self._login_tp()
        self.player.sudo().date_of_birth = '2011-02-03'
        tree = lxml_html.fromstring(self.url_open(
            '/my/app/player-check?first=Zorvex&last=Quillam&team_ids=%s' % self.team_a.id).text)
        row = tree.xpath('//*[@data-sc-check-player="%s"]' % self.player_c.id)[0]
        self.assertFalse(row.xpath('.//*[@data-sc-check-dob]'))
        self.assertIn('AT Team C', row.text_content())
        self.assertTrue(row.xpath('.//button[@data-sc-action="player.request"]'))
        self.assertFalse(row.xpath('.//button[@data-sc-action="player.link"]'))
        tree = lxml_html.fromstring(self.url_open(
            '/my/app/player-check?first=Pat&last=One&team_ids=%s' % self.team_a.id).text)
        row = tree.xpath('//*[@data-sc-check-player="%s"]' % self.player.id)[0]
        self.assertTrue(row.xpath('.//*[@data-sc-check-dob]'))
