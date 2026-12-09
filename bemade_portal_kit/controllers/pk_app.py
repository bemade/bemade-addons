# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 5199 (P4a): the kit's app controller — the save engine
(``POST /my/app/save/<model>/<id>``) and the screen refresh (fragment
answers).

A consumer's portal controller INHERITS ``PortalKitApp`` (not
``CustomerPortal`` directly): the route then resolves to one handler whose
``self`` is the consumer's controller, so the spec callables receive it as
``ctrl`` with the consumer's own access methods. A consumer never declares
the route again.

Specs: ``portal.kit._pk_save_specs()`` (``tools/save.py`` documents them).
Fragments: ``tools/fragments.py``.

Task 5654: a lazy sheet body (``data-pk-lazy-url``) is answered by
``_pk_sheet_body_response(template, values)``: the body template alone, with
the kit's render helpers (``_pk_sheet_body_values``), never cached.
"""
import logging
import uuid

from odoo import _, fields, http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request

from odoo.addons.portal.controllers.portal import CustomerPortal

from ..tools import (
    PK_FRAGMENTS_HEADER, PK_GUARD_HEADER, pk_contact_href, pk_display, pk_display_key, pk_draft_props,
    pk_extract_fragments, pk_field_fallback, pk_field_props, pk_form_props, pk_format_date, pk_format_datetime, pk_fragment_key,
    pk_now_ms, pk_parse_fragment_keys, pk_save_value, pk_validate_save_spec,
)

_logger = logging.getLogger(__name__)

_TEXT_TYPES = ('char', 'text', 'html')


def pk_date(value, fmt='medium'):
    """Task 5696: ``value`` (a date or datetime) in the request's language
    and the user's time zone, « 4 déc. 2026 » (``tools.dates``)."""
    return pk_format_date(request.env, value, fmt=fmt)


def pk_datetime(value):
    """Task 5703: ``value`` (a datetime) with its time, in the request's
    language and the user's time zone, « 4 déc. 2026 · 10 h 32 »
    (``tools.dates``)."""
    return pk_format_datetime(request.env, value)


def pk_attachments(record, return_url=None, can_edit=None, attachments=None):
    """Task 5691: what ``bemade_portal_kit.pk_attachments`` draws for
    ``record`` and the viewer (``portal.kit.pk_attachment_view``)."""
    return request.env['portal.kit'].pk_attachment_view(
        record, return_url=return_url, can_edit=can_edit, attachments=attachments)


def pk_render_helpers():
    """The kit's render helpers a page (and a lazy body) passes to its
    templates: fragments, autosave field, read view, dates, files."""
    return {
        'pk_fragment_key': pk_fragment_key,
        'pk_field_props': pk_field_props,
        'pk_draft_props': pk_draft_props,
        'pk_form_props': pk_form_props,
        # Task 5739: also given to every render by ir.qweb (models/ir_qweb.py).
        'pk_field_fallback': pk_field_fallback,
        'pk_display': pk_display,
        'pk_display_key': pk_display_key,
        'pk_contact_href': pk_contact_href,
        'pk_date': pk_date,
        'pk_datetime': pk_datetime,
        'pk_attachments': pk_attachments,
    }


