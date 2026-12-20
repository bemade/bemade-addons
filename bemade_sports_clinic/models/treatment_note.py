from datetime import timedelta

from odoo import models, fields, api, _
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools.misc import format_datetime

from odoo.addons.bemade_portal_kit.tools import pk_format_date


# Task 1413: the fields a portal edit may touch — the write() guard below only
# fires for these (a portal TP may never rewrite someone else's clinical
# content), so technical writes on other columns stay unaffected.
PORTAL_EDIT_FIELDS = ('note', 'date', 'injury_id', 'patient_id', 'user_id', 'event_id')

# Task 1815 (professional-order record keeping: CTSQ « tenue de dossier »
# art. 4, OPPQ « dossier client numérique »): a note is a DRAFT for
# NOTE_SIGN_GRACE after it was written, then SIGNED and permanent.
NOTE_SIGN_GRACE = timedelta(minutes=2)
# The signature stamp: written once, by _sc_sign only.
SIGN_FIELDS = ('state', 'signed_on', 'signed_by_id', 'signed_initials', 'signed_title')
# The strike-out: written once, by action_strike only.
STRIKE_FIELDS = ('struck', 'struck_reason', 'struck_by_id', 'struck_on')
# Everything a signed note may never change (the clinical content, its
# attribution, its signature and its strike-out).
LOCKED_FIELDS = PORTAL_EDIT_FIELDS + SIGN_FIELDS + STRIKE_FIELDS


def sc_initials(name):
    """First + last token of ``name``, uppercased ('' when empty)."""
    tokens = (name or '').split()
    if not tokens:
        return ''
    if len(tokens) == 1:
        return tokens[0][0].upper()
    return (tokens[0][0] + tokens[-1][0]).upper()


def sc_is_clinic_admin(user):
    user = user.sudo()
    return (user.has_group('bemade_sports_clinic.group_sports_clinic_admin')
            or user.has_group('base.group_system'))


class SignedRecordMixin(models.AbstractModel):
    """Task 1815: the draft → signed life cycle shared by treatment notes and
    their corrections. A record is a draft for ``NOTE_SIGN_GRACE`` after its
    creation (``create_date``), then locked: the guard methods refuse every
    change. ``_sc_sign`` stamps the signature (author, initials, professional
    title, date signed) — at the end of the grace when it is signed late
    (cron, render), at once with « Sign now »."""
    _name = 'sports.signed.record.mixin'
    _description = 'Signed clinical record (draft, then permanent)'

    state = fields.Selection(
        [('draft', 'Draft'), ('signed', 'Signed')], string='Signature',
        default='draft', required=True, readonly=True, copy=False, index=True,
        help="A draft can be changed by its author for 2 minutes; then it is "
             "signed and can never be changed or deleted.")
    signed_on = fields.Datetime(string='Signed on', readonly=True, copy=False)
    signed_by_id = fields.Many2one('res.users', string='Signed by', readonly=True, copy=False)
    signed_initials = fields.Char(string='Initials', readonly=True, copy=False)
    signed_title = fields.Char(string='Professional title', readonly=True, copy=False)
    signature_label = fields.Char(string='Signature', compute='_compute_signature_label')

    def _sc_author(self):
        """The user who signs (the record's author)."""
        return self.user_id

    @api.depends('state', 'signed_on', 'signed_initials', 'signed_title')
    def _compute_signature_label(self):
        for record in self:
            if record.state != 'signed':
                record.signature_label = ''
                continue
            who = ', '.join(part for part in (record.signed_initials, record.signed_title) if part)
            when = (record._sc_portal_datetime(record.signed_on) if record.signed_on else '')
            record.signature_label = _('Signed %(who)s · %(when)s', who=who, when=when)

    def _sc_portal_datetime(self, moment):
        return format_datetime(self.env, moment, tz=self.env.user.tz or self.env.context.get('tz'),
                               dt_format=TreatmentNote._PORTAL_DATETIME_FORMAT)

    def _sc_now(self):
        return self.env.cr.now()

    def _sc_grace_deadline(self):
        self.ensure_one()
        return self.create_date + NOTE_SIGN_GRACE if self.create_date else False

    def _sc_is_locked(self):
        """Signed, or its grace is over (the cron may not have run yet)."""
        self.ensure_one()
        if self.state == 'signed':
            return True
        deadline = self._sc_grace_deadline()
        return bool(deadline and deadline <= self._sc_now())

    def _sc_grace_seconds_left(self):
        self.ensure_one()
        if self._sc_is_locked():
            return 0
        deadline = self._sc_grace_deadline()
        return max(0, int((deadline - self._sc_now()).total_seconds())) if deadline else 0

    def _sc_sign(self, at=None):
        """Stamp the signature of the drafts in ``self``: ``at`` (default:
        the end of each one's grace, or now if earlier)."""
        now = self._sc_now()
        for record in self.sudo().filtered(lambda r: r.state == 'draft'):
            author = record._sc_author()
            moment = at or min(record._sc_grace_deadline() or now, now)
            record.with_context(sc_note_signing=True, mail_notrack=True).write({
                'state': 'signed',
                'signed_on': moment,
                'signed_by_id': author.id,
                'signed_initials': sc_initials(author.name),
                'signed_title': author.partner_id.sc_professional_title or False,
            })

    def _sc_sign_due(self):
        """Sign the drafts of ``self`` whose grace is over (a render signs
        what it shows, before the cron)."""
        due = self.sudo().filtered(lambda r: r.state == 'draft' and r._sc_is_locked())
        due._sc_sign()
        return self

    @api.model
    def _cron_sign_due(self):
        limit = self._sc_now() - NOTE_SIGN_GRACE
        self.sudo().search([('state', '=', 'draft'), ('create_date', '<=', limit)])._sc_sign()

    def action_sign_now(self):
        """« Sign now »: the author ends the grace early."""
        for record in self:
            if record.sudo()._sc_author() != record.env.user:
                raise AccessError(_('Only the author can sign this note.'))
        self._sc_sign(at=self._sc_now())
        return True

    def _sc_check_unlocked(self, vals=None):
        """Refuse any change of a locked record (``vals`` None: a deletion).
        Everyone — superuser included: a signed record is permanent."""
        raise NotImplementedError


