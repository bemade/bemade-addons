"""Task 1798 — the injury card head without nested controls (axe
« nested-interactive », from the #1793 app audit). Synthetic fixtures only
(this repository is public). Tours: static/tests/tours/
sc_injury_card_a11y_1798_tours.js.

Acceptance criteria:

* AC-1 The card is a ``<div class="o_sc_injury_item">`` with a ``<div>`` head:
  no ``<details>`` / ``<summary>`` in its head, and no control (link, button,
  summary, role=button / link) holds another focusable element.
* AC-2 The chevron is the one disclosure control: a
  ``<button type="button">`` with a name, ``aria-expanded`` and
  ``aria-controls`` = the card's body (and the kit's ``data-pk-row-expand``
  on the same body). Folded: the body is ``hidden``, ``aria-expanded`` false,
  no ``data-sc-open``. A deep link (``?injury=<id>``) renders that card open
  (``data-sc-open``, ``aria-expanded`` true, body shown), the others folded.
* AC-3 The home's « Injuries to verify » card keeps its lazy body (task
  1806): the body carries ``data-pk-lazy-url``, its ``.o_pk_lazy_body``
  holds the placeholder.
* AC-4 In a browser (phone + laptop): ``#injury-<id>`` unfolds that card on
  load and on a hash change; the chevron (a focusable button) folds and
  unfolds the card, ``aria-expanded`` / ``data-sc-open`` / the body follow;
  a lazy home card's chevron brings its body in (tours).
"""
from lxml import html as lxml_html

from odoo.tests import tagged

from odoo.addons.bemade_sports_clinic.tests.dashboard_common_1624 import Dashboard1624Common
from odoo.addons.bemade_sports_clinic.tests.test_card_top_bars_1736 import TopBars1736Common
from odoo.addons.bemade_sports_clinic.tests.test_dashboard_verify_player_1748 import _Player1748

LOGIN = 'pc.tp@example.com'
OUTER = ('self::a[@href] or self::button or self::summary or @role="button" or @role="link"')
INNER = ('.//a[@href] | .//button | .//input | .//select | .//textarea | .//summary'
         ' | .//*[@tabindex and @tabindex!="-1"]')


class _CardChecks:

    def _assert_card(self, card, is_open):
        self.assertEqual(card.tag, 'div', card.get('id'))
        head = card.xpath('./div[contains(@class, "o_sc_injury_head")]')
        self.assertEqual(len(head), 1, 'one head')
        self.assertFalse(card.xpath('./summary | ./div[contains(@class, "o_sc_injury_head")]//details'
                                    ' | ./div[contains(@class, "o_sc_injury_head")]//summary'))
        for outer in card.xpath('.//*[%s]' % OUTER):
            self.assertFalse(outer.xpath(INNER), 'a control inside <%s class="%s">'
                             % (outer.tag, outer.get('class')))
        chevron = head[0].xpath('.//button[@data-sc-injury-toggle]')
        self.assertEqual(len(chevron), 1)
        chevron = chevron[0]
        self.assertEqual(chevron.get('type'), 'button')
        self.assertTrue(chevron.get('aria-label'))
        body = card.xpath('./div[@id="%s"]' % chevron.get('aria-controls'))
        self.assertEqual(len(body), 1, 'aria-controls names the body')
        self.assertEqual(chevron.get('data-pk-row-expand'), body[0].get('id'))
        self.assertEqual(chevron.get('aria-expanded'), 'true' if is_open else 'false')
        self.assertEqual(card.get('data-sc-open'), '1' if is_open else None)
        self.assertEqual(body[0].get('hidden'), None if is_open else 'hidden')
        return body[0]


