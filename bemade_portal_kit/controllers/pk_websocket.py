# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Version 1.30.1: the websocket handshake no longer saves back a stale
copy of the session.

The bus's handshake (``WebsocketConnectionHandler.open_connection``) marks
the session dirty so that a session never written to disk is persisted for
the websocket's authentication. For a session already on disk that save only
writes back the copy the handshake loaded when it started: a POST that ended
meanwhile (an archive storing its « Undo », a session notification) loses
what it stored. The page opens its websocket as it loads, so a click on a
freshly loaded page races it (fitcrew #1874 CI: the announcement's undo
toast never showed). The handshake changes nothing in the session itself
(it only forces the flag), so here the forced save is kept only for a
session that is not on disk yet; a session already dirty before the
handshake is still saved as before.
"""
import os

from odoo.http import request, root, route

from odoo.addons.bus.controllers.websocket import WebsocketController


class PortalKitWebsocket(WebsocketController):

    @route()
    def websocket(self, version=None):
        session = request.session
        was_dirty = session.is_dirty
        response = super().websocket(version)
        if not was_dirty and session.is_dirty and _pk_session_on_disk(session):
            session.is_dirty = False
        return response


def _pk_session_on_disk(session):
    store = root.session_store
    try:
        return os.path.isfile(store.get_session_filename(session.sid))
    except (AttributeError, OSError, ValueError):
        return False
