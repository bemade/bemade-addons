# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1231: the player's and the parent's pages in the client app
(``models/sc_family.py``, ``models/sc_client_app.py``).

* The client home (``/my/home``) gets, for a family account: a child
  switcher (a parent of several children), « Mon statut » (the
  availability only), « Étape en cours » (an empty extension point:
  ``_sc_family_step_values``, filled by #1534), « À faire » (the to-dos
  assigned to the account about that player) and the consent state.
* « Consentements » (``/my/family/consents``): the state per purpose, the
  history (dates, channel, holder; no signature), « Donner / Renouveler »
  (the #1816 hand-over form, self-served: channel ``portal``) and the
  withdrawal (with a confirmation). Only the holder for the athlete's age
  acts: the athlete 14 and over, a parent under 14. A parent of a 14–17
  year-old (with the athlete's consent) only sees.

Least privilege: a family account has no ORM access to any clinic model
(``ir.model.access._get_allowed_models``). Every value below is read with
sudo AFTER the identity check (``res.users._sc_family_relation``, on every
request), from an explicit allowlist: name, availability label, consent
statuses, to-do summaries and dates. Never a note, an injury, a document,
a contact or the training text.
"""
from odoo import Command, fields, http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request

from odoo.addons.bemade_portal_kit.tools import pk_format_date

from .app_client import AppClientPortal
from .consent_portal import ConsentPortal
from ..models.consent import sc_age_on, sc_holder_type_for
from ..models.sc_app_nav import SC_APP

FAMILY_CONSENTS_TEMPLATE = 'bemade_sports_clinic.sc_family_consents'
FAMILY_STAFF_HOME_TEMPLATE = 'bemade_sports_clinic.sc_family_staff_home'
FAMILY_STAFF_HOME_URL = '/my/family'
FAMILY_SESSION_PLAYER = 'sc_family_player'
FAMILY_CONSENTS_URL = '/my/family/consents'
STATUS_TONES = {'given': 'green', 'refused': 'red', 'withdrawn': 'red', 'expired': 'yellow',
                'none': 'yellow'}
STATE_TONES = {'valid': 'green', 'partial': 'yellow', 'to_renew': 'red', 'missing': 'red'}


class AppFamilyPortal(AppClientPortal):

    # ------------------------------------------------------------------
    # Identity
    # ------------------------------------------------------------------
    @staticmethod
    def _sc_family_players():
        user = request.env.user
        if user._is_public() or not user.share:
            return request.env['sports.patient'].sudo()
        return user._sc_family_player_ids()

    def _sc_family_selected(self, player_id=None):
        """The player shown (``?player=``, else the session's, else the
        first one) among the account's players; empty when none."""
        players = self._sc_family_players()
        if not players:
            return players, players
        wanted = player_id or request.session.get(FAMILY_SESSION_PLAYER)
        try:
            wanted = int(wanted or 0)
        except (TypeError, ValueError):
            wanted = 0
        chosen = players.filtered(lambda p: p.id == wanted)[:1] or players[:1]
        request.session[FAMILY_SESSION_PLAYER] = chosen.id
        return players, chosen

    def _sc_family_player(self, player_id):
        """The player ``player_id`` if the account sees it today; else 404."""
        players = self._sc_family_players()
        player = players.filtered(lambda p: p.id == player_id)
        if not player:
            raise request.not_found()
        return player

    @staticmethod
    def _sc_family_can_act(player):
        """The account is the holder of the consent today: the athlete
        (14 and over), or a parent (under 14)."""
        user = request.env.user
        relation = user._sc_family_relation(player)
        holder = sc_holder_type_for(player.sudo().date_of_birth, fields.Date.context_today(user))
        return bool(relation and holder and (
            (relation == 'player' and holder == 'athlete')
            or (relation == 'parent' and holder == 'parent_guardian')))

    def _sc_family_switcher(self, players, chosen, base_url):
        return [{
            'id': p.id, 'name': p.first_name or p.name or '',
            'url': '%s?player=%s' % (base_url, p.id), 'current': p == chosen,
        } for p in players] if len(players) > 1 else []

    # ------------------------------------------------------------------
    # Home
    # ------------------------------------------------------------------
    def _sc_family_step_values(self, player):
        """« Étape en cours »: the current return-to-learn / return-to-play
        step and its instructions. Extension point for #1534; ``None`` =
        no step (the card shows its empty state)."""
        return None

    def _sc_family_todos(self, player):
        """The open to-dos assigned to the account about ``player``
        (summary and due date only)."""
        user = request.env.user
        activities = request.env['mail.activity'].sudo().search([
            ('user_id', '=', user.id), ('res_model', '=', 'sports.patient'),
            ('res_id', '=', player.id)], order='date_deadline asc, id asc', limit=20)
        today = fields.Date.context_today(user)
        return [{
            'summary': act.summary or act.activity_type_id.name or '',
            'due': pk_format_date(request.env, act.date_deadline) if act.date_deadline else '',
            'overdue': bool(act.date_deadline and act.date_deadline < today),
        } for act in activities]

    @staticmethod
    def _sc_family_in_staff_app():
        """The account is served in the STAFF app (a staff member who is
        also a parent, owner review 2026-12-19)."""
        return request.env['portal.kit']._pk_current_app() == SC_APP

    def _sc_family_home(self, player_id=None, base_url='/my/home'):
        players, chosen = self._sc_family_selected(player_id)
        if not players:
            return {}
        env = request.env
        patient = chosen.sudo()
        today = fields.Date.context_today(env.user)
        state = patient._sc_consent_state_on(today)
        state_labels = dict(patient._fields['consent_state']._description_selection(env))
        return {
            'sc_family': {
                'children': self._sc_family_switcher(players, chosen, base_url),
                'name': patient.name or '',
                'relation': env.user._sc_family_relation(patient),
                'available': patient.match_status == 'yes',
                'availability': patient._sc_availability_label(),
                'step': self._sc_family_step_values(patient),
                'todos': self._sc_family_todos(patient),
                'consent_state': state,
                'consent_label': state_labels.get(state, ''),
                'consent_tone': STATE_TONES.get(state, 'ghost'),
                'consents_url': '%s?player=%s' % (FAMILY_CONSENTS_URL, patient.id),
            },
        }

    def _sc_client_home_values(self):
        values = super()._sc_client_home_values()
        values.update(self._sc_family_home(request.params.get('player')))
        return values

    # ------------------------------------------------------------------
    # « Ma famille » (the staff app; owner review 2026-12-19)
    # ------------------------------------------------------------------
    @http.route([FAMILY_STAFF_HOME_URL], type='http', auth='user', website=True, multilang=False,
                sitemap=False, methods=['GET'])
    def sc_family_staff_home(self, player=None, **kw):
        """The family home of a staff member who is also a parent, in the
        staff app: the same cards as the client home, read through the
        family allowlist (``_sc_family_home``: sudo after the identity
        check), never through the staff access. A family-only account has
        them on its own home."""
        if not self._sc_family_in_staff_app():
            return request.redirect('/my/home')
        values = {'page_name': 'sc_family_staff_home'}
        values.update(self._sc_family_home(player, base_url=FAMILY_STAFF_HOME_URL))
        return self._pk_page(FAMILY_STAFF_HOME_TEMPLATE, values)

    # ------------------------------------------------------------------
    # « Consentements »
    # ------------------------------------------------------------------
    def _sc_family_consent_values(self, player):
        env = request.env
        patient = player.sudo()
        today = fields.Date.context_today(env.user)
        status_labels = {
            'given': env._("Given"), 'refused': env._("Declined"), 'withdrawn': env._("Withdrawn"),
            'expired': env._("Lapsed"), 'none': env._("Not collected"),
        }
        Version = env['sports.consent.form.version']
        version = Version._sc_current(today)
        latest = patient._sc_latest_consent(today)
        asked = patient._sc_consent_purposes_asked(latest.form_version_id or version, today)
        state = patient._sc_consent_state_on(today)
        state_labels = dict(patient._fields['consent_state']._description_selection(env))
        channels = dict(env['sports.consent.record']._fields['channel']._description_selection(env))
        purposes = []
        for purpose in asked:
            status = patient._sc_consent_status(purpose.code, today)
            purposes.append({'name': purpose.name, 'description': purpose.description or '',
                             'status': status, 'label': status_labels[status],
                             'tone': STATUS_TONES[status]})
        withdraw = []
        if latest:
            given = latest.line_ids.filtered(lambda line: line.decision == 'given')
            withdrawn = latest.withdrawal_ids
            if given and not withdrawn.filtered(lambda w: not w.purpose_id):
                withdraw.append(('', env._("Every purpose")))
                withdraw += [(str(line.purpose_id.id), line.purpose_id.name) for line in given
                             if line.purpose_id not in withdrawn.purpose_id]
        can_act = self._sc_family_can_act(patient)
        return {
            'player_id': patient.id,
            'name': patient.name or '',
            'state': state,
            'state_label': state_labels.get(state, ''),
            'state_tone': STATE_TONES.get(state, 'ghost'),
            'valid_until': pk_format_date(env, latest.valid_until) if latest else '',
            'purposes': purposes,
            'history': [{
                'when': pk_format_date(env, record.given_at),
                'channel': channels.get(record.channel, ''),
                'holder': record.holder_name or '',
                'withdrawals': len(record.withdrawal_ids),
            } for record in patient.consent_record_ids[:10]],
            'can_act': can_act,
            'has_form': bool(version) and bool(patient.date_of_birth),
            'give_url': '/my/family/consents/%s/give' % patient.id,
            'withdraw_url': '/my/family/consents/%s/withdraw' % patient.id,
            'withdraw_options': withdraw if can_act else [],
        }

    @http.route([FAMILY_CONSENTS_URL], type='http', auth='user', website=True, multilang=False,
                sitemap=False, methods=['GET'])
    def sc_family_consents(self, player=None, **kw):
        players, chosen = self._sc_family_selected(player)
        values = {
            'page_name': 'sc_family_consents',
            'sc_family_children': self._sc_family_switcher(players, chosen, FAMILY_CONSENTS_URL),
            'sc_family_consent': self._sc_family_consent_values(chosen) if chosen else False,
        }
        if self._sc_family_in_staff_app():
            # A staff-parent: the page sits under « Ma famille ».
            values['sc_family_nav'] = 'family'
        return self._pk_page(FAMILY_CONSENTS_TEMPLATE, values)

    def _sc_family_back(self, player, message, kind='success'):
        request.session['notification'] = {'type': kind, 'title': '', 'message': message, 'sticky': False}
        return request.redirect('%s?player=%s' % (FAMILY_CONSENTS_URL, player.id))

    def _sc_family_holder(self, player):
        """``(holder_type, label, name, relationship)`` for a self-served
        consent of ``player`` by the account."""
        env = request.env
        patient = player.sudo()
        today = fields.Date.context_today(env.user)
        holder = patient._sc_consent_holder_type(today)
        labels = dict(env['sports.consent.record']._fields['holder_type']._description_selection(env))
        if holder == 'athlete':
            return holder, labels.get(holder, ''), patient.name or '', ''
        contact = env.user._sc_family_contact(patient)
        relationship = dict(contact._fields['contact_type']._description_selection(env)).get(
            contact.contact_type, '') if contact else ''
        return holder, labels.get(holder, ''), env.user.partner_id.name or '', relationship

    @http.route(['/my/family/consents/<int:player_id>/give'], type='http', auth='user', website=True,
                multilang=False, sitemap=False, methods=['GET'])
    def sc_family_consent_give(self, player_id, **kw):
        """The #1816 form, self-served (no « hand back to the therapist »)."""
        player = self._sc_family_player(player_id)
        if not self._sc_family_can_act(player):
            return self._sc_family_back(player, request.env._("Only the person who gives the consent can do this."),
                                        'danger')
        patient = player.sudo()
        today = fields.Date.context_today(request.env.user)
        version = request.env['sports.consent.form.version']._sc_current(today)
        if not version:
            raise request.not_found()
        holder, label, name, relationship = self._sc_family_holder(patient)
        back = '%s?player=%s' % (FAMILY_CONSENTS_URL, patient.id)
        return request.render('bemade_sports_clinic.sc_consent_handover', {
            'player': patient, 'patient': patient, 'mode': 'collect', 'version': version.sudo(),
            'purposes': patient._sc_consent_purposes_asked(version, today),
            'holder_type': holder, 'holder_label': label, 'holder_name': name,
            'holder_relationship': relationship,
            'age': sc_age_on(patient.date_of_birth, today),
            'save_url': '/my/family/consents/%s/save' % patient.id,
            'back_url': back, 'sc_self_served': True, 'page_name': 'sc_family_consents',
        })

    @http.route(['/my/family/consents/<int:player_id>/save'], type='http', auth='user', website=True,
                multilang=False, sitemap=False, methods=['POST'])
    def sc_family_consent_save(self, player_id, **post):
        env = request.env

        def answer(ok, message, status=200):
            if post.get('ajax') == '1':
                payload = {'ok': ok, ('message' if ok else 'error'): message}
                if ok:
                    payload['redirect'] = '%s?player=%s' % (FAMILY_CONSENTS_URL, player_id)
                return request.make_json_response(payload, status=status)
            request.session['notification'] = {'type': 'success' if ok else 'danger', 'title': '',
                                               'message': message, 'sticky': False}
            return request.redirect('%s?player=%s' % (FAMILY_CONSENTS_URL, player_id))

        player = self._sc_family_player(player_id)
        if not self._sc_family_can_act(player):
            return answer(False, env._("Only the person who gives the consent can do this."), 403)
        patient = player.sudo()
        today = fields.Date.context_today(env.user)
        holder, _label, name, relationship = self._sc_family_holder(patient)
        Version = env['sports.consent.form.version'].sudo()
        version = Version.browse(self._int_or_none(post.get('version_id')) or 0).exists()
        if not version or not version.active:
            version = Version._sc_current(today)
        if holder == 'parent_guardian':
            name = (post.get('holder_name') or '').strip() or name
            relationship = (post.get('holder_relationship') or '').strip() or relationship
            if not name or not relationship:
                return answer(False, env._("Enter the name of the person who consents (and their relationship)."), 400)
        signature = ConsentPortal._sc_decode_signature(post.get('signature'))
        if not signature:
            return answer(False, env._("Please sign in the box."), 400)
        vals = {
            'patient_id': patient.id, 'form_version_id': version.id, 'holder_type': holder,
            'holder_name': name, 'holder_relationship': relationship or False,
            'channel': 'portal', 'recorded_by_id': env.user.id, 'signature': signature,
            'line_ids': [Command.create({
                'purpose_id': purpose.id,
                'decision': 'given' if post.get('purpose_%s' % purpose.id) else 'refused'})
                for purpose in patient._sc_consent_purposes_asked(version, today)],
        }
        try:
            with env.cr.savepoint():
                env['sports.consent.record'].sudo().create(vals)
        except (ValidationError, UserError) as error:
            return answer(False, str(error.args[0] if error.args else error), 400)
        return answer(True, env._("Consent recorded. Thank you."))

    @http.route(['/my/family/consents/<int:player_id>/withdraw'], type='http', auth='user', website=True,
                multilang=False, sitemap=False, methods=['POST'])
    def sc_family_consent_withdraw(self, player_id, **post):
        env = request.env
        player = self._sc_family_player(player_id)
        if not self._sc_family_can_act(player):
            return self._sc_family_back(player, env._("Only the person who gives the consent can do this."),
                                        'danger')
        if not post.get('confirm'):
            return self._sc_family_back(player, env._("Please confirm the withdrawal."), 'danger')
        patient = player.sudo()
        latest = patient._sc_latest_consent()
        if not latest:
            return self._sc_family_back(player, env._("There is no consent to withdraw."), 'danger')
        purpose_id = self._int_or_none(post.get('purpose_id'))
        try:
            with env.cr.savepoint():
                env['sports.consent.withdrawal'].sudo().create({
                    'record_id': latest.id, 'purpose_id': purpose_id or False,
                    'channel': 'portal', 'recorded_by_id': env.user.id,
                    'note': (post.get('note') or '').strip() or False,
                })
        except (ValidationError, UserError) as error:
            return self._sc_family_back(player, str(error.args[0] if error.args else error), 'danger')
        return self._sc_family_back(player, env._("Withdrawal recorded. It applies at once."))

    @staticmethod
    def _int_or_none(value):
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
