# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5588: the hoot unit tests of ``pk_activities.js``
(static/tests/*.test.js): the done and delete sheets post for the card that
opened them, the comment is cleared between cards. Headless, scoped to this
addon's suite (the kit's runner)."""
from odoo.tests import HttpCase, no_retry, tagged

from odoo.addons.bemade_portal_kit.tests.test_pk_hoot import hoot_hash, unit_test_error_checker

SUITE = '@bemade_portal_kit_activities'


@tagged('post_install', '-at_install')
class TestPkActivityHoot(HttpCase):

    @no_retry
    def test_pk_activity_hoot_suite(self):
        url = ('/web/tests?headless&loglevel=2&preset=desktop&timeout=15000'
               f'&id={hoot_hash(SUITE)}')
        self.browser_js(url, '', '', login='admin', timeout=600,
                        success_signal='[HOOT] Test suite succeeded',
                        error_checker=unit_test_error_checker)
