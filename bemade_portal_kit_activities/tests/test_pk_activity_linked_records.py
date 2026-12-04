# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5693: several linked records on one to-do card (e.g. a player and
their injury), through ``portal.kit._pk_activity_record_links(activity)``.

Acceptance criteria:

* UC-L1 Default: the hook is ``[_pk_activity_record_link(activity)]``
  without ``None``: one link when the single-link hook gives one, none
  otherwise; a consumer that overrides only the single-link hook is
  unchanged (its link on the card page and on the list row).
* UC-L2 With an override returning two links, the card page shows both,
  in order, under « Linked to » (``dd[data-pk-activity-link]``); the list
  row shows the FIRST only.
* UC-L3 A link with ``url: False`` renders as plain text
  (``data-pk-row-link-plain``), never as an anchor.
* UC-L4 An override returning an empty list: no « Linked to » row and no
  link on the list row.
Synthetic people and records only.
"""
from lxml import html as lxml_html

from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_portal_kit.tests.common import pk_frontend_langs

from .common import enter, make_todo, pk_activity_people, pk_activity_shell


@tagged('post_install', '-at_install')
class TestPkActivityLinkedRecords(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        pk_frontend_langs(cls.env)
        pk_activity_people(cls)
        cls.family = cls.env['res.partner'].create({'name': 'Synthetic Family Lnk', 'is_company': True})
        cls.member = cls.env['res.partner'].create({'name': 'Synthetic Member Lnk', 'parent_id': cls.family.id})
        cls.todo = make_todo(cls.env, cls.avery, 2, 'Check the linked records', record=cls.member,
                             creator=cls.dana)

    def _tree(self, url, login='pka_avery'):
        self.authenticate(login, login)
        res = self.url_open(url, allow_redirects=False)
        self.assertEqual(res.status_code, 200)
        return lxml_html.fromstring(res.text)

    def _card(self):
        return self._tree('/my/app/activities/%s' % self.todo.id)

    def _list_row(self):
        tree = self._tree('/my/app/activities')
        rows = tree.xpath('//article[@data-pk-activity="%s"]' % self.todo.id)
        self.assertTrue(rows)
        return rows[0]

    def _two(self, kit, act):
        return [
            {'url': '/my/member/%s' % self.member.id, 'label': 'Synthetic Member Lnk', 'icon': 'user',
             'model': 'res.partner'},
            {'url': '/my/family/%s' % self.family.id, 'label': 'Synthetic Family Lnk', 'icon': 'documents',
             'model': 'family'},
        ] if act.res_id == self.member.id else []

    # UC-L1
    def test_default_wraps_single_link(self):
        kit = self.env['portal.kit']
        self.assertEqual(kit._pk_activity_record_links(self.todo), [])
        one = {'url': '/my/member/%s' % self.member.id, 'label': 'Synthetic Member Lnk', 'icon': 'user'}
        enter(self, pk_activity_shell(self.env, link=lambda kit, act: dict(one)))
        self.assertEqual(self.env['portal.kit']._pk_activity_record_links(self.todo), [one])
        card = self._card()
        self.assertEqual(card.xpath('//dd[@data-pk-activity-link]//a/@href'), [one['url']])
        row = self._list_row()
        self.assertEqual(row.xpath('.//*[@data-pk-row-links]//a/@href'), [one['url']])

    # UC-L2
    def test_two_links_card_and_first_on_row(self):
        enter(self, pk_activity_shell(self.env, links=self._two))
        card = self._card()
        dds = card.xpath('//dd[@data-pk-activity-link]')
        self.assertEqual(len(dds), 1)
        self.assertEqual(dds[0].xpath('.//a/@href'),
                         ['/my/member/%s' % self.member.id, '/my/family/%s' % self.family.id])
        self.assertIn('Linked to', [dt.text_content().strip() for dt in card.xpath('//article//dt')])
        row = self._list_row()
        self.assertEqual(row.xpath('.//*[@data-pk-row-links]//a/@href'), ['/my/member/%s' % self.member.id])

    # UC-L3
    def test_plain_text_link(self):
        enter(self, pk_activity_shell(self.env, links=lambda kit, act: [
            {'url': '/my/member/%s' % self.member.id, 'label': 'Synthetic Member Lnk', 'icon': 'user'},
            {'url': False, 'label': 'Synthetic Hidden Lnk', 'icon': 'documents', 'model': 'res.partner'},
        ]))
        dd = self._card().xpath('//dd[@data-pk-activity-link]')[0]
        self.assertEqual(dd.xpath('.//a/@href'), ['/my/member/%s' % self.member.id])
        plain = dd.xpath('.//*[@data-pk-row-link-plain="res.partner"]')
        self.assertEqual([p.text_content().strip() for p in plain], ['Synthetic Hidden Lnk'])
        self.assertFalse(dd.xpath('.//a[contains(., "Synthetic Hidden Lnk")]'))

    # UC-L4
    def test_empty_list(self):
        enter(self, pk_activity_shell(self.env, links=lambda kit, act: []))
        card = self._card()
        self.assertFalse(card.xpath('//dd[@data-pk-activity-link]'))
        self.assertNotIn('Linked to', [dt.text_content().strip() for dt in card.xpath('//article//dt')])
        self.assertFalse(self._list_row().xpath('.//*[@data-pk-row-links]'))