class TreatmentNote(models.Model):
    _name = 'sports.treatment.note'
    _description = 'Treatment Note'
    _order = 'date desc, id desc'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'sports.signed.record.mixin']


 
    patient_id = fields.Many2one('sports.patient', string='Patient', required=True, ondelete='cascade', index=True, tracking=True)
    injury_id = fields.Many2one('sports.patient.injury', string='Injury', required=False, ondelete='cascade', index=True, tracking=True)
    # Task 1398: where the note was taken. Optional by design — notes captured
    # from the injury or player pages have no event, and must keep working
    # exactly as before. Set by the clinic worklist's docked capture form so a
    # note can be attributed to the clinic it was written at (and so #1399 can
    # later report notes-per-clinic). ondelete='set null': deleting an event
    # must never delete the clinical record written at it.
    event_id = fields.Many2one(
        'sports.event', string='Event', required=False, ondelete='set null',
        index=True, tracking=True,
        help="The event — typically a clinic — this note was captured at. "
             "Empty for notes written from the injury or player pages.")
    note = fields.Text(string='Note', required=True, tracking=True)
    date = fields.Date(string='Date', default=fields.Date.context_today, required=True, tracking=True)
    user_id = fields.Many2one('res.users', string='Added By', default=lambda self: self.env.user, required=True, tracking=True)
    note_type = fields.Selection([
        ('general', 'General Note'),
        ('injury', 'Injury-specific')
    ], string='Note Type', compute='_compute_note_type', store=True)
    author_initials = fields.Char(
        string='Author Initials',
        compute='_compute_author_initials',
        help="Initials of the note author, for compact list/portal display.",
    )
    # Task 1413: « modified on <date> by <initials> » for the portal rows —
    # empty until the note was actually edited after its creation.
    modified_label = fields.Char(
        string='Modified Label', compute='_compute_modified_label',
        help="Portal caption shown under an edited note; empty for a note "
             "that was never edited after being added.")
    modified_by_name = fields.Char(
        string='Modified By', compute='_compute_modified_label')
    # Owner review 2026-10-11: the portal shows the author's full name and
    # « <date> <time> » (the time the note was written).
    portal_when_label = fields.Char(
        string='Written On', compute='_compute_portal_when_label',
        help="Portal caption: the note's date with the time it was written "
             "(viewer's time zone); the date alone when the note is dated "
             "another day than it was written (e.g. backdated).")

    # Task 1815: « Biffer » — the note was entered in error (wrong player,
    # wrong visit). It stays legible (struck through) with who / when / why
    # and leaves the summaries (``_sc_summary_domain``).
    struck = fields.Boolean(string='Struck out', readonly=True, copy=False, index=True)
    struck_reason = fields.Text(string='Strike-out reason', readonly=True, copy=False)
    struck_by_id = fields.Many2one('res.users', string='Struck out by', readonly=True, copy=False)
    struck_on = fields.Datetime(string='Struck out on', readonly=True, copy=False)
    struck_label = fields.Char(string='Strike-out', compute='_compute_struck_label')
    # Task 1815: « Corriger » — dated, signed complementary notes under the
    # original (which is never changed).
    correction_ids = fields.One2many(
        'sports.treatment.note.correction', 'note_id', string='Corrections', readonly=True)
    correction_label = fields.Char(string='Corrected', compute='_compute_correction_label')

    # Babel pattern: « 11 oct. 2026 14:32 » / « 11 Oct 2026 14:32 ».
    _PORTAL_DATETIME_FORMAT = "d MMM y HH:mm"

    def _portal_datetime(self, moment):
        return format_datetime(self.env, moment, tz=self.env.user.tz or self.env.context.get('tz'),
                               dt_format=self._PORTAL_DATETIME_FORMAT)

    @api.depends('date', 'create_date')
    def _compute_portal_when_label(self):
        for record in self:
            written = record.create_date
            if written and record.date == fields.Date.context_today(record, timestamp=written):
                record.portal_when_label = record._portal_datetime(written)
            else:
                # Task 1807: the kit's medium date (was ISO for fr_CA).
                record.portal_when_label = pk_format_date(record.env, record.date) if record.date else ''

    @api.depends('struck', 'struck_on', 'struck_by_id', 'struck_reason')
    def _compute_struck_label(self):
        for record in self:
            if not record.struck:
                record.struck_label = ''
                continue
            record.struck_label = _(
                'Struck out on %(when)s by %(name)s: %(reason)s',
                when=record._portal_datetime(record.struck_on) if record.struck_on else '',
                name=record.sudo().struck_by_id.name or '',
                reason=record.struck_reason or '')

    @api.depends('correction_ids', 'correction_ids.create_date', 'correction_ids.user_id')
    def _compute_correction_label(self):
        for record in self:
            last = record.sudo().correction_ids.sorted(lambda c: (c.create_date, c.id))[-1:]
            if not last:
                record.correction_label = ''
                continue
            record.correction_label = _(
                'Corrected on %(when)s by %(name)s',
                when=record._portal_datetime(last.create_date) if last.create_date else '',
                name=last.user_id.name or '')

    @api.model
    def _sc_summary_domain(self):
        """Task 1815: the notes a summary / digest / count may use — never a
        struck-out one."""
        return [('struck', '=', False)]

    @api.depends('injury_id')
    def _compute_note_type(self):
        """Determine whether this is a general note or injury-specific"""
        for record in self:
            record.note_type = 'injury' if record.injury_id else 'general'

    @staticmethod
    def _initials(name):
        """First + last token of ``name``, uppercased ('' when empty)."""
        return sc_initials(name)

    @api.depends('user_id', 'user_id.name')
    def _compute_author_initials(self):
        """Derive the author's initials (first + last token, uppercased)."""
        for record in self:
            record.author_initials = self._initials(record.user_id.name)

    def _is_modified(self):
        """True when the note was written to after its creation (task 1413).

        Same-transaction writes share the creation timestamp (cr.now() is
        cached per transaction), so a freshly created note never counts as
        modified; the one-second slack covers sub-second technical writes."""
        self.ensure_one()
        return bool(
            self.write_date and self.create_date
            and self.write_date > self.create_date + timedelta(seconds=1))

    @api.depends('write_date', 'create_date', 'write_uid', 'write_uid.name')
    def _compute_modified_label(self):
        for record in self:
            if not record._is_modified():
                record.modified_label = ''
                record.modified_by_name = ''
                continue
            editor = record.sudo().write_uid
            record.modified_by_name = editor.name or ''
            # Owner review 2026-10-11: date + time and the full name.
            record.modified_label = _(
                'modified on %(when)s by %(name)s',
                when=record._portal_datetime(record.write_date),
                name=editor.name or '')

    # ------------------------------------------------------------------
    # Task 1413: portal edit permission — author or clinic admin
    # ------------------------------------------------------------------
    def _can_portal_edit(self, user=None):
        """May ``user`` (default: the current user) edit this note from the
        portal? The author (``user_id``) may, and so may a clinic
        administrator (internal Sports Clinic admin group or base.group_system).
        Evaluated with sudo on the record: the caller decides whether the user
        may SEE the note (patient access check) — this only says who may
        change it. Task 1815: only while the note is a draft (2 minutes)."""
        self.ensure_one()
        if self._sc_is_locked():
            return False
        return self._sc_is_author_or_admin(user)

    def _sc_is_author_or_admin(self, user=None):
        self.ensure_one()
        user = (user or self.env.user).sudo()
        return sc_is_clinic_admin(user) or self.sudo().user_id == user

    def _can_amend(self, user=None):
        """Task 1815: may ``user`` correct or strike out this note? A signed
        (locked) note, not struck out, by its author or a clinic admin."""
        self.ensure_one()
        return bool(self._sc_is_locked() and not self.struck
                     and self._sc_is_author_or_admin(user))

    def _can_discard(self, user=None):
        """Task 1815: the author (or a clinic admin) discards a draft."""
        self.ensure_one()
        return bool(not self._sc_is_locked() and self._sc_is_author_or_admin(user))

    def _sc_card_state(self, user=None):
        """What a note card offers ``user`` (task 1815)."""
        self.ensure_one()
        user = user or self.env.user
        self._sc_sign_due()
        self.sudo().correction_ids._sc_sign_due()
        locked = self._sc_is_locked()
        own = self.sudo().user_id == user.sudo()
        return {
            'draft': not locked,
            'can_sign': not locked and own,
            'can_discard': self._can_discard(user),
            'can_amend': self._can_amend(user),
            'seconds_left': self._sc_grace_seconds_left(),
        }

    def _sc_check_unlocked(self, vals=None):
        """Task 1815: a signed note (or one whose grace is over) is
        permanent — for everyone, superuser included. Allowed on it: the
        signature stamp (``sc_note_signing``, a draft only), the strike-out
        (``sc_note_striking``, once), a patient merge moving a duplicate's
        notes (``sc_patient_merge``) and an admin's wrong-player injury move
        (``sc_injury_move``), and every other column (mail bookkeeping)."""
        ctx = self.env.context
        for record in self:
            if not record._sc_is_locked():
                continue
            if vals is None:
                raise UserError(_('A signed treatment note cannot be deleted.'))
            touched = set(vals) & set(LOCKED_FIELDS)
            if ctx.get('sc_note_signing') and record.state == 'draft':
                touched -= set(SIGN_FIELDS)
            if ctx.get('sc_note_striking') and not record.struck:
                touched -= set(STRIKE_FIELDS)
            if ctx.get('sc_patient_merge') or ctx.get('sc_injury_move'):
                touched -= {'patient_id'}
            if touched:
                raise UserError(_(
                    'This treatment note is signed and can no longer be changed. '
                    'Use « Correct » to add a correction, or « Strike out » if it '
                    'was entered in error.'))

    def write(self, vals):
        """Defence in depth for the portal edit route (task 1413): a portal
        user — sudo or not — may only rewrite the clinical content of notes
        they authored (or, as a clinic admin, any note). Internal users keep
        the ACL / record-rule behaviour they have today. Task 1815: a signed
        note is never rewritten (``_sc_check_unlocked``)."""
        if vals:
            self._sc_check_unlocked(vals)
        if vals and any(f in vals for f in PORTAL_EDIT_FIELDS):
            user = self.env.user
            if user._is_portal():
                for record in self:
                    if not record._can_portal_edit(user) and not (
                            self.env.context.get('sc_patient_merge') or self.env.context.get('sc_injury_move')):
                        raise AccessError(_(
                            'Only the author of a treatment note (or an '
                            'administrator) can edit it.'))
        return super().write(vals)

    def unlink(self):
        """Task 1815: a signed note is never deleted (a draft may be
        discarded by its author within the grace)."""
        self._sc_check_unlocked()
        return super().unlink()

    # ------------------------------------------------------------------
    # Task 1815: discard, correct, strike out
    # ------------------------------------------------------------------
    def action_discard(self):
        for record in self:
            if not record._can_discard(record.env.user):
                if record._sc_is_locked():
                    raise UserError(_('This note is signed: it can no longer be discarded.'))
                raise AccessError(_('Only the author can discard this note.'))
        self.sudo().unlink()
        return True

    def _sc_check_amend(self):
        self.ensure_one()
        if not self._sc_is_locked():
            raise UserError(_('This note is still a draft: edit it instead.'))
        if self.struck:
            raise UserError(_('This note is struck out.'))
        if not self._sc_is_author_or_admin(self.env.user):
            raise AccessError(_('Only the author of the note (or an administrator) can do this.'))

    def action_correct(self, text, reason=None):
        """« Correct »: a dated, attributed correction under the original."""
        self.ensure_one()
        self._sc_check_amend()
        text = (text or '').strip()
        if not text:
            raise UserError(_('Please enter the correction.'))
        self._sc_sign_due()
        correction = self.env['sports.treatment.note.correction'].sudo().create({
            'note_id': self.id,
            'text': text,
            'reason': (reason or '').strip() or False,
            'user_id': self.env.user.id,
        })
        self.sudo().message_post(body=_('Correction added by %s.', self.env.user.name))
        return correction.with_env(self.env)

    def action_strike(self, reason):
        """« Strike out »: the note was entered in error. It stays legible."""
        self.ensure_one()
        self._sc_check_amend()
        reason = (reason or '').strip()
        if not reason:
            raise UserError(_('Please say why the note is struck out.'))
        self._sc_sign_due()
        self.sudo().with_context(sc_note_striking=True, mail_notrack=True).write({
            'struck': True,
            'struck_reason': reason,
            'struck_by_id': self.env.user.id,
            'struck_on': self._sc_now(),
        })
        self.sudo().message_post(body=_('Struck out by %s.', self.env.user.name))
        return True

    @api.constrains('note')
    def _check_note_content(self):
        """Ensure treatment notes have content"""
        for record in self:
            if not record.note or not record.note.strip():
                raise ValidationError(_('Treatment note cannot be empty.'))
    
    @api.constrains('injury_id', 'patient_id')
    def _check_injury_patient_match(self):
        """Ensure the injury belongs to the selected patient"""
        for record in self:
            if record.injury_id and record.injury_id.patient_id != record.patient_id:
                raise ValidationError(_('The injury must belong to the selected patient.'))


