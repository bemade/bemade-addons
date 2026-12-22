# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1816: the player's consent record.

One file-opening consent per player, renewed every season, with one decision
per purpose (care, coaches, parents, school), given by the right holder for
the athlete's age; withdrawals; per-case consents for a third party who is
not on the form. Never blocks care: a missing consent only shows a badge and
a counter.

Models
------
* ``sports.consent.purpose`` — the purposes of the form (data, editable by
  the clinic admins). ``age_min`` / ``age_max`` limit a purpose to an age
  range at the date asked (``parents``: 14 to 17).
* ``sports.consent.form.version`` — the text shown (French first, English on
  request) and the purposes it covers. A new version never invalidates the
  consents given on an older one.
* ``sports.consent.record`` + ``sports.consent.record.line`` — one row per
  capture, IMMUTABLE: a change is a new record, never an edit.
* ``sports.consent.withdrawal`` — a purpose (or all) of a record withdrawn;
  effective at once.
* ``sports.consent.third_party`` — a per-case consent naming a recipient
  outside the form (doctor, psychologist…); only its withdrawal can be set
  afterwards.

Rules (``sports.patient``)
--------------------------
* Holder by age at the capture date: under 14 → parent / guardian, 14 and
  over → the athlete. No date of birth → no consent can be recorded.
* ``_sc_consent_status(code, on_date)`` is evaluated at the date asked (the
  date of each disclosure): the newest record on or before that date that
  holds a decision for the purpose; refused, withdrawn, expired (season end,
  and the 18th birthday for ``parents``) or given.
* Season: ``valid_until`` = the day before the organization's next renewal
  day (``consent_renewal_month`` / ``consent_renewal_day``, default 1 August)
  after the capture; a capture within 60 days of that day runs to the
  following one.
* Coaches (owner rule 2026-12-19): the ``coaches`` purpose gates INJURY
  DETAIL only. A player is « restricted » for coaches
  (``sc_coach_restricted``) when ``coaches`` is refused or withdrawn, or —
  once the organization's ``consent_coach_deadline`` has passed — not
  given: coaches still see the basics (Match / Practice, the training
  recommendation and its stamp, the return dates, the medical alerts) but
  no injury, diagnosis, note, document, note history, change feed or digest
  line: global record rules on injuries, injury note history and injury
  documents (``sc_coach_consent_ok``, a viewer-aware searchable field) and
  the app's coach views (``_sc_coach_limited``).
* A player whose ``care`` consent is refused or withdrawn (at once, even
  before the deadline — owner decision 2026-12-20), or, after the deadline,
  who has no valid ``care`` consent (none recorded or expired), is « name
  only » for coaches (``sc_coach_name_only``): no availability, training
  text, return date or medical alert either (``_sc_coach_name_only``, a
  global rule on the critical medical items); Info's identity, teams and
  emergency contacts stay. Before the deadline nothing changes for want of
  a consent.