class PortalKitApp(CustomerPortal):

    # ------------------------------------------------------------------
    # Screen refresh (read fragments)
    # ------------------------------------------------------------------
    @staticmethod
    def _pk_fragment_keys():
        """The fragment keys a request asks for (``X-Pk-Fragments``), or None
        for a normal page request."""
        try:
            raw = request.httprequest.headers.get(PK_FRAGMENTS_HEADER)
        except RuntimeError:  # no request
            return None
        return pk_parse_fragment_keys(raw)

    @staticmethod
    def _pk_fragments_response(response, keys, rendered_at=None):
        """The fragment answer of a page: ``response`` (the page's lazy
        render, as for a reload) reduced to the nodes of ``keys`` — JSON
        ``{fragments, missing, title, rendered_at}``, never cached. The
        ``portal.kit._pk_fragment_fillers()`` run on what was found."""
        found, title = pk_extract_fragments(response.render(), keys)
        for filler in request.env['portal.kit']._pk_fragment_fillers():
            filler(found, keys)
        answer = request.make_json_response({
            'fragments': found,
            'missing': [key for key in keys if key not in found],
            'title': title,
            'rendered_at': rendered_at or pk_now_ms(),
        })
        answer.headers['Cache-Control'] = 'no-store'
        answer.headers['Vary'] = PK_FRAGMENTS_HEADER
        return answer

    @classmethod
    def _pk_render(cls, template, values):
        """A page that answers fragments: the page itself, or — asked with
        ``X-Pk-Fragments`` — the requested regions of the same render.
        ``values['pk_rendered_at']`` (set here when absent) is the render
        stamp the shell root carries in ``data-pk-rendered-at``."""
        values.setdefault('pk_rendered_at', pk_now_ms())
        response = request.render(template, values)
        keys = cls._pk_fragment_keys()
        if keys is None:
            return response
        return cls._pk_fragments_response(response, keys, values['pk_rendered_at'])

    # ------------------------------------------------------------------
    # Lazy sheet bodies (task 5654)
    # ------------------------------------------------------------------
    @classmethod
    def _pk_sheet_body_values(cls, values):
        """The values a lazy body renders with: the kit's render helpers,
        the render stamp, then ``values``. A consumer's controller overrides
        it to add what its page templates read (labels, roles…)."""
        body = dict(pk_render_helpers(), pk_rendered_at=pk_now_ms())
        body.update(values)
        return body

    @classmethod
    def _pk_sheet_body_response(cls, template, values):
        """A lazy sheet body (``/my/<thing>/<id>/<sheet>/body``): ``template``
        rendered alone (no layout) with ``_pk_sheet_body_values(values)`` in
        the request's language, ``Cache-Control: no-store``.

        ``values`` may be a callable returning them: the record's access
        helper runs inside it, and its ``MissingError`` answers 404, its
        ``AccessError`` 403 (a body is never an error page)."""
        try:
            values = values() if callable(values) else values
        except MissingError:
            return request.not_found()
        except AccessError:
            return request.make_response('', status=403, headers=[('Cache-Control', 'no-store')])
        return request.render(template, cls._pk_sheet_body_values(values), headers=[
            ('Content-Type', 'text/html; charset=utf-8'),
            ('Cache-Control', 'no-store'),
        ])

    # ------------------------------------------------------------------
    # Form guard (task 5370, P4b)
    # ------------------------------------------------------------------
    @staticmethod
    def _pk_guard_probe():
        """Is this request a guarded form's fetch? (``pk_form_guard`` sends
        ``X-Pk-Guard: 1`` on its POST, kept across the redirect.) A page then
        peeks at its one-time session state instead of popping it."""
        try:
            return request.httprequest.headers.get(PK_GUARD_HEADER) == '1'
        except RuntimeError:  # no request
            return False

    # ------------------------------------------------------------------
    # Toast: the session notification and the undo (task 5371, P4c1)
    # ------------------------------------------------------------------
    @classmethod
    def _pk_pop_notification(cls):
        """Pop ``request.session['notification']`` (the ``{type, title,
        message[, undo_url]}`` dict a POST route stores) into the toast
        payload ``{id, message, title, tone, undo_url}`` — tone ``error``
        for the danger / warning / error types, ``success`` otherwise — or
        False. The page template passes it to
        ``bemade_portal_kit.pk_toast_host`` as ``pk_notification``.

        A fragment request leaves it for the next real page; a guarded
        form's fetch (``_pk_guard_probe``) peeks, so the navigation that
        follows a success still shows it. Only a same-site ``undo_url`` is
        kept. The page carrying it is never stored by the browser (« back »
        to it fetches it again, the notification gone by then), and the
        notification has a one-time id the page shows once."""
        if cls._pk_fragment_keys() is not None:
            return False
        probe = cls._pk_guard_probe()
        if probe:
            notif = request.session.get('notification')
        else:
            notif = request.session.pop('notification', None)
        if not isinstance(notif, dict) or not (notif.get('message') or notif.get('title')):
            return False
        undo_url = notif.get('undo_url')
        if not (isinstance(undo_url, str) and undo_url.startswith('/') and not undo_url.startswith('//')):
            undo_url = False
        if not probe:
            request.future_response.headers['Cache-Control'] = 'no-store'
        return {
            'id': uuid.uuid4().hex[:16],
            'message': str(notif.get('message') or ''),
            'title': str(notif.get('title') or ''),
            'tone': 'error' if notif.get('type') in ('danger', 'warning', 'error') else 'success',
            'undo_url': undo_url,
        }

    @staticmethod
    def _pk_offer_undo(message, undo_url):
        """A recoverable action (e.g. an archive): the next shell page shows
        « <message> · Undo » as its toast; « Undo » posts to ``undo_url``
        (a same-site POST route that re-checks the rights)."""
        request.session['notification'] = {
            'type': 'success', 'title': '', 'message': message, 'undo_url': undo_url,
        }

    # ------------------------------------------------------------------
    # Save engine
    # ------------------------------------------------------------------
    @staticmethod
    def _pk_save_json(payload, status=200):
        return request.make_json_response(payload, status=status)

    @staticmethod
    def _pk_save_spec(model):
        """The save spec of ``model`` in this database (validated), or None."""
        spec = request.env['portal.kit'].pk_save_spec(model)
        if spec is not None:
            pk_validate_save_spec(model, spec)
        return spec

    @staticmethod
    def _pk_save_value(record, name, raw=False):
        """The value an input shows for ``record.name`` (the spec's ``read``
        unless ``raw``): a many2one's id, a date as a string
        (``tools.save.pk_save_value``)."""
        return pk_save_value(record, name, raw=raw)

    @staticmethod
    def _pk_save_display(record, name):
        """The saved value as a reader sees it (a card's read view updates in
        place after a save): ``tools.display.pk_display``, the helper the
        read views render with."""
        return pk_display(record, name)

    @classmethod
    def _pk_field_unchanged(cls, record, field, old_value):
        """Does ``record.field`` still hold what the client last saw?"""
        if old_value is None:
            return False
        current = cls._pk_save_value(record, field)
        if current is False or current is None:
            current = ''
        return str(current).strip() == str(old_value).strip()

    @staticmethod
    def _pk_save_allowed(spec, field):
        """Is ``field`` in the spec's allowlist for the CALLER's roles?"""
        allowed = spec.get('fields') or ()
        if field not in allowed:
            return False
        if isinstance(allowed, dict):
            return bool(request.env.user._pk_roles() & frozenset(allowed[field]))
        return True

    @staticmethod
    def _pk_save_options(pairs):
        """[(key, label, …)] -> JSON-safe [[str(key), str(label), …]]."""
        return [[str(part) for part in option] for option in pairs]

    def _pk_save_proposal(self, spec, record, field):
        """The spec's follow-up proposal for this save, or None. A builder
        failure never fails the save it follows. A consumer may restrict
        who gets proposals by overriding this method."""
        if not spec.get('propose'):
            return None
        try:
            return spec['propose'](record, field) or None
        except Exception:  # noqa: BLE001 — a proposal is a convenience only
            _logger.exception("Follow-up proposal failed for %s.%s", record._name, field)
            return None

    @http.route(['/my/app/save/<string:model>/<int:record_id>'], type='http', auth='user',
                methods=['POST'], csrf=True, multilang=False)
    def pk_app_save(self, model, record_id, field=None, value=None, write_date=None,
                    old_value=None, **kw):
        """Save ONE field of ONE record, as the user.

        Body (form-encoded, CSRF enforced): ``field``, ``value``,
        ``write_date`` (the record's stamp the client last saw), optional
        ``old_value`` (the FIELD value the client last saw: a record written
        since, whose field still holds ``old_value``, is not a conflict) and
        ``confirm=1`` (the confirmation a 428 asked for). Answers JSON:

        * 200 ``{ok, write_date, value, display[, also, hint, refresh,
          saved_at, live_counts, propose, message, …]}`` — saved;
        * 409 ``{conflict, current_value, current_write_date, by}`` — the
          field changed since (nothing written);
        * 403 ``{error: forbidden}`` — no spec for the model, a field
          outside the spec or the caller's roles, the spec's check /
          permission refused, or the ORM refused the write;
        * 400 ``{error: bad_request}`` — missing parameters;
          ``{error: invalid, message}`` — an invalid value (nothing
          written);
        * 428 — the spec's ``confirm`` payload (nothing written until the
          same save is re-posted with ``confirm=1``).
        """
        spec = self._pk_save_spec(model)
        if not spec or not field or not self._pk_save_allowed(spec, field):
            return self._pk_save_json({'error': 'forbidden'}, 403)
        if value is None or not write_date:
            return self._pk_save_json({'error': 'bad_request'}, 400)
        record = request.env[model].browse(record_id)
        try:
            if not record.exists():
                raise MissingError(_("Record not found."))
            spec['check'](self, record)
            if spec.get('sudo_write') and not spec['permission'](self, record):
                raise AccessError(_("You cannot edit this record."))
            # The stamp, the stale check and the 409 read through sudo: the
            # role allowlist and the check passed above, and a group-
            # restricted field (or, for a sudo_write spec, the record itself)
            # may not be readable through the ORM.
            current = fields.Datetime.to_string(record.sudo().write_date)
            if current != write_date and not self._pk_field_unchanged(record.sudo(), field, old_value):
                return self._pk_save_json({
                    'conflict': True,
                    'current_value': self._pk_save_value(record.sudo(), field),
                    'current_write_date': current,
                    'by': record.sudo().write_uid.name or '',
                }, 409)
            if spec.get('context'):
                context = spec['context'](self, record, field, kw)
                if context:
                    record = record.with_context(**context)
            if spec.get('confirm') and kw.get('confirm') != '1':
                refusal = spec['confirm'](self, record, field, value, kw)
                if refusal:
                    return self._pk_save_json(refusal, 428)
            state = spec['before_write'](self, record, field) if spec.get('before_write') else None
            extra = {}
            # A refused / invalid write leaves nothing behind (a hook may
            # write more than one field).
            with request.env.cr.savepoint():
                if spec.get('write'):
                    extra = spec['write'](self, record, field, value) or {}
                else:
                    if value == '' and record._fields[field].type not in _TEXT_TYPES:
                        value = False
                    record.write({field: value})
                record.flush_recordset()
            record.invalidate_recordset()
            after = spec['after_write'](self, record, field, state) if spec.get('after_write') else None
            if after and after.get('replace'):
                answer = dict(after)
                answer.pop('replace')
                return self._pk_save_json(answer)
            payload = {
                'ok': True,
                'write_date': fields.Datetime.to_string(record.sudo().write_date),
                'value': self._pk_save_value(record, field),
                'display': self._pk_save_display(record, field),
            }
            # Other fields the write hook set along, so the page updates them
            # in place: {field: {value, display[, options, disabled]}}.
            also = extra.pop('also_fields', None) or ()
            also_options = extra.pop('also_options', None) or {}
            also_disabled = extra.pop('also_disabled', None) or {}
            if also:
                payload['also'] = {name: {
                    'value': self._pk_save_value(record, name),
                    'display': self._pk_save_display(record, name),
                } for name in also}
                for name, options in also_options.items():
                    if name in payload['also']:
                        payload['also'][name]['options'] = self._pk_save_options(options)
                for name, disabled in also_disabled.items():
                    if name in payload['also']:
                        payload['also'][name]['disabled'] = bool(disabled)
            hint = spec['hint'](record, field) if spec.get('hint') else None
            if hint is not None:
                payload['hint'] = hint
            # The read fragments this save makes stale, the server time of
            # the save (the « back » check) and the live counters.
            payload['refresh'] = request.env['portal.kit'].pk_refresh_patterns(record, field)
            payload['saved_at'] = pk_now_ms()
            if spec.get('live_counts'):
                payload['live_counts'] = True
            # A follow-up proposal: never blocking (the field is saved). What
            # the write hook knew before writing reaches the builder.
            propose_context = extra.pop('propose_context', None)
            proposal = self._pk_save_proposal(
                spec, record.with_context(**propose_context) if propose_context else record, field)
            if proposal:
                payload['propose'] = proposal
            payload.update(extra)
            if after:
                payload.update(after)
            return self._pk_save_json(payload)
        except (AccessError, MissingError):
            return self._pk_save_json({'error': 'forbidden'}, 403)
        except (UserError, ValidationError, ValueError) as exc:
            message = exc.args[0] if getattr(exc, 'args', None) else str(exc)
            return self._pk_save_json({'error': 'invalid', 'message': str(message)}, 400)