class TreatmentNoteCorrection(models.Model):
    """Task 1815: a correction of a signed treatment note — a complementary
    note dated the day it was written, signed by its author, shown under the
    original (which never changes). A draft for 2 minutes, then permanent."""
    _name = 'sports.treatment.note.correction'
    _description = 'Treatment Note Correction'
    _inherit = ['sports.signed.record.mixin']
    _order = 'create_date asc, id asc'

    note_id = fields.Many2one(
        'sports.treatment.note', string='Treatment note', required=True,
        ondelete='restrict', index=True, readonly=True)
    patient_id = fields.Many2one(related='note_id.patient_id', store=True, index=True)
    text = fields.Text(string='Correction', required=True)
    reason = fields.Char(string='Reason')
    user_id = fields.Many2one(
        'res.users', string='Author', required=True, readonly=True,
        default=lambda self: self.env.user)
    when_label = fields.Char(string='Written on', compute='_compute_when_label')

    @api.depends('create_date')
    def _compute_when_label(self):
        for record in self:
            record.when_label = (record._sc_portal_datetime(record.create_date)
                                 if record.create_date else '')

    def _sc_check_unlocked(self, vals=None):
        ctx = self.env.context
        for record in self:
            if not record._sc_is_locked():
                if vals is None or ctx.get('sc_note_signing'):
                    continue
                if record.user_id != self.env.user and not self.env.su:
                    raise AccessError(_('Only the author can change this correction.'))
                if set(vals) & {'note_id', 'user_id'}:
                    raise UserError(_('A correction stays on its note.'))
                continue
            if vals is None:
                raise UserError(_('A signed correction cannot be deleted.'))
            touched = set(vals) - {'patient_id'}
            if ctx.get('sc_note_signing') and record.state == 'draft':
                touched -= set(SIGN_FIELDS)
            if touched:
                raise UserError(_('This correction is signed and can no longer be changed.'))

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        for record in records:
            if not record.note_id._sc_is_locked():
                raise UserError(_('Only a signed note can be corrected.'))
        return records

    def write(self, vals):
        if vals:
            self._sc_check_unlocked(vals)
        return super().write(vals)

    def unlink(self):
        self._sc_check_unlocked()
        return super().unlink()