"""
import calendar
from datetime import date, datetime, time, timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain

# Holder of the consent by age (C.c.Q. art. 14, LPRPSP art. 4.1).
CONSENT_HOLDER_AGE = 14
# A capture this close to the renewal day runs to the following one.
CONSENT_RENEWAL_WINDOW_DAYS = 60
DEFAULT_RENEWAL_MONTH = 8
DEFAULT_RENEWAL_DAY = 1
DEFAULT_COACH_DEADLINE = date(2027, 8, 1)

HOLDER_TYPES = [
    ('athlete', 'Athlete'),
    ('parent_guardian', 'Parent or guardian'),
]
CHANNELS = [
    ('therapist_device', "Therapist's device"),
    ('paper_scan', 'Paper form (scan)'),
    ('verbal_attested', 'Verbal, attested by the therapist'),
    ('team_qr', 'Team QR code'),
    ('individual_link', 'Individual link'),
    ('kiosk', 'Clinic kiosk'),
    ('portal', 'Portal'),
]
# Purposes whose statuses the coaches' visibility follows.
COACHES = 'coaches'
CARE = 'care'
PARENTS = 'parents'


def sc_age_on(date_of_birth, on_date):
    """Full years at ``on_date`` (None without a date of birth)."""
    if not date_of_birth:
        return None
    return relativedelta(on_date, date_of_birth).years


def sc_holder_type_for(date_of_birth, on_date):
    """``parent_guardian`` under 14 at ``on_date``, else ``athlete``; None
    without a date of birth."""
    age = sc_age_on(date_of_birth, on_date)
    if age is None:
        return None
    return 'parent_guardian' if age < CONSENT_HOLDER_AGE else 'athlete'


def _safe_date(year, month, day):
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def sc_next_renewal(on_date, month, day):
    """The renewal day that ends a consent captured on ``on_date``: the next
    ``month``/``day`` after it, or the one after if it is 60 days away or
    less."""
    renewal = _safe_date(on_date.year, month, day)
    if renewal <= on_date:
        renewal = _safe_date(on_date.year + 1, month, day)
    if (renewal - on_date).days <= CONSENT_RENEWAL_WINDOW_DAYS:
        renewal = _safe_date(renewal.year + 1, month, day)
    return renewal


class ResPartner(models.Model):
    _inherit = 'res.partner'

    # Task 1816: an organization's consent settings (sports.team.parent_id).
    # The column defaults fill the existing organizations on upgrade.
    consent_renewal_month = fields.Integer(
        string='Consent renewal month', default=DEFAULT_RENEWAL_MONTH,
        help="Month of the organization's season start: consents are renewed every season.")
    consent_renewal_day = fields.Integer(
        string='Consent renewal day', default=DEFAULT_RENEWAL_DAY)
    consent_coach_deadline = fields.Date(
        string='Coach consent deadline', default=DEFAULT_COACH_DEADLINE,
        help="From this date, coaches see no injury detail of a player without a valid "
             "consent to share with coaches, and only the name of a player without a "
             "valid consent to care. A refusal or a withdrawal of the coaches' consent "
             "applies at once, whatever this date.")

    @api.constrains('consent_renewal_month', 'consent_renewal_day')
    def _check_consent_renewal(self):
        for partner in self:
            month, day = partner.consent_renewal_month, partner.consent_renewal_day
            if not 1 <= (month or 0) <= 12 or not 1 <= (day or 0) <= 31:
                raise ValidationError(self.env._("The consent renewal day is not a valid date."))


class SportsConsentPurpose(models.Model):
    _name = 'sports.consent.purpose'
    _description = 'Consent purpose'
    _order = 'sequence, id'

    code = fields.Char(required=True)
    name = fields.Char(required=True, translate=True)
    description = fields.Text(translate=True)
    sequence = fields.Integer(default=10)
    on_form = fields.Boolean(
        string='On the form', default=True,
        help="Asked on the file-opening form. Third parties are per-case consents, not purposes.")
    age_min = fields.Integer(string='From age', help="Asked only from this age (0: no limit).")
    age_max = fields.Integer(string='Up to age', help="Asked only up to this age, included (0: no limit).")
    active = fields.Boolean(default=True)

    _code_unique = models.Constraint('unique(code)', 'A consent purpose code must be unique.')

    def _sc_applies_at(self, age):
        """The purpose is asked at this age (None = unknown: yes)."""
        self.ensure_one()
        if age is None:
            return True
        if self.age_min and age < self.age_min:
            return False
        if self.age_max and age > self.age_max:
            return False
        return True


class SportsConsentFormVersion(models.Model):
    _name = 'sports.consent.form.version'
    _description = 'Consent form version'
    _order = 'effective_date desc, id desc'

    name = fields.Char(string='Version', required=True)
    text_fr = fields.Html(string='Text (French)', required=True, sanitize=True)
    text_en = fields.Html(string='Text (English)', sanitize=True)
    purpose_ids = fields.Many2many(
        'sports.consent.purpose', string='Purposes', domain=[('on_form', '=', True)])
    effective_date = fields.Date(required=True, default=fields.Date.context_today)
    active = fields.Boolean(default=True)

    @api.model
    def _sc_current(self, on_date=None):
        """The version shown today: the newest active one in effect."""
        on_date = on_date or fields.Date.context_today(self)
        return self.sudo().search([('effective_date', '<=', on_date)], limit=1)


class SportsConsentRecord(models.Model):
    _name = 'sports.consent.record'
    _description = 'Player consent'
    _order = 'given_at desc, id desc'
    _rec_name = 'patient_id'

    patient_id = fields.Many2one('sports.patient', string='Player', required=True,
                                 ondelete='cascade', index=True)
    form_version_id = fields.Many2one('sports.consent.form.version', string='Form version',
                                      required=True, ondelete='restrict')
    given_at = fields.Datetime(string='Given on', required=True, default=fields.Datetime.now)
    holder_type = fields.Selection(HOLDER_TYPES, string='Given by', required=True)
    holder_name = fields.Char(string='Name of the person who consents', required=True)
    holder_relationship = fields.Char(string='Relationship to the athlete')
    channel = fields.Selection(CHANNELS, required=True, default='therapist_device')
    recorded_by_id = fields.Many2one('res.users', string='Recorded by', required=True,
                                     default=lambda self: self.env.user, ondelete='restrict')
    signature = fields.Binary(attachment=True)
    document = fields.Binary(string='Signed form', attachment=True)
    document_name = fields.Char()
    attestation = fields.Text(help="The therapist's attestation of a verbal consent.")
    age_at_capture = fields.Integer(readonly=True)
    valid_until = fields.Date(required=True, readonly=True)
    line_ids = fields.One2many('sports.consent.record.line', 'record_id', string='Decisions')
    withdrawal_ids = fields.One2many('sports.consent.withdrawal', 'record_id', string='Withdrawals')

    @api.model_create_multi
    def create(self, vals_list):
        Patient = self.env['sports.patient'].sudo()
        for vals in vals_list:
            patient = Patient.browse(vals.get('patient_id')).exists()
            if not patient:
                raise ValidationError(self.env._("A consent needs a player."))
            given = fields.Datetime.to_datetime(vals.get('given_at')) or fields.Datetime.now()
            on_date = given.date()
            if not patient.date_of_birth:
                raise ValidationError(self.env._(
                    "Enter the player's date of birth before recording a consent: "
                    "it decides who gives it."))
            expected = sc_holder_type_for(patient.date_of_birth, on_date)
            if vals.get('holder_type') != expected:
                raise ValidationError(
                    self.env._("This consent must be given by the athlete (14 and over).")
                    if expected == 'athlete' else
                    self.env._("This consent must be given by a parent or guardian (athlete under 14)."))
            if expected == 'parent_guardian' and not (vals.get('holder_relationship') or '').strip():
                raise ValidationError(self.env._("Enter the relationship of the parent or guardian."))
            vals['age_at_capture'] = sc_age_on(patient.date_of_birth, on_date)
            vals['valid_until'] = patient._sc_consent_valid_until(on_date)
        records = super().create(vals_list)
        records._sc_check_lines()
        records.patient_id.invalidate_recordset(['sc_coach_restricted', 'sc_coach_name_only', 'consent_state'])
        return records

    def _sc_check_lines(self):
        for record in self:
            purposes = record.line_ids.purpose_id
            if len(purposes) != len(record.line_ids):
                raise ValidationError(self.env._("A purpose can be answered only once per consent."))
            allowed = record.form_version_id.purpose_ids
            if purposes - allowed:
                raise ValidationError(self.env._("A purpose is not on this form version."))
            for purpose in purposes:
                if not purpose._sc_applies_at(record.age_at_capture):
                    raise ValidationError(self.env._(
                        "« %(purpose)s » is not asked at this age.", purpose=purpose.name))

    def write(self, vals):
        raise UserError(self.env._(
            "A consent cannot be changed. Record a new consent or a withdrawal instead."))

    def unlink(self):
        if not self.env.is_superuser() and not self.env.context.get('sc_consent_purge'):
            raise UserError(self.env._("A consent cannot be deleted: it is part of the file."))
        return super().unlink()

    def _sc_decision(self, purpose):
        """``given`` / ``refused`` / None for one purpose of this record."""
        self.ensure_one()
        line = self.line_ids.filtered(lambda line: line.purpose_id == purpose)[:1]
        return line.decision if line else None


class SportsConsentRecordLine(models.Model):
    _name = 'sports.consent.record.line'
    _description = 'Player consent: decision for one purpose'
    _order = 'sequence, id'

    record_id = fields.Many2one('sports.consent.record', required=True, ondelete='cascade', index=True)
    patient_id = fields.Many2one(related='record_id.patient_id', store=True, index=True)
    purpose_id = fields.Many2one('sports.consent.purpose', required=True, ondelete='restrict')
    sequence = fields.Integer(related='purpose_id.sequence', store=True)
    decision = fields.Selection([('given', 'Given'), ('refused', 'Refused')], required=True)

    def write(self, vals):
        raise UserError(self.env._(
            "A consent cannot be changed. Record a new consent or a withdrawal instead."))

    def unlink(self):
        if not self.env.is_superuser() and not self.env.context.get('sc_consent_purge'):
            raise UserError(self.env._("A consent cannot be deleted: it is part of the file."))
        return super().unlink()


class SportsConsentWithdrawal(models.Model):
    _name = 'sports.consent.withdrawal'
    _description = 'Consent withdrawal'
    _order = 'date desc, id desc'

    record_id = fields.Many2one('sports.consent.record', string='Consent', required=True,
                                ondelete='cascade', index=True)
    patient_id = fields.Many2one(related='record_id.patient_id', store=True, index=True)
    purpose_id = fields.Many2one('sports.consent.purpose', string='Purpose', ondelete='restrict',
                                 help="Empty: every purpose of the consent.")
    date = fields.Datetime(required=True, default=fields.Datetime.now)
    recorded_by_id = fields.Many2one('res.users', string='Recorded by', required=True,
                                     default=lambda self: self.env.user, ondelete='restrict')
    channel = fields.Selection(CHANNELS, required=True, default='therapist_device')
    note = fields.Text()

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for withdrawal in records:
            if withdrawal.purpose_id and withdrawal.purpose_id not in withdrawal.record_id.line_ids.purpose_id:
                raise ValidationError(self.env._("This purpose is not part of that consent."))
        records.patient_id.invalidate_recordset(['sc_coach_restricted', 'sc_coach_name_only', 'consent_state'])
        return records

    def write(self, vals):
        raise UserError(self.env._("A withdrawal cannot be changed."))

    def unlink(self):
        if not self.env.is_superuser() and not self.env.context.get('sc_consent_purge'):
            raise UserError(self.env._("A withdrawal cannot be deleted: it is part of the file."))
        return super().unlink()


class SportsConsentThirdParty(models.Model):
    _name = 'sports.consent.third_party'
    _description = 'Consent to share with a third party'
    _order = 'given_at desc, id desc'
    _rec_name = 'recipient_name'

    patient_id = fields.Many2one('sports.patient', string='Player', required=True,
                                 ondelete='cascade', index=True)
    injury_id = fields.Many2one('sports.patient.injury', string='Case', ondelete='set null',
                                help="The consent ends with this case unless an end date is set.")
    recipient_name = fields.Char(string='Recipient', required=True)
    recipient_profession = fields.Char(string='Profession', required=True)
    recipient_partner_id = fields.Many2one('res.partner', string='Recipient contact', ondelete='set null')
    shared_info = fields.Text(string='What is shared', required=True)
    purpose = fields.Text(string='Purpose', required=True)
    holder_type = fields.Selection(HOLDER_TYPES, string='Given by', required=True)
    holder_name = fields.Char(string='Name of the person who consents', required=True)
    holder_relationship = fields.Char(string='Relationship to the athlete')
    channel = fields.Selection(CHANNELS, required=True, default='therapist_device')
    given_at = fields.Datetime(string='Given on', required=True, default=fields.Datetime.now)
    expires_on = fields.Date(string='Ends on')
    recorded_by_id = fields.Many2one('res.users', string='Recorded by', required=True,
                                     default=lambda self: self.env.user, ondelete='restrict')
    withdrawal_date = fields.Datetime(string='Withdrawn on')
    withdrawn_by_id = fields.Many2one('res.users', string='Withdrawal recorded by', ondelete='restrict')
    state = fields.Selection(
        [('active', 'Active'), ('expired', 'Ended'), ('withdrawn', 'Withdrawn')],
        compute='_compute_state')

    _WRITABLE = frozenset({'withdrawal_date', 'withdrawn_by_id'})

    @api.model_create_multi
    def create(self, vals_list):
        Patient = self.env['sports.patient'].sudo()
        for vals in vals_list:
            patient = Patient.browse(vals.get('patient_id')).exists()
            given = fields.Datetime.to_datetime(vals.get('given_at')) or fields.Datetime.now()
            if not patient or not patient.date_of_birth:
                raise ValidationError(self.env._(
                    "Enter the player's date of birth before recording a consent: "
                    "it decides who gives it."))
            expected = sc_holder_type_for(patient.date_of_birth, given.date())
            if vals.get('holder_type') != expected:
                raise ValidationError(
                    self.env._("This consent must be given by the athlete (14 and over).")
                    if expected == 'athlete' else
                    self.env._("This consent must be given by a parent or guardian (athlete under 14)."))
            injury = self.env['sports.patient.injury'].sudo().browse(vals.get('injury_id')).exists()
            if injury and injury.patient_id != patient:
                raise ValidationError(self.env._("That case is not this player's."))
        return super().create(vals_list)

    def write(self, vals):
        if set(vals) - self._WRITABLE:
            raise UserError(self.env._(
                "A consent cannot be changed. Record a new consent or a withdrawal instead."))
        if any(rec.withdrawal_date for rec in self):
            raise UserError(self.env._("This consent is already withdrawn."))
        return super().write(vals)

    def unlink(self):
        if not self.env.is_superuser() and not self.env.context.get('sc_consent_purge'):
            raise UserError(self.env._("A consent cannot be deleted: it is part of the file."))
        return super().unlink()

    @api.depends('withdrawal_date', 'expires_on', 'injury_id.stage', 'injury_id.resolution_date')
    def _compute_state(self):
        today = fields.Date.context_today(self)
        for rec in self:
            rec.state = rec._sc_state_on(today)

    def _sc_state_on(self, on_date):
        self.ensure_one()
        end_of_day = datetime.combine(on_date, time.max)
        if self.withdrawal_date and self.withdrawal_date <= end_of_day:
            return 'withdrawn'
        if self.expires_on:
            return 'expired' if self.expires_on < on_date else 'active'
        injury = self.injury_id.sudo()
        if injury and injury.stage == 'resolved':
            ended = injury.resolution_date or on_date
            if ended < on_date:
                return 'expired'
        return 'active'

    def action_sc_withdraw(self):
        self.write({'withdrawal_date': fields.Datetime.now(), 'withdrawn_by_id': self.env.user.id})
        return True


class SportsPatient(models.Model):
    _inherit = 'sports.patient'

    _SC_CONSENT_GROUPS = (
        'bemade_sports_clinic.group_sports_clinic_treatment_professional,'
        'bemade_sports_clinic.group_portal_treatment_professional')

    consent_record_ids = fields.One2many(
        'sports.consent.record', 'patient_id', string='Consents', groups=_SC_CONSENT_GROUPS)
    consent_withdrawal_ids = fields.One2many(
        'sports.consent.withdrawal', 'patient_id', string='Consent withdrawals',
        groups=_SC_CONSENT_GROUPS)
    consent_third_party_ids = fields.One2many(
        'sports.consent.third_party', 'patient_id', string='Third-party consents',
        groups=_SC_CONSENT_GROUPS)
    consent_state = fields.Selection(
        [('valid', 'Valid'), ('partial', 'Partial'), ('to_renew', 'To renew'), ('missing', 'Missing')],
        compute='_compute_consent_state', groups=_SC_CONSENT_GROUPS,
        help="Missing / To renew: the consent is to collect (it never blocks care).")
    sc_coach_restricted = fields.Boolean(
        string='Restricted for coaches', compute='_compute_sc_coach_restricted',
        search='_search_sc_coach_restricted', compute_sudo=True,
        help="Coaches see no injury detail for this player: the consent to share it with "
             "coaches is refused or withdrawn, or missing after the organization's "
             "deadline. They still see the availability, training recommendation, "
             "return dates and medical alerts, but no injury detail.")
    sc_coach_name_only = fields.Boolean(
        string='Name only for coaches', compute='_compute_sc_coach_name_only',
        search='_search_sc_coach_name_only', compute_sudo=True,
        help="Coaches see only this player's name (and Info's identity, teams and emergency "
             "contacts): the consent to care is refused or withdrawn, or missing after the "
             "organization's deadline.")

    # ------------------------------------------------------------------
    # Holder, season, organization settings
    # ------------------------------------------------------------------
    def _sc_consent_holder_type(self, on_date=None):
        """Who must give the consent at ``on_date`` (None: no date of birth)."""
        self.ensure_one()
        on_date = on_date or fields.Date.context_today(self)
        return sc_holder_type_for(self.sudo().date_of_birth, on_date)

    def _sc_consent_organizations(self):
        self.ensure_one()
        return self.sudo().with_context(active_test=False).team_ids.parent_id

    def _sc_consent_valid_until(self, on_date):
        """The last day of the season of a consent captured on ``on_date``
        (the earliest renewal of the player's organizations)."""
        self.ensure_one()
        orgs = self._sc_consent_organizations()
        settings = [(org.consent_renewal_month or DEFAULT_RENEWAL_MONTH,
                     org.consent_renewal_day or DEFAULT_RENEWAL_DAY) for org in orgs] or [
            (DEFAULT_RENEWAL_MONTH, DEFAULT_RENEWAL_DAY)]
        renewal = min(sc_next_renewal(on_date, month, day) for month, day in settings)
        return renewal - timedelta(days=1)

    @api.model
    def _sc_coach_deadlines(self, patient_ids=None):
        """``{patient_id: deadline}`` — the earliest coach-consent deadline of
        the player's organizations (players on a team only; a team without
        organization, or an organization without a date, uses the default)."""
        self.env['sports.team'].flush_model(['parent_id'])
        self.env['res.partner'].flush_model(['consent_coach_deadline'])
        self.env['sports.patient'].flush_model(['team_ids'])
        query = """
            SELECT rel.patient_id, MIN(COALESCE(org.consent_coach_deadline, %s))
              FROM sports_team_patient_rel rel
              JOIN sports_team team ON team.id = rel.team_id
         LEFT JOIN res_partner org ON org.id = team.parent_id
        """
        params = [DEFAULT_COACH_DEADLINE]
        if patient_ids is not None:
            query += " WHERE rel.patient_id = ANY(%s)"
            params.append(list(patient_ids))
        query += " GROUP BY rel.patient_id"
        self.env.cr.execute(query, params)
        return dict(self.env.cr.fetchall())

    # ------------------------------------------------------------------
    # Status of a purpose at a date
    # ------------------------------------------------------------------
    @api.model
    def _sc_consent_statuses(self, patient_ids, code, on_date=None):
        """``{patient_id: status}`` of purpose ``code`` at ``on_date`` for
        ``patient_ids``: ``given``, ``refused``, ``withdrawn``, ``expired`` or
        ``none``. Batched (three reads), sudo."""
        on_date = on_date or fields.Date.context_today(self)
        result = dict.fromkeys(patient_ids, 'none')
        purpose = self.env['sports.consent.purpose'].sudo().with_context(
            active_test=False).search([('code', '=', code)], limit=1)
        if not purpose or not patient_ids:
            return result
        end_of_day = datetime.combine(on_date, time.max)
        lines = self.env['sports.consent.record.line'].sudo().search_read(
            [('patient_id', 'in', list(patient_ids)), ('purpose_id', '=', purpose.id),
             ('record_id.given_at', '<=', end_of_day)],
            ['record_id', 'patient_id', 'decision'])
        if not lines:
            return result
        records = {rec['id']: rec for rec in self.env['sports.consent.record'].sudo().search_read(
            [('id', 'in', [line['record_id'][0] for line in lines])],
            ['given_at', 'valid_until'])}
        latest = {}
        for line in lines:
            record = records[line['record_id'][0]]
            key = (record['given_at'], record['id'])
            pid = line['patient_id'][0]
            if pid not in latest or key > latest[pid][0]:
                latest[pid] = (key, record, line['decision'])
        withdrawn = set()
        for row in self.env['sports.consent.withdrawal'].sudo().search_read(
                [('record_id', 'in', [rec['id'] for _key, rec, _d in latest.values()]),
                 ('date', '<=', end_of_day),
                 '|', ('purpose_id', '=', False), ('purpose_id', '=', purpose.id)],
                ['record_id']):
            withdrawn.add(row['record_id'][0])
        dobs = {}
        if purpose.age_min or purpose.age_max:
            dobs = {row['id']: row['date_of_birth'] for row in self.sudo().with_context(
                active_test=False).browse(list(latest)).read(['date_of_birth'])}
        for pid, (_key, record, decision) in latest.items():
            if decision == 'refused':
                status = 'refused'
            elif record['id'] in withdrawn:
                status = 'withdrawn'
            elif record['valid_until'] < on_date:
                status = 'expired'
            elif (purpose.age_min or purpose.age_max) and not purpose._sc_applies_at(
                    sc_age_on(dobs.get(pid), on_date)):
                # ``parents``: ends on the 18th birthday.
                status = 'expired'
            else:
                status = 'given'
            result[pid] = status
        return result

    def _sc_consent_status(self, code, on_date=None):
        self.ensure_one()
        return self._sc_consent_statuses([self.id], code, on_date)[self.id]

    def consent_ok(self, code, on_date=None):
        """The purpose ``code`` is consented at ``on_date`` (default today):
        evaluate it at the date of each disclosure."""
        self.ensure_one()
        return self._sc_consent_status(code, on_date) == 'given'

    def _sc_latest_consent(self, on_date=None):
        """The newest consent record on or before ``on_date`` (sudo)."""
        self.ensure_one()
        on_date = on_date or fields.Date.context_today(self)
        return self.env['sports.consent.record'].sudo().search([
            ('patient_id', '=', self.id),
            ('given_at', '<=', datetime.combine(on_date, time.max)),
        ], limit=1)

    def _sc_consent_purposes_asked(self, version=None, on_date=None):
        """The purposes of ``version`` (default: the current one) asked of
        this player at ``on_date`` (``parents`` only from 14 to 17)."""
        self.ensure_one()
        on_date = on_date or fields.Date.context_today(self)
        version = version or self.env['sports.consent.form.version']._sc_current(on_date)
        age = sc_age_on(self.sudo().date_of_birth, on_date)
        return version.sudo().purpose_ids.filtered(lambda p: p.active and p._sc_applies_at(age))

    def _sc_consent_state_on(self, on_date=None):
        self.ensure_one()
        on_date = on_date or fields.Date.context_today(self)
        latest = self._sc_latest_consent(on_date)
        if not latest:
            return 'missing'
        if latest.valid_until < on_date:
            return 'to_renew'
        asked = self._sc_consent_purposes_asked(latest.form_version_id, on_date)
        statuses = [self._sc_consent_status(p.code, on_date) for p in asked]
        return 'valid' if all(s == 'given' for s in statuses) else 'partial'

    def _compute_consent_state(self):
        today = fields.Date.context_today(self)
        for patient in self:
            patient.consent_state = patient._sc_consent_state_on(today) if patient.id else 'missing'

    @api.model
    def _sc_consent_to_collect_ids(self, patient_ids, on_date=None):
        """The ids among ``patient_ids`` whose consent is to collect
        (missing / to renew): no consent valid at ``on_date``. One query."""
        on_date = on_date or fields.Date.context_today(self)
        if not patient_ids:
            return set()
        self.env['sports.consent.record'].flush_model(['patient_id', 'valid_until', 'given_at'])
        self.env.cr.execute("""
            SELECT DISTINCT patient_id FROM sports_consent_record
             WHERE patient_id = ANY(%s) AND valid_until >= %s AND given_at <= %s
        """, [list(patient_ids), on_date, datetime.combine(on_date, time.max)])
        covered = {row[0] for row in self.env.cr.fetchall()}
        return set(patient_ids) - covered

    def _sc_consent_to_collect(self):
        """The players whose consent is to collect (missing / to renew)."""
        ids = self._sc_consent_to_collect_ids(self.ids)
        return self.filtered(lambda p: p.id in ids)

    # ------------------------------------------------------------------
    # Coaches
    # ------------------------------------------------------------------
    @api.model
    def _sc_coach_restricted_ids(self, patient_ids=None, on_date=None):
        """The ids of the players restricted for coaches at ``on_date``
        (among ``patient_ids``, default all). Cheap while no deadline has
        passed and nobody refused."""
        on_date = on_date or fields.Date.context_today(self)
        cr = self.env.cr
        for model in ('sports.consent.record.line', 'sports.consent.withdrawal'):
            self.env[model].flush_model()
        cr.execute("""
            SELECT DISTINCT patient_id FROM sports_consent_record_line line
              JOIN sports_consent_purpose purpose ON purpose.id = line.purpose_id
             WHERE purpose.code = %s
             UNION
            SELECT DISTINCT patient_id FROM sports_consent_withdrawal
        """, [COACHES])
        candidates = {row[0] for row in cr.fetchall()}
        deadlines = self._sc_coach_deadlines(patient_ids)
        passed = {pid for pid, deadline in deadlines.items() if deadline <= on_date}
        candidates |= passed
        if patient_ids is not None:
            candidates &= set(patient_ids)
        if not candidates:
            return set()
        statuses = self._sc_consent_statuses(candidates, COACHES, on_date)
        restricted = {
            pid for pid, status in statuses.items()
            if status in ('refused', 'withdrawn') or (pid in passed and status != 'given')
        }
        # A « name only » player (care refused / withdrawn, or no valid care
        # consent after the deadline) shows no injury detail either.
        restricted |= self._sc_coach_name_only_ids(patient_ids, on_date)
        return restricted

    def _compute_sc_coach_restricted(self):
        restricted = self._sc_coach_restricted_ids([p.id for p in self if p.id])
        for patient in self:
            patient.sc_coach_restricted = patient.id in restricted

    def _search_sc_coach_restricted(self, operator, value):
        positive = _sc_bool_positive(operator, value)
        if positive is None:
            return NotImplemented
        ids = list(self._sc_coach_restricted_ids())
        return Domain('id', 'in' if positive else 'not in', ids)

    @api.model
    def _sc_coach_name_only_ids(self, patient_ids=None, on_date=None):
        """The ids of the players coaches see by name only at ``on_date``
        (among ``patient_ids``, default all): ``care`` explicitly refused or
        withdrawn (at once, whatever the deadline — owner decision
        2026-12-20), or the organization's deadline passed and no valid
        ``care`` consent. Cheap while no deadline has passed and nobody
        refused."""
        on_date = on_date or fields.Date.context_today(self)
        cr = self.env.cr
        for model in ('sports.consent.record.line', 'sports.consent.withdrawal'):
            self.env[model].flush_model()
        cr.execute("""
            SELECT DISTINCT patient_id FROM sports_consent_record_line line
              JOIN sports_consent_purpose purpose ON purpose.id = line.purpose_id
             WHERE purpose.code = %s
             UNION
            SELECT DISTINCT patient_id FROM sports_consent_withdrawal
        """, [CARE])
        candidates = {row[0] for row in cr.fetchall()}
        deadlines = self._sc_coach_deadlines(patient_ids)
        passed = {pid for pid, deadline in deadlines.items() if deadline <= on_date}
        candidates |= passed
        if patient_ids is not None:
            candidates &= set(patient_ids)
        if not candidates:
            return set()
        statuses = self._sc_consent_statuses(candidates, CARE, on_date)
        return {
            pid for pid, status in statuses.items()
            if status in ('refused', 'withdrawn') or (pid in passed and status != 'given')
        }

    def _compute_sc_coach_name_only(self):
        name_only = self._sc_coach_name_only_ids([p.id for p in self if p.id])
        for patient in self:
            patient.sc_coach_name_only = patient.id in name_only

    def _search_sc_coach_name_only(self, operator, value):
        positive = _sc_bool_positive(operator, value)
        if positive is None:
            return NotImplemented
        ids = list(self._sc_coach_name_only_ids())
        return Domain('id', 'in' if positive else 'not in', ids)

    def _sc_coach_limited(self):
        """The CURRENT viewer sees no injury detail of this player: a
        viewer outside the therapists and the internal users, and the player
        restricted for coaches (name only included)."""
        self.ensure_one()
        return bool(sc_viewer_is_limited(self.env) and self.sc_coach_restricted)

    def _sc_coach_name_only(self):
        """The CURRENT viewer sees only this player's name (no
        availability, training text, return date or medical alert)."""
        self.ensure_one()
        return bool(sc_viewer_is_limited(self.env) and self.sc_coach_name_only)

    # Patient fields a limited viewer never reads over RPC: the injury
    # detail (player restricted for coaches) ...
    _SC_COACH_DETAIL_FIELDS = (
        'last_consultation_date', 'active_injury_count', 'injury_ids',
    )
    # ... and, for a « name only » player, the basics too.
    _SC_COACH_BASICS_FIELDS = _SC_COACH_DETAIL_FIELDS + (
        'training_recommendation', 'last_training_recommendation_info', 'training_history_ids',
        'predicted_return_date', 'predicted_return_overdue', 'return_date',
        'match_status', 'practice_status', 'stage',
        'allergies', 'allergy_level', 'allergy_details', 'allergy_epipen_state', 'allergy_epipen',
        'allergy_epipen_note', 'allergy_none_confirmed', 'medical_none_confirmed',
        'medical_alert_level', 'medical_alert_details', 'medical_history_other',
        'critical_item_ids',
    )

    def _read_format(self, fnames, load='_classic_read'):
        result = super()._read_format(fnames, load=load)
        basics = [f for f in fnames if f in self._SC_COACH_BASICS_FIELDS]
        if not basics or not result or not sc_viewer_is_limited(self.env):
            return result
        ids = [row['id'] for row in result]
        name_only = self._sc_coach_name_only_ids(ids)
        restricted = self._sc_coach_restricted_ids(ids)
        detail = [f for f in basics if f in self._SC_COACH_DETAIL_FIELDS]
        for row in result:
            if row['id'] not in restricted:
                continue
            for fname in (basics if row['id'] in name_only else detail):
                if fname in row:
                    field = self._fields[fname]
                    row[fname] = [] if field.type in ('one2many', 'many2many') else False
        return result


class SportsTeam(models.Model):
    _inherit = 'sports.team'

    def _sc_consent_to_collect_count(self):
        """Task 1816: the team's active players whose consent is to collect
        (the therapists' counter; never blocks care)."""
        self.ensure_one()
        return self._sc_consent_to_collect_counts().get(self.id, 0)

    def _sc_consent_to_collect_counts(self):
        """``{team_id: count}`` for every team of ``self``, in two
        queries whatever the number of teams."""
        if not self:
            return {}
        self.env['sports.patient'].flush_model(['team_ids', 'active'])
        self.env.cr.execute("""
            SELECT rel.team_id, rel.patient_id
              FROM sports_team_patient_rel rel
              JOIN sports_patient patient ON patient.id = rel.patient_id
             WHERE rel.team_id = ANY(%s) AND patient.active
        """, [self.ids])
        rows = self.env.cr.fetchall()
        to_collect = self.env['sports.patient']._sc_consent_to_collect_ids({pid for _t, pid in rows})
        counts = dict.fromkeys(self.ids, 0)
        for team_id, patient_id in rows:
            if patient_id in to_collect:
                counts[team_id] += 1
        return counts


def _sc_bool_positive(operator, value):
    """Normalize a boolean condition: True for « is set », False for « is
    not set », None when unsupported."""
    if operator in ('=', '!='):
        positive = bool(value)
        return positive if operator == '=' else not positive
    if operator in ('in', 'not in'):
        values = {value} if isinstance(value, (bool, str)) or value is None else set(value)
        if values == {True}:
            positive = True
        elif values <= {False, None}:
            positive = False
        else:
            return None
        return positive if operator == 'in' else not positive
    return None


def sc_viewer_is_limited(env):
    """The current user may only see the availability of a restricted
    player: a portal user who is not a treatment professional (coaches,
    other team staff). Internal users and therapists are never limited."""
    user = env.user
    if not user or not user.share:
        return False
    return not user.has_group('bemade_sports_clinic.group_portal_treatment_professional')


class ScCoachConsentMixin(models.AbstractModel):
    """Task 1816: ``sc_coach_consent_ok`` — the row may be shown to the
    CURRENT viewer: always for therapists and internal users; for anybody
    else, only when its player is not restricted for coaches. Global record
    rules read ``[('sc_coach_consent_ok', '=', True)]``: the domain is a
    constant (cached per user), the search resolves at query time."""
    _name = 'sc.coach.consent.mixin'
    _description = 'Sports clinic: coach consent gate'

    _sc_consent_patient_path = 'patient_id'
    # 'detail': hidden from coaches when the player is restricted (or name
    # only); 'basics': hidden only when the player is name only.
    _sc_consent_gate = 'detail'

    sc_coach_consent_ok = fields.Boolean(
        string='Shown to coaches (consent)', compute='_compute_sc_coach_consent_ok',
        search='_search_sc_coach_consent_ok')

    def _sc_consent_hidden_ids(self, patient_ids=None):
        """The players whose rows the gate hides from a limited viewer."""
        Patient = self.env['sports.patient']
        if self._sc_consent_gate == 'detail':
            return Patient._sc_coach_restricted_ids(patient_ids)
        return Patient._sc_coach_name_only_ids(patient_ids)

    def _compute_sc_coach_consent_ok(self):
        if not sc_viewer_is_limited(self.env):
            for row in self:
                row.sc_coach_consent_ok = True
            return
        rows = self.sudo()
        patient_of = {row.id: row.mapped(self._sc_consent_patient_path)[:1].id for row in rows}
        restricted = self._sc_consent_hidden_ids({pid for pid in patient_of.values() if pid})
        for row in self:
            row.sc_coach_consent_ok = patient_of.get(row.id) not in restricted

    def _search_sc_coach_consent_ok(self, operator, value):
        positive = _sc_bool_positive(operator, value)
        if positive is None:
            return NotImplemented
        if not sc_viewer_is_limited(self.env):
            return Domain.TRUE if positive else Domain.FALSE
        restricted = list(self._sc_consent_hidden_ids())
        return Domain(self._sc_consent_patient_path, 'not in' if positive else 'in', restricted)


class SportsPatientInjury(models.Model):
    _name = 'sports.patient.injury'
    _inherit = ['sports.patient.injury', 'sc.coach.consent.mixin']

    def _sc_coach_hidden(self):
        """Task 1816: hidden from coaches — the injury's own flag, or its
        player restricted for coaches (consent). Read sudo, any viewer."""
        self.ensure_one()
        return bool(self.hidden_from_coaches or self.patient_id.sudo().sc_coach_restricted)


class SportsInjuryNoteHistory(models.Model):
    _name = 'sports.injury.note.history'
    _inherit = ['sports.injury.note.history', 'sc.coach.consent.mixin']


class SportsInjuryDocument(models.Model):
    _name = 'sports.injury.document'
    _inherit = ['sports.injury.document', 'sc.coach.consent.mixin']


class SportsPatientCriticalItem(models.Model):
    """Task 1816: a « name only » player's medical alerts are hidden from
    coaches (shown with the care consent)."""
    _name = 'sports.patient.critical.item'
    _inherit = ['sports.patient.critical.item', 'sc.coach.consent.mixin']

    _sc_consent_gate = 'basics'
