# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1816: the player's consent in the app (therapists).

* The player page's « Info » tab gets a « Consent » card (therapists): state per purpose,
  the history, the withdrawals and the third-party consents, with the
  actions below. Every viewer gets ``sc_coach_limited`` (a coach of a player
  restricted for coaches sees no injury detail) and ``sc_coach_name_only``
  (care refused or withdrawn, or no valid care consent after the deadline: the name only).
* ``/my/player/<id>/consent/collect`` — the hand-over view: full screen, no
  other player data, French first (English toggle), one box per purpose,
  the holder for the athlete's age, an on-screen signature. It posts with
  fetch; offline, the payload is kept on the device and sent when the
  connection is back (``sc_consent.js``).
* ``/my/player/<id>/consent/paper`` and ``/verbal`` — the fallbacks (a scan
  of the signed form, or the therapist's attestation).
* ``/my/player/<id>/consent/withdraw`` — a withdrawal (one purpose or all).
* ``/my/player/<id>/consent/third-party`` — a per-case consent for a
  recipient outside the form; ``/my/consent/third-party/<id>/withdraw``.

Every route is for therapists of one of the player's teams (or clinic
admins): ``_sc_consent_player`` refuses anyone else. The records are
created as the user (their ACL and record rules apply).
"""
import base64
import binascii
import re

from odoo import Command, fields, http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request

from odoo.addons.bemade_portal_kit.tools import pk_format_date

from .team_staff_portal import TeamStaffPortal
from ..models.consent import sc_age_on

# The longest signature / scan accepted (bytes, decoded).
MAX_SIGNATURE_BYTES = 2 * 1024 * 1024
MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
_DATA_URL = re.compile(r'^data:image/png;base64,(?P<data>[A-Za-z0-9+/=\s]+)$')

# The channels a therapist records from the app.
CAPTURE_MODES = {
    'collect': 'therapist_device',
    'paper': 'paper_scan',
    'verbal': 'verbal_attested',
}
WITHDRAW_CHANNELS = ('therapist_device', 'verbal_attested', 'paper_scan')


class ConsentPortal(TeamStaffPortal):

    # ------------------------------------------------------------------
    # Access
    # ------------------------------------------------------------------
    def _sc_consent_allowed(self):
        return bool(self._is_treatment_professional() or self._is_clinic_admin())

    def _sc_consent_player(self, player_id):
        """The player, for a therapist of one of their teams / a clinic
        admin; AccessError / MissingError otherwise."""
        if not self._sc_consent_allowed():
            raise AccessError(request.env._("Only therapists record consents."))
        return self._check_access_to_patient(player_id)

    def _sc_consent_tab_url(self, player):
        return '/my/player?player_id=%s&tab=info#consent' % player.id

    def _sc_consent_back(self, player, message, kind='success'):
        request.session['notification'] = {
            'type': kind, 'title': '', 'message': message, 'sticky': False}
        return request.redirect(self._sc_consent_tab_url(player))

    @staticmethod
    def _sc_wants_json():
        return request.params.get('ajax') == '1'

    # ------------------------------------------------------------------
    # The player page (tab + every viewer's limited flag)
    # ------------------------------------------------------------------
    def _sc_player_values(self, player, values, kw):
        result = super()._sc_player_values(player, values, kw)
        env = request.env
        result['sc_coach_limited'] = player._sc_coach_limited()
        # Owner rules 2026-12-19 / 12-20: care refused or withdrawn, or no valid care consent after the deadline →
        # the coach sees the name only (no status, training, return, alerts).
        result['sc_coach_name_only'] = player._sc_coach_name_only()
        result['sc_consent_badge'] = False
        roles = env.user._sc_app_roles()
        if not (values.get('is_treatment_prof') and env['portal.kit'].pk_can('patient.consent.tab', roles)):
            return result
        consent = self._sc_consent_values(player)
        result['sc_consent'] = consent
        result['sc_consent_badge'] = consent['to_collect']
        # The consent card sits at the top of the « Info » tab (a sixth tab
        # does not fit a phone's tab bar, #1647); ?tab=consent lands there,
        # and the Info tab carries a « ! » while the consent is to collect.
        if consent['to_collect']:
            badge = {'count': '!', 'tone': 'red', 'label': env._("Consent to collect")}
            result['sc_player_tabs'] = [
                (tab[0], tab[1], tab[2], tab[3], badge, *tab[5:]) if tab[0] == 'info' and not tab[4] else tab
                for tab in result['sc_player_tabs']]
        if kw.get('tab') == 'consent':
            result['sc_player_active_tab'] = 'info'
        return result

    def _sc_consent_values(self, player):
        """What the « Consent » tab shows (read sudo after the page's own
        access check: the viewer is a therapist of the player's teams)."""
        env = request.env
        patient = player.sudo()
        today = fields.Date.context_today(patient)
        status_labels = {
            'given': env._("Given"), 'refused': env._("Declined"), 'withdrawn': env._("Withdrawn"),
            'expired': env._("Lapsed"), 'none': env._("Not collected"),
        }
        status_tones = {'given': 'green', 'refused': 'red', 'withdrawn': 'red',
                        'expired': 'yellow', 'none': 'yellow'}
        state = patient._sc_consent_state_on(today)
        state_labels = dict(patient._fields['consent_state']._description_selection(env))
        state_tones = {'valid': 'green', 'partial': 'yellow', 'to_renew': 'red', 'missing': 'red'}
        version = env['sports.consent.form.version']._sc_current(today)
        latest = patient._sc_latest_consent(today)
        asked = patient._sc_consent_purposes_asked(latest.form_version_id or version, today)
        purposes = []
        for purpose in asked:
            status = patient._sc_consent_status(purpose.code, today)
            purposes.append({
                'name': purpose.name, 'description': purpose.description or '',
                'status': status, 'label': status_labels[status], 'tone': status_tones[status],
            })
        channel_labels = dict(env['sports.consent.record']._fields['channel']._description_selection(env))
        holder_labels = dict(env['sports.consent.record']._fields['holder_type']._description_selection(env))
        history = []
        for record in patient.consent_record_ids:
            history.append({
                'id': record.id,
                'when': pk_format_date(env, record.given_at),
                'holder': '%s%s' % (record.holder_name, (' (%s)' % record.holder_relationship)
                                    if record.holder_relationship else ''),
                'holder_type': holder_labels.get(record.holder_type, ''),
                'channel': channel_labels.get(record.channel, ''),
                'by': record.recorded_by_id.name or '',
                'version': record.form_version_id.name or '',
                'valid_until': pk_format_date(env, record.valid_until),
                'decisions': [{
                    'name': line.purpose_id.name,
                    'label': status_labels['given' if line.decision == 'given' else 'refused'],
                    'tone': 'green' if line.decision == 'given' else 'red',
                } for line in record.line_ids],
                'has_signature': bool(record.signature),
                'has_document': bool(record.document),
                'attestation': record.attestation or '',
                'withdrawals': [{
                    'when': pk_format_date(env, w.date),
                    'what': w.purpose_id.name or env._("Every purpose"),
                    'by': w.recorded_by_id.name or '',
                    'note': w.note or '',
                } for w in record.withdrawal_ids],
            })
        withdraw_options = []
        if latest:
            given = latest.line_ids.filtered(lambda line: line.decision == 'given')
            withdrawn = latest.withdrawal_ids
            if given and not withdrawn.filtered(lambda w: not w.purpose_id):
                withdraw_options.append(('', env._("Every purpose")))
                for line in given:
                    if line.purpose_id not in withdrawn.purpose_id:
                        withdraw_options.append((str(line.purpose_id.id), line.purpose_id.name))
        tp_states = dict(env['sports.consent.third_party']._fields['state']._description_selection(env))
        third_parties = [{
            'id': tp.id,
            'recipient': '%s · %s' % (tp.recipient_name, tp.recipient_profession),
            'shared': tp.shared_info, 'purpose': tp.purpose,
            'when': pk_format_date(env, tp.given_at),
            'holder': tp.holder_name,
            'ends': pk_format_date(env, tp.expires_on) if tp.expires_on else (
                tp.injury_id.diagnosis and env._("End of the case: %(case)s", case=tp.injury_id.diagnosis) or ''),
            'state': tp.state, 'state_label': tp_states.get(tp.state, ''),
            'tone': {'active': 'green', 'expired': 'ghost', 'withdrawn': 'red'}.get(tp.state, 'ghost'),
            'withdraw_url': '/my/consent/third-party/%s/withdraw' % tp.id if tp.state == 'active' else False,
        } for tp in patient.consent_third_party_ids]
        return {
            'state': state,
            'state_label': state_labels.get(state, ''),
            'state_tone': state_tones.get(state, 'ghost'),
            'to_collect': state in ('missing', 'to_renew'),
            'has_dob': bool(patient.date_of_birth),
            'has_form': bool(version),
            'valid_until': pk_format_date(env, latest.valid_until) if latest else '',
            'purposes': purposes,
            'history': history,
            'third_parties': third_parties,
            'withdraw_options': withdraw_options,
            'withdraw_channels': [(key, label) for key, label in channel_labels.items()
                                  if key in WITHDRAW_CHANNELS],
            'collect_url': '/my/player/%s/consent/collect' % player.id,
            'paper_url': '/my/player/%s/consent/paper' % player.id,
            'verbal_url': '/my/player/%s/consent/verbal' % player.id,
            'withdraw_url': '/my/player/%s/consent/withdraw' % player.id,
            'third_party_url': '/my/player/%s/consent/third-party' % player.id,
        }

    # ------------------------------------------------------------------
    # Capture (hand-over, paper, verbal)
    # ------------------------------------------------------------------
    def _sc_capture_values(self, player, mode):
        env = request.env
        patient = player.sudo()
        today = fields.Date.context_today(patient)
        version = env['sports.consent.form.version']._sc_current(today)
        holder_type = patient._sc_consent_holder_type(today)
        holder_labels = dict(env['sports.consent.record']._fields['holder_type']._description_selection(env))
        return {
            'player': player,
            'patient': player,
            'mode': mode,
            'version': version.sudo(),
            'purposes': patient._sc_consent_purposes_asked(version, today),
            'holder_type': holder_type,
            'holder_label': holder_labels.get(holder_type, ''),
            'holder_name': patient.name if holder_type == 'athlete' else '',
            'age': sc_age_on(patient.date_of_birth, today),
            'save_url': '/my/player/%s/consent/save' % player.id,
            'back_url': self._sc_consent_tab_url(player),
            'page_name': 'my_player_consent',
        }

    @http.route(['/my/player/<int:player_id>/consent/collect'], type='http', auth='user',
                website=True, multilang=False, sitemap=False)
    def sc_consent_collect(self, player_id, **kw):
        """The hand-over view (the kit's slim layout, no navigation, no
        other player data)."""
        try:
            player = self._sc_consent_player(player_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        values = self._sc_capture_values(player, 'collect')
        if not values['holder_type'] or not values['version']:
            return request.redirect(self._sc_consent_tab_url(player))
        return request.render('bemade_sports_clinic.sc_consent_handover', values)

    @http.route(['/my/player/<int:player_id>/consent/<string:mode>'], type='http', auth='user',
                website=True, multilang=False, sitemap=False)
    def sc_consent_fallback(self, player_id, mode, **kw):
        """« Paper form » / « Verbal consent » (the therapist fills it)."""
        if mode not in ('paper', 'verbal'):
            raise request.not_found()
        try:
            player = self._sc_consent_player(player_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        values = self._sc_capture_values(player, mode)
        if not values['holder_type'] or not values['version']:
            return request.redirect(self._sc_consent_tab_url(player))
        values['error'] = kw.get('error') and request.env._("Please fill in all required fields.")
        return self._sc_render('bemade_sports_clinic.sc_app_consent_capture', values)

    @staticmethod
    def _sc_decode_signature(value):
        match = _DATA_URL.match((value or '').strip())
        if not match:
            return None
        try:
            raw = base64.b64decode(match.group('data'), validate=False)
        except (binascii.Error, ValueError):
            return None
        if not raw.startswith(b'\x89PNG') or len(raw) > MAX_SIGNATURE_BYTES:
            return None
        return base64.b64encode(raw)

    @http.route(['/my/player/<int:player_id>/consent/save'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_consent_save(self, player_id, **post):
        env = request.env
        wants_json = self._sc_wants_json()

        def fail(message, status=400):
            if wants_json:
                return request.make_json_response({'ok': False, 'error': message}, status=status)
            request.session['notification'] = {'type': 'danger', 'title': '', 'message': message,
                                               'sticky': False}
            mode = post.get('mode') if post.get('mode') in ('paper', 'verbal') else None
            url = ('/my/player/%s/consent/%s' % (player_id, mode)) if mode else '/my/player?player_id=%s&tab=consent' % player_id
            return request.redirect(url)

        try:
            player = self._sc_consent_player(player_id)
        except (AccessError, MissingError):
            return fail(env._("You do not have permission to do this."), status=403)
        mode = post.get('mode')
        channel = CAPTURE_MODES.get(mode)
        if not channel:
            return fail(env._("Please fill in all required fields."))
        patient = player.sudo()
        today = fields.Date.context_today(patient)
        holder_type = patient._sc_consent_holder_type(today)
        if not holder_type:
            return fail(env._("Enter the player's date of birth before recording a consent: "
                              "it decides who gives it."))
        Version = env['sports.consent.form.version']
        version = Version.sudo().browse(self._int_or_none(post.get('version_id')) or 0).exists()
        if not version:
            version = Version._sc_current(today)
        holder_name = (post.get('holder_name') or '').strip()
        relationship = (post.get('holder_relationship') or '').strip()
        if not holder_name or (holder_type == 'parent_guardian' and not relationship):
            return fail(env._("Enter the name of the person who consents (and their relationship)."))
        vals = {
            'patient_id': player.id,
            'form_version_id': version.id,
            'holder_type': holder_type,
            'holder_name': holder_name,
            'holder_relationship': relationship or False,
            'channel': channel,
            'line_ids': [
                Command.create({'purpose_id': purpose.id,
                                'decision': 'given' if post.get('purpose_%s' % purpose.id) else 'refused'})
                for purpose in patient._sc_consent_purposes_asked(version, today)
            ],
        }
        if mode == 'collect':
            signature = self._sc_decode_signature(post.get('signature'))
            if not signature:
                return fail(env._("Please sign in the box."))
            vals['signature'] = signature
        elif mode == 'paper':
            upload = request.httprequest.files.get('document')
            data = upload.read() if upload else b''
            if not data:
                return fail(env._("Please choose a file."))
            if len(data) > MAX_DOCUMENT_BYTES:
                return fail(env._("The file is too large (10 MB maximum)."))
            vals['document'] = base64.b64encode(data)
            vals['document_name'] = upload.filename or 'consent'
        else:  # verbal
            if not post.get('attest'):
                return fail(env._("Please confirm the attestation."))
            note = (post.get('attestation') or '').strip()
            vals['attestation'] = env._(
                "Verbal consent attested by %(user)s.", user=env.user.name) + (
                ('\n' + note) if note else '')
        try:
            env['sports.consent.record'].create(vals)
        except (ValidationError, UserError, AccessError) as error:
            return fail(str(error.args[0] if error.args else error))
        message = env._("Consent recorded. Thank you.")
        if wants_json:
            return request.make_json_response({
                'ok': True, 'message': message, 'redirect': self._sc_consent_tab_url(player)})
        return self._sc_consent_back(player, message)

    # ------------------------------------------------------------------
    # Withdrawal
    # ------------------------------------------------------------------
    @http.route(['/my/player/<int:player_id>/consent/withdraw'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_consent_withdraw(self, player_id, **post):
        env = request.env
        try:
            player = self._sc_consent_player(player_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        latest = player.sudo()._sc_latest_consent()
        if not latest:
            return self._sc_consent_back(player, env._("There is no consent to withdraw."), 'danger')
        purpose_id = self._int_or_none(post.get('purpose_id'))
        channel = post.get('channel') if post.get('channel') in WITHDRAW_CHANNELS else 'therapist_device'
        try:
            env['sports.consent.withdrawal'].create({
                'record_id': latest.id,
                'purpose_id': purpose_id or False,
                'channel': channel,
                'note': (post.get('note') or '').strip() or False,
            })
        except (ValidationError, UserError, AccessError) as error:
            return self._sc_consent_back(player, str(error.args[0] if error.args else error), 'danger')
        return self._sc_consent_back(player, env._("Withdrawal recorded. It applies at once."))

    # ------------------------------------------------------------------
    # Third parties
    # ------------------------------------------------------------------
    @http.route(['/my/player/<int:player_id>/consent/third-party'], type='http', auth='user',
                website=True, methods=['GET'], multilang=False, sitemap=False)
    def sc_consent_third_party(self, player_id, **kw):
        try:
            player = self._sc_consent_player(player_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        env = request.env
        patient = player.sudo()
        today = fields.Date.context_today(patient)
        holder_type = patient._sc_consent_holder_type(today)
        if not holder_type:
            return request.redirect(self._sc_consent_tab_url(player))
        holder_labels = dict(env['sports.consent.record']._fields['holder_type']._description_selection(env))
        channel_labels = dict(env['sports.consent.record']._fields['channel']._description_selection(env))
        return self._sc_render('bemade_sports_clinic.sc_app_consent_third_party', {
            'player': player,
            'patient': player,
            'holder_type': holder_type,
            'holder_label': holder_labels.get(holder_type, ''),
            'holder_name': patient.name if holder_type == 'athlete' else '',
            'injuries': [(i.id, i.diagnosis or env._("Injury")) for i in patient.injury_ids
                         if i.stage != 'resolved'],
            'channels': [(key, channel_labels[key]) for key in WITHDRAW_CHANNELS],
            'save_url': '/my/player/%s/consent/third-party/save' % player.id,
            'back_url': self._sc_consent_tab_url(player),
            'page_name': 'my_player_consent',
        })

    @http.route(['/my/player/<int:player_id>/consent/third-party/save'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_consent_third_party_save(self, player_id, **post):
        env = request.env
        try:
            player = self._sc_consent_player(player_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        patient = player.sudo()
        holder_type = patient._sc_consent_holder_type()
        required = ('recipient_name', 'recipient_profession', 'shared_info', 'purpose', 'holder_name')
        if not holder_type or any(not (post.get(key) or '').strip() for key in required) or (
                holder_type == 'parent_guardian' and not (post.get('holder_relationship') or '').strip()):
            request.session['notification'] = {
                'type': 'danger', 'title': '', 'sticky': False,
                'message': env._("Please fill in all required fields.")}
            return request.redirect('/my/player/%s/consent/third-party' % player.id)
        injury_id = self._int_or_none(post.get('injury_id'))
        injury = patient.injury_ids.filtered(lambda i: i.id == injury_id)[:1]
        try:
            expires_on = fields.Date.to_date(post.get('expires_on') or None)
        except ValueError:
            expires_on = False
        try:
            env['sports.consent.third_party'].create({
                'patient_id': player.id,
                'injury_id': injury.id or False,
                'recipient_name': post['recipient_name'].strip(),
                'recipient_profession': post['recipient_profession'].strip(),
                'shared_info': post['shared_info'].strip(),
                'purpose': post['purpose'].strip(),
                'holder_type': holder_type,
                'holder_name': post['holder_name'].strip(),
                'holder_relationship': (post.get('holder_relationship') or '').strip() or False,
                'channel': post.get('channel') if post.get('channel') in WITHDRAW_CHANNELS else 'therapist_device',
                'expires_on': expires_on or False,
            })
        except (ValidationError, UserError, AccessError) as error:
            return self._sc_consent_back(player, str(error.args[0] if error.args else error), 'danger')
        return self._sc_consent_back(player, env._("Third-party consent recorded."))

    @http.route(['/my/consent/third-party/<int:consent_id>/withdraw'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_consent_third_party_withdraw(self, consent_id, **post):
        env = request.env
        consent = env['sports.consent.third_party'].sudo().browse(consent_id).exists()
        if not consent:
            raise request.not_found()
        try:
            player = self._sc_consent_player(consent.patient_id.id)
        except AccessError:
            return self._sc_refused()
        try:
            env['sports.consent.third_party'].browse(consent.id).action_sc_withdraw()
        except (UserError, AccessError) as error:
            return self._sc_consent_back(player, str(error.args[0] if error.args else error), 'danger')
        return self._sc_consent_back(player, env._("Withdrawal recorded. It applies at once."))
