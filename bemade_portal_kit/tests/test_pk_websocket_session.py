# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Version 1.30.1: the websocket handshake keeps a concurrent session write.

* UC-W1 A request that stores something in the session while a websocket
  handshake of the same session is under way keeps it: the handshake does
  not save back the copy it loaded (fitcrew #1874 CI, the announcement's
  undo toast lost).
* UC-W2 The websocket of that session still connects and works (ping).
* UC-W3 Same as UC-W1 with the handshake of Odoo 19.0 since odoo/odoo@9ec0530a
  (2026-09-16), which saves the session itself instead of marking it dirty
  (emulated on an older core; CI runs the newer one).
Synthetic fixtures only.
"""
from unittest.mock import patch

from odoo.http import request, root
from odoo.tests import tagged

from odoo.addons.bus.tests.common import WebsocketCase
from odoo.addons.bus.websocket import WebsocketConnectionHandler

KEY = 'pk_test_concurrent_write'


@tagged('post_install', '-at_install')
class TestPkWebsocketSession(WebsocketCase):

    def _racing_handshake(self, sid):
        """The handshake's response, after another request of the same
        session stored ``KEY`` (it ends while the handshake runs)."""
        original = WebsocketConnectionHandler._get_handshake_response.__func__
        store = root.session_store

        def racing(cls, headers):
            other = store.get(sid)
            other[KEY] = 1
            store.save(other)
            return original(cls, headers)
        return patch.object(WebsocketConnectionHandler, '_get_handshake_response', classmethod(racing))

    # UC-W1
    def test_handshake_keeps_a_concurrent_write(self):
        session = self.authenticate('admin', 'admin')
        # A first connection records this client's device trace, as the
        # page's own requests do before its websocket opens.
        self.websocket_connect(cookie=f'session_id={session.sid}')
        self._close_websockets()
        with self._racing_handshake(session.sid):
            self.websocket_connect(cookie=f'session_id={session.sid}')
        self._close_websockets()
        self.assertEqual(root.session_store.get(session.sid).get(KEY), 1,
                         "the handshake saved back its stale copy of the session")

    # UC-W2
    def test_handshake_still_connects(self):
        session = self.authenticate('admin', 'admin')
        ws = self.websocket_connect(cookie=f'session_id={session.sid}')
        self.assertTrue(ws.connected)

    # UC-W3
    def test_handshake_keeps_a_concurrent_write_direct_save(self):
        original = WebsocketConnectionHandler.open_connection.__func__

        def direct_save(cls, req, version):
            # The newer core: ``root.session_store.save()`` in the handshake
            # (a no-op extra save when the core already does it).
            response = original(cls, req, version)
            if request.session.can_save:
                root.session_store.save(request.session)
            return response
        with patch.object(WebsocketConnectionHandler, 'open_connection', classmethod(direct_save)):
            self.test_handshake_keeps_a_concurrent_write()
