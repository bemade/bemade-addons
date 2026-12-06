# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5691 (kit 1.26): files on a record of the app (list, upload, gated
download, delete with « Undo »).

The hook ``portal.kit._pk_attachment_specs()`` registers each model whose
records take files in the app::

    {'mail.activity': {
        'can_view': callable(record, user) -> bool,  # list + download
        'can_edit': callable(record, user) -> bool,  # upload + delete
        'max_bytes': 10 * 1024 * 1024,              # optional, one file
        'fields': ('attachment_ids',),              # optional: many2many
    }}                                              # fields to ir.attachment

``record`` is the record in sudo, ``user`` the viewer; ``can_edit`` is only
asked when ``can_view`` said yes. A record's files
(``pk_attachments_of``) are the attachments whose ``res_model`` /
``res_id`` are the record (not a binary field's) plus those of the spec's
many2many ``fields``. A model the hook does not register answers 404 on
every attachment route.

A delete DETACHES the file (``pk_attachment_detach``): the attachment is
parked under ``PK_DETACHED_MODEL`` (unreadable but by the superuser) and
removed from the many2many fields; the undo payload puts it back exactly
(``pk_attachment_reattach``). The daily cron ``_pk_attachment_purge``
deletes the files parked for longer than ``PK_DETACHED_KEEP`` minutes.
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.fields import Command

from ..tools import PK_ATTACHMENT_MAX, PK_DETACHED_MODEL, pk_file_size, pk_format_date, pk_size_mb

# A detached file is purged after this many minutes (the undo lives 15).
PK_DETACHED_KEEP = 60


class PortalKit(models.AbstractModel):
    _inherit = 'portal.kit'

    # ------------------------------------------------------------------
    # Hook
    # ------------------------------------------------------------------
    @api.model
    def _pk_attachment_specs(self):
        """Task 5691: ``{model: spec}``, the models whose records take files
        in the app (module docstring). None in the kit; extend with
        ``super()``."""
        return {}

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @api.model
    def pk_attachment_spec(self, model):
        """The spec of ``model`` with its defaults, or None (unregistered)."""
        spec = self._pk_attachment_specs().get(model)
        if not spec or model not in self.env:
            return None
        return {
            'can_view': spec['can_view'],
            'can_edit': spec.get('can_edit') or (lambda record, user: False),
            'max_bytes': int(spec.get('max_bytes') or PK_ATTACHMENT_MAX),
            'fields': tuple(spec.get('fields') or ()),
        }

    @api.model
    def pk_attachment_record(self, model, res_id):
        """The record ``model``/``res_id`` (sudo) when the model is
        registered and the record exists, else None."""
        if not self.pk_attachment_spec(model):
            return None
        try:
            record = self.env[model].sudo().browse(int(res_id)).exists()
        except (TypeError, ValueError):
            return None
        return record or None

    @api.model
    def pk_attachment_can(self, record, what='view', user=None):
        """May ``user`` (default: the current user) ``what`` (``'view'``:
        list and download; ``'edit'``: upload and delete) ``record``'s
        files? Editing needs viewing too."""
        spec = record and self.pk_attachment_spec(record._name)
        if not spec:
            return False
        user = user or self.env.user
        record = record.sudo()
        if not spec['can_view'](record, user):
            return False
        return what == 'view' or bool(spec['can_edit'](record, user))

    @api.model
    def pk_attachments_of(self, record):
        """``record``'s files (sudo), the newest first."""
        return self.pk_attachments_by_record(record).get(record.id) or self.env['ir.attachment'].sudo()

    @api.model
    def pk_attachments_by_record(self, records):
        """``{id: files (sudo), the newest first}`` of ``records`` (one query
        per source, whatever their number: a list whose rows each draw
        ``pk_attachments``, e.g. the to-dos' quick edit). An unregistered
        model gives ``{}``."""
        spec = records and self.pk_attachment_spec(records._name)
        if not spec:
            return {}
        records = records.sudo()
        empty = self.env['ir.attachment'].sudo()
        found = dict.fromkeys(records.ids, empty)
        rows = empty.search([('res_model', '=', records._name), ('res_id', 'in', records.ids)])
        for att in rows:
            found[att.res_id] |= att
        for name in spec['fields']:
            records.fetch([name])
            for record in records:
                found[record.id] |= record[name]
        now = fields.Datetime.now()
        return {
            record_id: atts.sorted(lambda att: (att.create_date or now, att.id), reverse=True)
            for record_id, atts in found.items()}

    @api.model
    def pk_attachment_counts(self, records):
        """``{id: number of files}`` of ``records`` (one query per source,
        whatever their number: a list's chip)."""
        if not records:
            return {}
        spec = self.pk_attachment_spec(records._name)
        if not spec:
            return {}
        records = records.sudo()
        found = {record_id: set() for record_id in records.ids}
        rows = self.env['ir.attachment'].sudo().search_fetch(
            [('res_model', '=', records._name), ('res_id', 'in', records.ids)], ['res_id'])
        for att in rows:
            found[att.res_id].add(att.id)
        for name in spec['fields']:
            records.fetch([name])
            for record in records:
                found[record.id].update(record[name].ids)
        return {record_id: len(ids) for record_id, ids in found.items()}

    @api.model
    def pk_attachment_view(self, record, return_url=None, can_edit=None, attachments=None):
        """What ``bemade_portal_kit.pk_attachments`` draws for ``record``
        and the current user: ``{items: [{id, name, size, date, url,
        delete_url}], can_edit, upload_url, max_bytes, max_label,
        return_url, key, too_large, hint}``. ``can_edit`` may be passed (already known),
        and ``attachments`` too (``pk_attachments_by_record`` for a whole list)."""
        model, res_id = record._name, record.id
        if can_edit is None:
            can_edit = self.pk_attachment_can(record, 'edit')
        spec = self.pk_attachment_spec(model) or {'max_bytes': PK_ATTACHMENT_MAX}
        base = '/my/app/attachment/%s/%s' % (model, res_id)
        env = self.env
        return {
            'key': '%s:%s' % (model, res_id),
            'items': [{
                'id': att.id,
                'name': att.name or '',
                'size': pk_file_size(env, att.file_size),
                'date': pk_format_date(env, att.create_date),
                'url': '%s/%s' % (base, att.id),
                'delete_url': '%s/%s/delete' % (base, att.id),
            } for att in (self.pk_attachments_of(record) if attachments is None else attachments)],
            'can_edit': bool(can_edit),
            'upload_url': '%s/upload' % base,
            'max_bytes': spec['max_bytes'],
            'max_label': pk_size_mb(spec['max_bytes']),
            'return_url': return_url or '',
            'too_large': env._("The file is too large (%(max)s MB maximum).", max=pk_size_mb(spec['max_bytes'])),
            'hint': env._("%(max)s MB maximum per file.", max=pk_size_mb(spec['max_bytes'])),
        }

    # ------------------------------------------------------------------
    # Detach (delete with undo) and re-attach
    # ------------------------------------------------------------------
    @api.model
    def pk_attachment_detach(self, record, attachments):
        """Take ``attachments`` off ``record`` and return what puts them back
        (``pk_attachment_reattach``): a JSON-safe list of ``{id, owned,
        fields}``. A file the record owns (``res_model`` / ``res_id``) is
        parked under ``PK_DETACHED_MODEL`` (purged later); a file another
        record owns is only unlinked from the many2many ``fields``."""
        spec = self.pk_attachment_spec(record._name) or {'fields': ()}
        record = record.sudo().with_context(mail_activity_quick_update=True)
        payload = []
        for att in attachments.sudo():
            entry = {'id': att.id, 'owned': False, 'fields': []}
            for name in spec['fields']:
                if att in record[name]:
                    record.write({name: [Command.unlink(att.id)]})
                    entry['fields'].append(name)
            if att.res_model == record._name and att.res_id == record.id:
                att.write({'res_model': PK_DETACHED_MODEL})
                entry['owned'] = True
            payload.append(entry)
        return payload

    @api.model
    def pk_attachment_reattach(self, payload, record):
        """Put back on ``record`` (sudo) the files ``pk_attachment_detach``
        took off (the same record, or its re-creation: an undone delete).
        A file purged since is skipped. Returns the attachments put back."""
        record = record.sudo().with_context(mail_activity_quick_update=True)
        spec = self.pk_attachment_spec(record._name) or {'fields': ()}
        back = self.env['ir.attachment'].sudo()
        for entry in payload or ():
            if not isinstance(entry, dict):
                continue
            att = self.env['ir.attachment'].sudo().browse(entry.get('id') or 0).exists()
            if not att:
                continue
            if entry.get('owned'):
                if att.res_model != PK_DETACHED_MODEL:
                    continue
                att.write({'res_model': record._name, 'res_id': record.id})
            for name in entry.get('fields') or ():
                if name in spec['fields']:
                    record.write({name: [Command.link(att.id)]})
            back |= att
        return back

    @api.model
    def _pk_attachment_purge(self, keep_minutes=PK_DETACHED_KEEP):
        """The cron: delete the files detached more than ``keep_minutes``
        ago (their « Undo » has expired). Returns how many."""
        limit = fields.Datetime.now() - timedelta(minutes=keep_minutes)
        stale = self.env['ir.attachment'].sudo().search(
            [('res_model', '=', PK_DETACHED_MODEL), ('write_date', '<', limit)])
        count = len(stale)
        stale.unlink()
        return count