@tagged('post_install', '-at_install')
class TestInjuryCardA11y1798(_CardChecks, TopBars1736Common):

    def _cards(self, url):
        self._login_tp()
        _text, tree = self._get(url)
        cards = tree.xpath('//*[contains(concat(" ", @class, " "), " o_sc_injury_item ")]')
        self.assertGreaterEqual(len(cards), 2)
        return {int(c.get('data-sc-injury-id')): c for c in cards}

    def test_player_cards_folded(self):
        for card in self._cards(self._player_url('injuries')).values():
            self._assert_card(card, is_open=False)

    def test_deep_link_opens_that_card(self):
        cards = self._cards(self._player_url('injuries') + '&injury=%s' % self.injury_b.id)
        for injury_id, card in cards.items():
            body = self._assert_card(card, is_open=injury_id == self.injury_b.id)
            if injury_id == self.injury_b.id:
                self.assertTrue(body.xpath('.//*[contains(@class, "o_sc_injury_sections")]'))


@tagged('post_install', '-at_install')
class TestInjuryCardA11yHome1798(_CardChecks, _Player1748, Dashboard1624Common):

    def test_home_lazy_card(self):
        self._login_tp()
        resp = self.url_open('/my/home')
        tree = lxml_html.fromstring(resp.text)
        line = self._section(tree, 'todo').xpath('.//details[@data-sc-todo="verify"]')[0]
        cards = line.xpath('.//div[contains(@class, "o_sc_injury_item")]')
        self.assertEqual(len(cards), 2)
        for card in cards:
            body = self._assert_card(card, is_open=False)
            self.assertRegex(body.get('data-pk-lazy-url'),
                             r'^/my/injury/%s/card/body\?home=dash-[\w-]+$' % card.get('data-sc-injury-id'))
            self.assertTrue(body.xpath('./div[contains(@class, "o_pk_lazy_body")]'
                                       '/p[contains(@class, "o_pk_lazy_loading")]'))

    def test_home_card_opened_by_param(self):
        """Review of #1806: back home after an upload (?injury=<id>), that
        card is rendered open with its body inline, the others stay lazy;
        the page shows the round trip's message."""
        self._login_tp()
        tree = lxml_html.fromstring(self.url_open('/my/home').text)
        line = self._section(tree, 'todo').xpath('.//details[@data-sc-todo="verify"]')[0]
        first = line.xpath('.//div[contains(@class, "o_sc_injury_item")]')[0].get('data-sc-injury-id')
        resp = self.url_open('/my/home?injury=%s&success=document_uploaded' % first)
        tree = lxml_html.fromstring(resp.text)
        line = self._section(tree, 'todo').xpath('.//details[@data-sc-todo="verify"]')[0]
        for card in line.xpath('.//div[contains(@class, "o_sc_injury_item")]'):
            is_open = card.get('data-sc-injury-id') == first
            body = self._assert_card(card, is_open=is_open)
            self.assertEqual(bool(body.get('data-pk-lazy-url')), not is_open)
            if is_open:
                self.assertTrue(body.xpath('.//*[contains(@class, "o_sc_injury_sections")]'))
                returns = body.xpath('.//input[@name="return_url"]/@value')
                self.assertTrue(returns)
                self.assertFalse([r for r in returns if not r.startswith('/my/home?sc_list=dash-')],
                                 returns)
        self.assertTrue(tree.xpath('//*[contains(@class, "o_pk_banner")]'))


class _Tours1798:

    def test_player_card(self):
        url = '/my/player?player_id=%s&team_id=%s&tab=injuries#injury-%s' % (
            self.player.id, self.team_a.id, self.injury_b.id)
        self.start_tour(url, 'sc_1798_player_card', login=LOGIN)


@tagged('post_install', '-at_install')
class TestInjuryCardToursPhone1798(_Tours1798, TopBars1736Common):
    allow_inherited_tests_method = True
    browser_size = '390x844'


@tagged('post_install', '-at_install')
class TestInjuryCardToursLaptop1798(_Tours1798, TopBars1736Common):
    allow_inherited_tests_method = True
    browser_size = '1366x768'


@tagged('post_install', '-at_install')
class TestInjuryCardHomeTour1798(_Player1748, Dashboard1624Common):
    browser_size = '390x844'

    def test_home_lazy_card(self):
        self.start_tour('/my/home', 'sc_1798_home_lazy_card', login=LOGIN)
