# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1836: collecting the consent remotely, without an account.

Two channels on the #1816 consent engine, plus a matching queue. They
follow the clinic kiosk's privacy rules (#1397 / #1433): the public pages
never show a roster, a name, or whether a name or a date of birth exists.

* ``sports.consent.team.link`` — one link per team and season (the team's
  QR code). Its token is derived from ``database.secret`` and a random
  nonce, so it can be shown again (the poster). Only its hash is stored.
  Anybody holding the link types the athlete's name and date of birth:
  an exact normalized match on ONE player of the team records the
  consent; anything else goes to the matching queue. No player is ever
  created.
* ``sports.consent.link`` — a personal link: one player, one recipient (the
  athlete 14 and over, or a parent contact under 14), single use, expires
  after 7 days (``bemade_sports_clinic.consent_link_days``). It is shown or
  e-mailed once: only its hash is stored. The athlete's date of birth is
  checked first (3 tries, then the link is locked). Each open is logged
  (``sports.consent.link.access``: ids and an IP hash only). It can be
  revoked, or reported as sent by mistake (an incident, logged).
* ``sports.consent.submission`` — a team-link form that matched no player:
  the therapists match it with a player (the consent then gets the
  submission's time and signature) or reject it. Pending submissions older
  than 60 days are purged.

#1231 hook: after a personal-link consent, a single-use claim token bound
to the player and the holder (``_sc_claim_check`` / ``_sc_claim_consume``);
« Create my account » shows only when ``bemade_sports_clinic.
consent_account_claim`` is set.
"""
import hashlib
import logging
import secrets
from datetime import timedelta

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import str2bool
from odoo.tools.misc import hmac as odoo_hmac

from .consent import (
    DEFAULT_RENEWAL_DAY, DEFAULT_RENEWAL_MONTH, _safe_date, sc_age_on, sc_holder_type_for,
    sc_next_renewal)

_logger = logging.getLogger(__name__)

LINK_DAYS_PARAM = 'bemade_sports_clinic.consent_link_days'
LINK_DAYS_DEFAULT = 7
ACCOUNT_CLAIM_PARAM = 'bemade_sports_clinic.consent_account_claim'
# Wrong dates of birth before a personal link is locked for good.
DOB_MAX_FAILURES = 3
# Pending submissions are purged after this many days.
SUBMISSION_PURGE_DAYS = 60
# Days before the renewal day / the coach deadline the head therapist is reminded.
REMINDER_DAYS = (30, 7)
# The parent contacts who may receive the personal link of an athlete under 14.
PARENT_CONTACT_TYPES = ('mother', 'father')
TEAM_TOKEN_SCOPE = 'bemade_sports_clinic.consent_team_link'
TYPED_MAXLEN = 80


def sc_hash(value):
    return hashlib.sha256((value or '').encode('utf-8')).hexdigest()


def sc_ip_hash(env, ip):
    """A keyed hash of the client IP (the logs never hold the IP itself)."""
    return odoo_hmac(env(su=True), 'bemade_sports_clinic.consent_ip', ip or '')[:32]


def sc_clean(text):
    return ' '.join((text or '').split())[:TYPED_MAXLEN]


class SportsConsentTeamLink(models.Model):
    _name = 'sports.consent.team.link'
    _description = 'Team consent link (QR code)'
    _order = 'create_date desc, id desc'
    _rec_name = 'team_id'

    team_id = fields.Many2one('sports.team', string='Team', required=True, ondelete='cascade', index=True)
    nonce = fields.Char(required=True, copy=False, groups='base.group_system')
    token_hash = fields.Char(required=True, copy=False, index=True, groups='base.group_system')
    valid_until = fields.Date(string='Valid until', required=True)
    active = fields.Boolean(default=True)
    created_by_id = fields.Many2one('res.users', string='Created by', required=True,
                                    default=lambda self: self.env.user, ondelete='restrict')
    disabled_at = fields.Datetime(string='Disabled on')
    disabled_by_id = fields.Many2one('res.users', string='Disabled by', ondelete='set null')
    submission_ids = fields.One2many('sports.consent.submission', 'team_link_id', string='Unmatched forms')

    # ------------------------------------------------------------------
    # Issue / find
    # ------------------------------------------------------------------
    @api.model
    def _sc_season_end(self, team, on_date=None):
        """The last day of the season of ``team``'s organization."""
        on_date = on_date or fields.Date.context_today(self)
        org = team.sudo().parent_id
        month = org.consent_renewal_month or DEFAULT_RENEWAL_MONTH
        day = org.consent_renewal_day or DEFAULT_RENEWAL_DAY
        return sc_next_renewal(on_date, month, day) - timedelta(days=1)

    @api.model
    def _sc_issue(self, team, user):
        """A new link for ``team`` (the previous one stops working)."""
        Link = self.sudo()
        Link._sc_current_for(team)._sc_disable(user)
        nonce = secrets.token_hex(16)
        token = Link._sc_token_from(nonce)
        return Link.create({
            'team_id': team.id,
            'nonce': nonce,
            'token_hash': sc_hash(token),
            'valid_until': self._sc_season_end(team),
            'created_by_id': user.id,
        })

    @api.model
    def _sc_token_from(self, nonce):
        return odoo_hmac(self.env(su=True), TEAM_TOKEN_SCOPE, nonce)[:40]

    def _sc_token(self):
        self.ensure_one()
        return self._sc_token_from(self.sudo().nonce)

    def _sc_url(self):
        self.ensure_one()
        return '%s/consent/t/%s' % (self.get_base_url(), self._sc_token())

    def _sc_qr_data_uri(self, size=320):
        """The QR code of the link, inline (the token never reaches a
        barcode URL in the access logs)."""
        import base64
        png = self.env['ir.actions.report'].barcode('QR', self._sc_url(), width=size, height=size)
        return 'data:image/png;base64,' + base64.b64encode(png).decode()

    @api.model
    def _sc_current_for(self, team):
        return self.sudo().search([('team_id', '=', team.id)], limit=1)

    @api.model
    def _sc_find(self, token):
        """The live link for ``token`` (empty: unknown, disabled or past its
        season)."""
        if not token or len(token) > 128:
            return self.browse()
        return self.sudo().search([
            ('token_hash', '=', sc_hash(token)),
            ('valid_until', '>=', fields.Date.context_today(self)),
        ], limit=1)

    def _sc_disable(self, user):
        if self:
            self.sudo().write({'active': False, 'disabled_at': fields.Datetime.now(),
                               'disabled_by_id': user.id})

    # ------------------------------------------------------------------
    # A submission (public, already rate limited and validated)
    # ------------------------------------------------------------------
    def _sc_submit(self, values):
        """Record the consent of the ONE player of the team with this name
        and date of birth, or queue the form. Returns True when a player
        matched (never shown to the visitor).

        ``values``: first_name, last_name, date_of_birth (date), holder_name,
        holder_relationship, purposes ({purpose_id: bool}), signature (b64),
        ip.
        """
        self.ensure_one()
        link = self.sudo()
        env = self.env
        Patient = env['sports.patient'].sudo()
        dob = fields.Date.to_date(values['date_of_birth'])
        now = fields.Datetime.now()
        candidates = link.team_id.with_context(active_test=True).patient_ids.filtered(
            lambda p: p.date_of_birth == dob
            and Patient._kiosk_normalize(p.first_name) == Patient._kiosk_normalize(values['first_name'])
            and Patient._kiosk_normalize(p.last_name) == Patient._kiosk_normalize(values['last_name']))
        version = env['sports.consent.form.version']._sc_current(now.date())
        if len(candidates) == 1:
            record = env['sports.consent.record'].sudo().create(sc_record_vals(
                env, candidates, version, now, values, 'team_qr', link.created_by_id))
            _logger.info("consent team link %s: consent %s recorded", link.id, record.id)
            return True
        submission = env['sports.consent.submission'].sudo().create({
            'team_id': link.team_id.id,
            'team_link_id': link.id,
            'first_name': sc_clean(values['first_name']),
            'last_name': sc_clean(values['last_name']),
            'date_of_birth': dob,
            'holder_type': sc_holder_type_for(dob, now.date()),
            'holder_name': sc_clean(values.get('holder_name')),
            'holder_relationship': sc_clean(values.get('holder_relationship')) or False,
            'form_version_id': version.id,
            'asked_purpose_ids': [Command.set(list(values['purposes']))],
            'given_purpose_ids': [Command.set([pid for pid, given in values['purposes'].items() if given])],
            'signature': values['signature'],
            'submitted_at': now,
            'ip_hash': sc_ip_hash(env, values.get('ip')),
        })
        _logger.info("consent team link %s: queued (submission %s)", link.id, submission.id)
        return False


def sc_record_vals(env, patient, version, given_at, values, channel, user):
    """The ``sports.consent.record`` values of a public form for ``patient``
    (decisions for the purposes asked at the athlete's age on file)."""
    on_date = given_at.date()
    holder_type = sc_holder_type_for(patient.date_of_birth, on_date)
    asked = patient._sc_consent_purposes_asked(version, on_date)
    purposes = values.get('purposes') or {}
    athlete_name = '%s %s' % (patient.first_name or '', patient.last_name or '')
    holder_name = sc_clean(values.get('holder_name')) if holder_type == 'parent_guardian' else (
        sc_clean(values.get('holder_name')) or sc_clean(athlete_name))
    return {
        'patient_id': patient.id,
        'form_version_id': version.id,
        'given_at': given_at,
        'holder_type': holder_type,
        'holder_name': holder_name,
        'holder_relationship': (sc_clean(values.get('holder_relationship')) or False)
        if holder_type == 'parent_guardian' else False,
        'channel': channel,
        'recorded_by_id': user.id,
        'signature': values['signature'],
        'line_ids': [Command.create({
            'purpose_id': purpose.id,
            'decision': 'given' if purposes.get(purpose.id) else 'refused',
        }) for purpose in asked],
    }


class SportsConsentSubmission(models.Model):
    _name = 'sports.consent.submission'
    _description = 'Consent form to match'
    _order = 'submitted_at desc, id desc'
    _rec_name = 'last_name'

    team_id = fields.Many2one('sports.team', string='Team', required=True, ondelete='cascade', index=True)
    team_link_id = fields.Many2one('sports.consent.team.link', string='Team link', ondelete='set null')
    first_name = fields.Char(string='First name (typed)', required=True)
    last_name = fields.Char(string='Last name (typed)', required=True)
    date_of_birth = fields.Date(string='Date of birth (typed)', required=True)
    holder_type = fields.Selection([('athlete', 'Athlete'), ('parent_guardian', 'Parent or guardian')],
                                   string='Given by')
    holder_name = fields.Char(string='Name of the person who consents')
    holder_relationship = fields.Char(string='Relationship to the athlete')
    form_version_id = fields.Many2one('sports.consent.form.version', string='Form version',
                                      required=True, ondelete='restrict')
    asked_purpose_ids = fields.Many2many('sports.consent.purpose', 'sports_consent_submission_asked_rel',
                                         'submission_id', 'purpose_id', string='Purposes asked')
    given_purpose_ids = fields.Many2many('sports.consent.purpose', 'sports_consent_submission_given_rel',
                                         'submission_id', 'purpose_id', string='Purposes given')
    signature = fields.Binary(attachment=True)
    submitted_at = fields.Datetime(string='Submitted on', required=True, default=fields.Datetime.now)
    ip_hash = fields.Char(string='IP (hash)')
    state = fields.Selection([('pending', 'To match'), ('matched', 'Matched'), ('rejected', 'Rejected')],
                             required=True, default='pending', index=True)
    patient_id = fields.Many2one('sports.patient', string='Player', ondelete='set null')
    record_id = fields.Many2one('sports.consent.record', string='Consent', ondelete='set null')
    reject_reason = fields.Char(string='Reason')
    resolved_by_id = fields.Many2one('res.users', string='Handled by', ondelete='set null')
    resolved_at = fields.Datetime(string='Handled on')

    def _sc_match(self, patient, user):
        """Record the consent on ``patient`` (a player of the submission's
        team) with the submission's time, signature and decisions."""
        self.ensure_one()
        sub = self.sudo()
        patient = patient.sudo()
        if sub.state != 'pending':
            raise UserError(self.env._("This form was already handled."))
        if sub.team_id not in patient.team_ids:
            raise ValidationError(self.env._("Choose a player of this team."))
        values = {
            'holder_name': sub.holder_name,
            'holder_relationship': sub.holder_relationship,
            'signature': sub.signature,
            'purposes': {p.id: p in sub.given_purpose_ids for p in sub.asked_purpose_ids},
        }
        record = self.env['sports.consent.record'].sudo().create(sc_record_vals(
            self.env, patient, sub.form_version_id, sub.submitted_at, values, 'team_qr', user))
        sub.write({'state': 'matched', 'patient_id': patient.id, 'record_id': record.id,
                   'resolved_by_id': user.id, 'resolved_at': fields.Datetime.now()})
        _logger.info("consent submission %s: matched (consent %s)", sub.id, record.id)
        return record

    def _sc_reject(self, reason, user):
        self.ensure_one()
        sub = self.sudo()
        if sub.state != 'pending':
            raise UserError(self.env._("This form was already handled."))
        sub.write({'state': 'rejected', 'reject_reason': sc_clean(reason) or False,
                   'resolved_by_id': user.id, 'resolved_at': fields.Datetime.now()})
        _logger.info("consent submission %s: rejected", sub.id)

    @api.model
    def _sc_pending_counts(self, teams):
        """``{team_id: count}`` of the pending submissions (one query)."""
        if not teams:
            return {}
        groups = self.sudo()._read_group(
            [('team_id', 'in', teams.ids), ('state', '=', 'pending')], ['team_id'], ['__count'])
        return {team.id: count for team, count in groups}

    @api.model
    def _cron_sc_purge(self):
        """Pending submissions untouched for 60 days are deleted (they hold
        a typed identity and a signature that matched nobody)."""
        limit = fields.Datetime.now() - timedelta(days=SUBMISSION_PURGE_DAYS)
        old = self.sudo().search([('state', '=', 'pending'), ('submitted_at', '<', limit)])
        if old:
            _logger.info("consent submissions purged after %s days: ids %s", SUBMISSION_PURGE_DAYS, old.ids)
            old.unlink()
        return True


class SportsConsentLink(models.Model):
    _name = 'sports.consent.link'
    _description = 'Personal consent link'
    _order = 'create_date desc, id desc'
    _rec_name = 'patient_id'

    patient_id = fields.Many2one('sports.patient', string='Player', required=True, ondelete='cascade', index=True)
    recipient_type = fields.Selection([('athlete', 'Athlete'), ('contact', 'Parent contact')],
                                      string='Recipient', required=True)
    contact_id = fields.Many2one('sports.patient.contact', string='Contact', ondelete='set null')
    recipient_name = fields.Char(string='Recipient name')
    recipient_email = fields.Char(string='Recipient e-mail')
    channel = fields.Selection([('email', 'E-mail'), ('copy', 'Copied link')], required=True)
    token_hash = fields.Char(required=True, copy=False, index=True, groups='base.group_system')
    expires_at = fields.Datetime(string='Expires on', required=True)
    used_at = fields.Datetime(string='Used on')
    record_id = fields.Many2one('sports.consent.record', string='Consent', ondelete='set null')
    revoked_at = fields.Datetime(string='Revoked on')
    revoked_by_id = fields.Many2one('res.users', string='Revoked by', ondelete='set null')
    revoke_reason = fields.Selection([('revoked', 'Revoked'), ('misdirected', 'Sent by mistake (incident)')],
                                     string='Revocation')
    dob_failures = fields.Integer(string='Wrong dates of birth')
    locked_at = fields.Datetime(string='Locked on')
    created_by_id = fields.Many2one('res.users', string='Sent by', required=True,
                                    default=lambda self: self.env.user, ondelete='restrict')
    claim_hash = fields.Char(copy=False, groups='base.group_system')
    claim_used_at = fields.Datetime(string='Account claimed on')
    access_ids = fields.One2many('sports.consent.link.access', 'link_id', string='Access log')
    state = fields.Selection([('active', 'Active'), ('used', 'Used'), ('expired', 'Expired'),
                              ('revoked', 'Revoked'), ('locked', 'Locked')], compute='_compute_state')

    @api.depends('used_at', 'revoked_at', 'locked_at', 'expires_at')
    def _compute_state(self):
        now = fields.Datetime.now()
        for link in self:
            if link.revoked_at:
                link.state = 'revoked'
            elif link.used_at:
                link.state = 'used'
            elif link.locked_at:
                link.state = 'locked'
            elif link.expires_at and link.expires_at < now:
                link.state = 'expired'
            else:
                link.state = 'active'

    # ------------------------------------------------------------------
    # Recipients / issue
    # ------------------------------------------------------------------
    @api.model
    def _sc_recipients(self, patient, need_email=False):
        """``[(key, label, email)]`` — who may receive the link of
        ``patient`` today: the athlete 14 and over, a parent contact under
        14. ``need_email``: only those with an e-mail."""
        patient = patient.sudo()
        holder = patient._sc_consent_holder_type()
        options = []
        if holder == 'athlete':
            name = '%s %s' % (patient.first_name or '', patient.last_name or '')
            options.append(('athlete', name.strip(), (patient.email or '').strip()))
        elif holder == 'parent_guardian':
            for contact in patient.contact_ids.filtered(lambda c: c.contact_type in PARENT_CONTACT_TYPES):
                options.append(('contact_%s' % contact.id, contact.name or '', (contact.email or '').strip()))
        if need_email:
            options = [opt for opt in options if opt[2]]
        return options

    @api.model
    def _sc_expiry_days(self):
        try:
            days = int(self.env['ir.config_parameter'].sudo().get_param(LINK_DAYS_PARAM, LINK_DAYS_DEFAULT))
        except (TypeError, ValueError):
            days = LINK_DAYS_DEFAULT
        return days if days > 0 else LINK_DAYS_DEFAULT

    @api.model
    def _sc_issue(self, patient, recipient, channel, user):
        """A personal link of ``patient`` for ``recipient`` (a key of
        ``_sc_recipients``). Returns ``(link, raw token)``; an e-mail link
        is sent at once. The raw token is never stored."""
        options = {key: (label, email) for key, label, email in self._sc_recipients(patient)}
        if recipient not in options:
            raise ValidationError(self.env._("This person cannot receive the form of this athlete."))
        if channel not in ('email', 'copy'):
            raise ValidationError(self.env._("Choose how to send the form."))
        label, email = options[recipient]
        if channel == 'email' and not email:
            raise ValidationError(self.env._("This person has no e-mail address."))
        token = secrets.token_urlsafe(32)
        contact_id = int(recipient.split('_', 1)[1]) if recipient.startswith('contact_') else False
        link = self.sudo().create({
            'patient_id': patient.id,
            'recipient_type': 'contact' if contact_id else 'athlete',
            'contact_id': contact_id,
            'recipient_name': label,
            'recipient_email': email or False,
            'channel': channel,
            'token_hash': sc_hash(token),
            'expires_at': fields.Datetime.now() + timedelta(days=self._sc_expiry_days()),
            'created_by_id': user.id,
        })
        link._sc_log('issued')
        if channel == 'email':
            link._sc_send_email(token)
        _logger.info("consent link %s issued (%s) for patient %s", link.id, channel, patient.id)
        return link, token

    def _sc_url(self, token):
        self.ensure_one()
        return '%s/consent/p/%s' % (self.get_base_url(), token)

    def _sc_send_email(self, token):
        """A generic e-mail (no clinical content, no tracking pixel)."""
        self.ensure_one()
        link = self.sudo()
        body = self.env['ir.qweb']._render('bemade_sports_clinic.sc_consent_link_email', {
            'url': link._sc_url(token),
            'days': self._sc_expiry_days(),
            'company': link.env.company,
        })
        self.env['mail.mail'].sudo().create({
            'subject': 'Formulaire de consentement / Consent form — Le Fit Crew',
            'body_html': body,
            'email_to': link.recipient_email,
            'email_from': link.env.company.email_formatted or link.env.user.email_formatted,
            'auto_delete': True,
        })

    # ------------------------------------------------------------------
    # Public side
    # ------------------------------------------------------------------
    @api.model
    def _sc_find(self, token):
        if not token or len(token) > 128:
            return self.browse()
        return self.sudo().search([('token_hash', '=', sc_hash(token))], limit=1)

    def _sc_usable(self):
        self.ensure_one()
        return self.state == 'active'

    def _sc_log(self, event, ip=None, user=None):
        self.ensure_one()
        self.env['sports.consent.link.access'].sudo().create({
            'link_id': self.id, 'event': event,
            'ip_hash': sc_ip_hash(self.env, ip) if ip else False,
            'user_id': (user or self.env.user).id,
        })

    def _sc_check_dob(self, dob, ip=None):
        """The athlete's date of birth, second check. Three misses lock the
        link for good."""
        self.ensure_one()
        link = self.sudo()
        if not link._sc_usable():
            return False
        if dob and dob == link.patient_id.date_of_birth:
            link._sc_log('dob_ok', ip)
            return True
        failures = link.dob_failures + 1
        vals = {'dob_failures': failures}
        if failures >= DOB_MAX_FAILURES:
            vals['locked_at'] = fields.Datetime.now()
        link.write(vals)
        link._sc_log('dob_locked' if failures >= DOB_MAX_FAILURES else 'dob_failed', ip)
        if failures >= DOB_MAX_FAILURES:
            _logger.info("consent link %s locked (date of birth)", link.id)
        return False

    def _sc_form_values(self):
        """What the form shows after the check: the holder, prefilled."""
        self.ensure_one()
        link = self.sudo()
        patient = link.patient_id
        holder = patient._sc_consent_holder_type()
        if holder == 'athlete':
            name = '%s %s' % (patient.first_name or '', patient.last_name or '')
        else:
            name = link.recipient_name if link.recipient_type == 'contact' else ''
        relationship = ''
        if holder == 'parent_guardian' and link.contact_id:
            relationship = dict(link.contact_id._fields['contact_type']._description_selection(
                self.env)).get(link.contact_id.contact_type, '')
        return {'holder_type': holder, 'holder_name': name.strip(), 'holder_relationship': relationship,
                'age': sc_age_on(patient.date_of_birth, fields.Date.context_today(self))}

    def _sc_submit(self, values, ip=None):
        """Record the consent (single use). Returns the record."""
        self.ensure_one()
        link = self.sudo()
        if not link._sc_usable():
            raise UserError(self.env._("This link is no longer valid."))
        now = fields.Datetime.now()
        version = self.env['sports.consent.form.version']._sc_current(now.date())
        record = self.env['sports.consent.record'].sudo().create(sc_record_vals(
            self.env, link.patient_id, version, now, values, 'individual_link', link.created_by_id))
        link.write({'used_at': now, 'record_id': record.id})
        link._sc_log('submitted', ip)
        _logger.info("consent link %s: consent %s recorded", link.id, record.id)
        return record

    def _sc_revoke(self, reason, user):
        self.ensure_one()
        link = self.sudo()
        if link.revoked_at:
            return
        link.write({'revoked_at': fields.Datetime.now(), 'revoked_by_id': user.id,
                    'revoke_reason': reason if reason in ('revoked', 'misdirected') else 'revoked'})
        link._sc_log('misdirected' if link.revoke_reason == 'misdirected' else 'revoked', user=user)
        _logger.info("consent link %s revoked (%s)", link.id, link.revoke_reason)

    # ------------------------------------------------------------------
    # #1231 hook: « Create my account »
    # ------------------------------------------------------------------
    @api.model
    def _sc_account_claim_enabled(self):
        return str2bool(self.env['ir.config_parameter'].sudo().get_param(ACCOUNT_CLAIM_PARAM, 'False') or 'False')

    def _sc_claim_issue(self):
        """A single-use claim token, bound to this link's player and holder
        (the consent it produced). Returns the raw token."""
        self.ensure_one()
        token = secrets.token_urlsafe(32)
        self.sudo().write({'claim_hash': sc_hash(token)})
        return token

    @api.model
    def _sc_claim_check(self, token):
        """The link whose claim ``token`` is still unused (empty otherwise)."""
        if not token or len(token) > 128:
            return self.browse()
        return self.sudo().search([('claim_hash', '=', sc_hash(token)), ('claim_used_at', '=', False),
                                   ('record_id', '!=', False)], limit=1)

    @api.model
    def _sc_claim_consume(self, token):
        link = self._sc_claim_check(token)
        if link:
            link.write({'claim_used_at': fields.Datetime.now()})
            link._sc_log('claimed')
        return link

    def _sc_claim_holder(self):
        """``(holder_type, holder_name)`` of the consent the claim is bound to."""
        self.ensure_one()
        record = self.sudo().record_id
        return record.holder_type, record.holder_name


class SportsConsentLinkAccess(models.Model):
    _name = 'sports.consent.link.access'
    _description = 'Personal consent link: access log'
    _order = 'at desc, id desc'

    link_id = fields.Many2one('sports.consent.link', required=True, ondelete='cascade', index=True)
    at = fields.Datetime(required=True, default=fields.Datetime.now)
    event = fields.Selection([
        ('issued', 'Issued'), ('open', 'Opened'), ('dob_ok', 'Date of birth checked'),
        ('dob_failed', 'Wrong date of birth'), ('dob_locked', 'Locked (date of birth)'),
        ('submitted', 'Consent submitted'), ('revoked', 'Revoked'),
        ('misdirected', 'Reported as sent by mistake'), ('claimed', 'Account claimed'),
    ], required=True)
    ip_hash = fields.Char(string='IP (hash)')
    user_id = fields.Many2one('res.users', string='User', ondelete='set null')


class SportsTeam(models.Model):
    _inherit = 'sports.team'

    # ------------------------------------------------------------------
    # Bulk personal links
    # ------------------------------------------------------------------
    def _sc_consent_bulk_targets(self):
        """``[(patient, recipient key)]`` — the active players whose consent
        is to collect, with an e-mail recipient and no active link."""
        self.ensure_one()
        players = self.sudo().patient_ids.filtered('active')
        to_collect = self.env['sports.patient']._sc_consent_to_collect_ids(players.ids)
        busy = set(self.env['sports.consent.link'].sudo().search([
            ('patient_id', 'in', list(to_collect)), ('used_at', '=', False), ('revoked_at', '=', False),
            ('locked_at', '=', False), ('expires_at', '>', fields.Datetime.now())]).patient_id.ids)
        targets = []
        Link = self.env['sports.consent.link']
        for patient in players.sorted(lambda p: (p.last_name or '', p.first_name or '', p.id)):
            if patient.id not in to_collect or patient.id in busy:
                continue
            options = Link._sc_recipients(patient, need_email=True)
            if options:
                targets.append((patient, options[0][0]))
        return targets

    def _sc_consent_bulk_send(self, user):
        count = 0
        for patient, recipient in self._sc_consent_bulk_targets():
            self.env['sports.consent.link']._sc_issue(patient, recipient, 'email', user)
            count += 1
        return count

    # ------------------------------------------------------------------
    # Reminders (head therapist)
    # ------------------------------------------------------------------
    @api.model
    def _cron_sc_consent_reminders(self, today=None):
        """30 and 7 days before an organization's renewal day and its coach
        deadline: one e-mail per team to its head therapist (counts only, no
        player names, never to the families)."""
        today = today or fields.Date.context_today(self)
        teams = self.sudo().search([('parent_id', '!=', False)])
        for org in teams.parent_id:
            renewal = _safe_date(today.year, org.consent_renewal_month or DEFAULT_RENEWAL_MONTH,
                                 org.consent_renewal_day or DEFAULT_RENEWAL_DAY)
            if renewal < today:
                renewal = _safe_date(today.year + 1, renewal.month, org.consent_renewal_day or DEFAULT_RENEWAL_DAY)
            kinds = []
            if (renewal - today).days in REMINDER_DAYS:
                kinds.append(('renewal', renewal))
            deadline = org.consent_coach_deadline
            if deadline and (deadline - today).days in REMINDER_DAYS:
                kinds.append(('deadline', deadline))
            for kind, target in kinds:
                for team in teams.filtered(lambda t, org=org: t.parent_id == org):
                    team._sc_consent_reminder_send(kind, target)
        return True

    def _sc_consent_reminder_counts(self, target):
        """``(missing, to_renew)`` among the team's active players: no
        consent valid on ``target`` — never recorded / recorded before."""
        self.ensure_one()
        players = self.sudo().patient_ids.filtered('active')
        if not players:
            return 0, 0
        not_valid = self.env['sports.patient']._sc_consent_to_collect_ids(players.ids, target)
        self.env['sports.consent.record'].flush_model(['patient_id'])
        self.env.cr.execute("SELECT DISTINCT patient_id FROM sports_consent_record WHERE patient_id = ANY(%s)",
                            [list(not_valid) or [0]])
        ever = {row[0] for row in self.env.cr.fetchall()}
        return len(not_valid - ever), len(not_valid & ever)

    def _sc_consent_reminder_send(self, kind, target):
        self.ensure_one()
        team = self.sudo()
        heads = team.staff_ids.filtered(lambda s: s.role == 'head_therapist').partner_id
        emails = [p.email for p in heads if p.email]
        if not emails:
            return False
        missing, to_renew = team._sc_consent_reminder_counts(target)
        if not (missing or to_renew):
            return False
        body = self.env['ir.qweb']._render('bemade_sports_clinic.sc_consent_reminder_email', {
            'team': team, 'kind': kind, 'target': target,
            'missing': missing, 'to_renew': to_renew,
            'url': '%s/my/team/%s/consent' % (team.get_base_url(), team.id),
        })
        self.env['mail.mail'].sudo().create({
            'subject': 'Consentements à recueillir / Consents to collect — %s' % team.name,
            'body_html': body,
            'email_to': ','.join(emails),
            'email_from': self.env.company.email_formatted or self.env.user.email_formatted,
            'auto_delete': True,
        })
        _logger.info("consent reminder (%s) for team %s", kind, team.id)
        return True
