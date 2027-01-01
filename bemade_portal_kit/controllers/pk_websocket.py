# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Version 1.30.1: the websocket handshake no longer saves back a stale
copy of the session.

The bus's handshake (``WebsocketConnectionHandler.open_connection``) saves
the session so that a session never written to disk is persisted for the
websocket's authentication: by forcing ``is_dirty`` (Odoo 19.0 before
2026-09, saved when the request ends) or by calling
``root.session_store.save()`` itself (Odoo 19.0 since odoo/odoo@9ec0530a,
2026-09-16, the code CI runs). Either way, for a session already on disk it
only writes back the copy the handshake loaded when it started: a POST that
ended meanwhile (an archive storing its « Undo », a session notification)
loses what it stored. The page opens its websocket as it loads, so a click
on a freshly loaded page races it (fitcrew #1874 CI: the announcement's undo
toast never showed).

The handshake changes nothing in the session itself, so for a session that
is clean and already on disk, the override turns the session's ``can_save``
off around the handshake (the newer core's direct save is skipped) and
clears the forced flag after it (the older core's deferred save is
skipped). A session not on disk yet, or one already dirty before the
handshake, is saved as before.
"""
import os

from odoo.http import request, root, route

from odoo.addons.bus.controllers.websocket import WebsocketController


class PortalKitWebsocket(WebsocketController):

    @route()
    def websocket(self, version=None):
        session = request.session
        skip_save = session.can_save and not session.is_dirty and _pk_session_on_disk(session)
        if not skip_save:
            return super().websocket(version)
        session.can_save = False
        try:
            response = super().websocket(version)
        finally:
            session.can_save = True
        session.is_dirty = False
        return response


def _pk_session_on_disk(session):
    store = root.session_store
    try:
        return os.path.isfile(store.get_session_filename(session.sid))
    except (AttributeError, OSError, ValueError):
        return False
