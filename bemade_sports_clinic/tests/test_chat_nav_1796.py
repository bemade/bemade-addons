# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1796 round 3 (owner UAT 2026-11-29) — « Conversations » on « Plus ».
Synthetic people only (``chat_common_1796``).

Acceptance criteria:

* UC-V1 « Plus » (``/my/app/more``) lists « Conversations »
  (``/my/app/conversations``) for a coach, a therapist (staff app) and a
  client (client app).
* UC-V2 With the chat off for the app, the entry is gone.
"""
from unittest.mock import patch

from lxml import html as lxml_html

from odoo.tests import HttpCase, tagged

from odoo.addons.bemade_sports_clinic.tests.chat_common_1796 import chat_people

ENTRY = '//a[@data-pk-nav-key="conversations"][@href="/my/app/conversations"]'


@tagged('post_install', '-at_install')
class TestChatNav1796(HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        chat_people(cls)

    def _more(self, login):
        self.authenticate(login, login + '-pw-1796')
        resp = self.url_open('/my/app/more')
        self.assertEqual(resp.status_code, 200, login)
        return lxml_html.fromstring(resp.text)

    def test_entry_for_every_app_user(self):  # UC-V1
        for login in ('sc1796.cora', 'sc1796.tess', 'sc1796.cleo'):
            tree = self._more(login)
            self.assertEqual(len(tree.xpath(ENTRY)), 1, login)
            self.assertIn('Conversations', tree.xpath(ENTRY)[0].text_content())

    def test_absent_when_chat_off(self):  # UC-V2
        kit_cls = type(self.env['portal.kit'])
        with patch.object(kit_cls, '_pk_chat_enabled', lambda self, app=None: False):
            for login in ('sc1796.cora', 'sc1796.cleo'):
                self.assertFalse(self._more(login).xpath(ENTRY), login)
