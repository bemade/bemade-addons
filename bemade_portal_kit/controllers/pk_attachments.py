# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5691 (kit 1.26): the attachment routes (``auth='user'``, CSRF on
the POSTs). The model must be registered in
``portal.kit._pk_attachment_specs()``; an unregistered model, a missing
record, a file not of the record and a viewer the spec refuses all answer
404 (nothing tells a stranger the record exists).

* ``POST /my/app/attachment/<model>/<id>/upload``          ``attachment`` (one
  or more files), ``return_url``: ``can_edit``; a file over the spec's
  ``max_bytes`` refuses the whole upload (an error toast, nothing created).
* ``GET  /my/app/attachment/<model>/<id>/<att_id>``        the download:
  ``can_view``.
* ``POST /my/app/attachment/<model>/<id>/<att_id>/delete`` ``return_url``:
  ``can_edit``; the file is detached and the toast offers « Undo ».
* ``POST /my/app/attachment/restore/<token>``              the undo (a
  single-use token of the user's session, ``UNDO_TTL`` seconds; ``can_edit``
  checked again).

The POSTs answer a 303 to ``return_url`` (same-site only, else the
referrer's path, else ``/my``) with the session toast.
"""
import time
import uuid
from urllib.parse import urlsplit

from odoo import http
from odoo.http import request

from ..tools import pk_size_mb
from .pk_app import PortalKitApp

UNDO_KEY = 'pk_attachment_undo'
UNDO_MAX = 10
UNDO_TTL = 15 * 60
BASE = '/my/app/attachment'


class PortalKitAttachments(PortalKitApp):

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _pk_att_record_or_404(model, res_id, what):
        """The record (sudo) the current user may ``what`` ('view' /
        'edit') the files of, else 404."""
        kit = request.env['portal.kit']
        record = kit.pk_attachment_record(model, res_id)
        if not record or not kit.pk_attachment_can(record, what):
            raise request.not_found()
        return record

    @staticmethod
    def _pk_att_back(return_url):
        safe = request.env['portal.kit'].pk_safe_return_url
        back = safe(return_url, None)
        if not back:
            ref = urlsplit(request.httprequest.referrer or '')
            path = ref.path + ('?' + ref.query if ref.query else '') if ref.path else ''
            back = safe(path, '/my')
        return back

    @staticmethod
    def _pk_att_notify(message, tone='success'):
        request.session['notification'] = {
            'type': 'danger' if tone == 'error' else 'success', 'title': '', 'message': message}

    @staticmethod
    def _pk_att_store_undo(payload):
        token = uuid.uuid4().hex
        stored = dict(request.session.get(UNDO_KEY) or {})
        stored[token] = dict(payload, uid=request.env.uid, ts=time.time())
        request.session[UNDO_KEY] = dict(list(stored.items())[-UNDO_MAX:])
        return token

    @staticmethod
    def _pk_att_pop_undo(token):
        stored = dict(request.session.get(UNDO_KEY) or {})
        payload = stored.pop(token, None)
        now = time.time()
        request.session[UNDO_KEY] = {
            key: value for key, value in stored.items()
            if isinstance(value, dict) and now - (value.get('ts') or 0) <= UNDO_TTL}
        if (not isinstance(payload, dict) or payload.get('uid') != request.env.uid
                or now - (payload.get('ts') or 0) > UNDO_TTL):
            return None
        return payload

    # ------------------------------------------------------------------
    # Routes
    # ------------------------------------------------------------------
    @http.route([BASE + '/<string:model>/<int:res_id>/upload'], type='http', auth='user', methods=['POST'],
                csrf=True, multilang=False, sitemap=False)
    def pk_attachment_upload(self, model, res_id, return_url=None, **kw):
        record = self._pk_att_record_or_404(model, res_id, 'edit')
        env = request.env
        kit = env['portal.kit']
        back = self._pk_att_back(return_url)
        cap = kit.pk_attachment_spec(model)['max_bytes']
        files = []
        for upload in request.httprequest.files.getlist('attachment'):
            data = upload.read()
            if data:
                files.append((upload.filename or 'file', data))
        if not files:
            self._pk_att_notify(env._("Please choose a file."), 'error')
            return request.redirect(back, code=303)
        if any(len(data) > cap for _name, data in files):
            self._pk_att_notify(
                env._("The file is too large (%(max)s MB maximum).", max=pk_size_mb(cap)), 'error')
            return request.redirect(back, code=303)
        # sudo: the spec's can_edit is the gate (a portal user has no write
        # on most records); the attachment keeps the user as its creator,
        # and Odoo still makes an HTML / SVG upload plain text for them.
        env['ir.attachment'].sudo().create([{
            'name': name,
            'raw': data,
            'res_model': record._name,
            'res_id': record.id,
        } for name, data in files])
        self._pk_att_notify(env._("File attached.") if len(files) == 1
                            else env._("%(count)s files attached.", count=len(files)))
        return request.redirect(back, code=303)

    @http.route([BASE + '/<string:model>/<int:res_id>/<int:att_id>'], type='http', auth='user', methods=['GET'],
                multilang=False, sitemap=False, readonly=True)
    def pk_attachment_download(self, model, res_id, att_id, **kw):
        record = self._pk_att_record_or_404(model, res_id, 'view')
        attachment = request.env['ir.attachment'].sudo().browse(att_id).exists()
        if not attachment or attachment not in request.env['portal.kit'].pk_attachments_of(record):
            raise request.not_found()
        response = request.env['ir.binary']._get_stream_from(attachment).get_response(as_attachment=True)
        response.headers['Cache-Control'] = 'private, no-store'
        return response

    @http.route([BASE + '/<string:model>/<int:res_id>/<int:att_id>/delete'], type='http', auth='user',
                methods=['POST'], csrf=True, multilang=False, sitemap=False)
    def pk_attachment_delete(self, model, res_id, att_id, return_url=None, **kw):
        record = self._pk_att_record_or_404(model, res_id, 'edit')
        kit = request.env['portal.kit']
        attachment = request.env['ir.attachment'].sudo().browse(att_id).exists()
        if not attachment or attachment not in kit.pk_attachments_of(record):
            raise request.not_found()
        back = self._pk_att_back(return_url)
        payload = kit.pk_attachment_detach(record, attachment)
        token = self._pk_att_store_undo({'model': model, 'res_id': record.id, 'files': payload, 'back': back})
        self._pk_offer_undo(request.env._("File deleted."), '%s/restore/%s' % (BASE, token))
        return request.redirect(back, code=303)

    @http.route([BASE + '/restore/<string:token>'], type='http', auth='user', methods=['POST'], csrf=True,
                multilang=False, sitemap=False)
    def pk_attachment_restore(self, token, **kw):
        payload = self._pk_att_pop_undo(token)
        if not payload:
            return request.redirect(self._pk_att_back(None), code=303)
        record = self._pk_att_record_or_404(payload.get('model'), payload.get('res_id'), 'edit')
        if request.env['portal.kit'].pk_attachment_reattach(payload.get('files'), record):
            self._pk_att_notify(request.env._("File restored."))
        return request.redirect(self._pk_att_back(payload.get('back')), code=303)
