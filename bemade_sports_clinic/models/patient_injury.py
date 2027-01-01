from odoo import models, fields, api, _
from datetime import datetime, date, timedelta
from odoo.exceptions import ValidationError, UserError, AccessError
from odoo.http import request

from odoo.addons.bemade_portal_kit.tools import pk_format_date
import logging

from .sc_patient_owner_guard import sc_check_patient_unchanged

_logger = logging.getLogger(__name__)


# Summary marker of the verification To-Do created by
# _cron_create_injury_verification_tasks (task 1409: the To-Do now lives on the
# PATIENT with a technical injury_id link; the summary carries the
# « [Injury: <diagnosis>] » prefix, so callers match the marker with ilike).
VERIFY_INJURY_SUMMARY = "Verify injury"
# Task 1661: the To-Do summary is now translated (« Vérifier la blessure »
# in fr_CA); the lookups match both the English marker and the French one.
VERIFY_INJURY_SUMMARY_FR = "Vérifier la blessure"


def legacy_change_emails_enabled(env):
    """Task 1269: master switch for the three legacy per-change follower emails
    (play-status update, injury field-edit, internal-note). Default OFF — those
    per-change pushes are replaced by the 5-min aggregated urgent-notification
    cron plus the dashboard/daily-digest surfaces. Kept behind a config flag so
    the old behaviour can be restored without a code change."""
    raw = env['ir.config_parameter'].sudo().get_param(
        'bemade_sports_clinic.legacy_change_emails_enabled')
    if raw is None or raw is False:
        return False
    return str(raw).strip().lower() not in ('', '0', 'false', 'none')


def history_author_uid(env):
    """The authenticated author of an audit-history row (tasks 1241, 1601).

    Portal saves often go through ``record.sudo().write(vals)``, which rebinds
    the environment to the superuser; an audit trail must credit the human
    behind the request, so when running as sudo inside an HTTP request the
    session uid is recovered instead."""
    if env.su and request and request.session and request.session.uid:
        return request.session.uid
    return env.uid


def history_stamp_date(record, when):
    """``when`` (a UTC datetime) as the reader's local date, formatted in the
    reader's lang — the date half of the « … on <date> by <author> » stamps
    (tasks 1406, 1601)."""
    # Task 1807: the kit's medium date, « 4 déc. 2026 » (was the language's
    # date_format: ISO for fr_CA).
    return pk_format_date(record.env, fields.Date.context_today(record, timestamp=when))


external_tracking_fields = {
    "diagnosis",
    "predicted_resolution_date",
    "resolution_date",
    "external_notes",
}

# Include only fields not already included in external_tracking_fields here
internal_tracking_fields = {
    "internal_notes",
    "parental_consent",
}

# Task 1241: note fields snapshotted to the append-only
# sports.injury.note.history audit model on every real change.
note_history_scope_by_field = {
    "internal_notes": "internal",
    "external_notes": "external",
}

# Task 1631: the stage order — a move to an earlier stage is a « backward »
# move (a correction), which proposes to undo the dates that followed.
STAGE_ORDER = {"unverified": 0, "active": 1, "resolved": 2}

# --- Team-dashboard propagation (task 1272) ---------------------------------
# Injury field changes that are clinically/externally visible -> bump BOTH the
# coach and TP rollups (unless the injury is hidden from coaches). Note fields
# (internal_notes/external_notes) are deliberately NOT here: they are handled
# once, at the source, by the sports.injury.note.history create hook, so they
# are never double-counted.
dashboard_external_injury_fields = {
    "diagnosis",
    "stage",
    "severity",
    "predicted_resolution_date",
    "resolution_date",
    "body_location",
    "injury_type",
}
# Internal/administrative changes -> TP rollup only.
dashboard_internal_injury_fields = {
    "parental_consent",
}


class PatientInjury(models.Model):
    _name = "sports.patient.injury"
    _description = "Patient Injury"
    _inherit = ["mail.thread", "mail.activity.mixin"]
    _rec_name = "diagnosis"
    _order = "create_date desc, id desc"

    @api.model
    def _today(self):
        """Get the current date in the user's time zone."""
        return datetime.now(self.env.tz)

    # TODO: Find a way to improve notifications sent about tracking injury details

    patient_id = fields.Many2one(
        comodel_name="sports.patient",
        string="Patient",
        readonly=True,
        required=True,
        ondelete="cascade",
    )
    patient_name = fields.Char(related="patient_id.name")
    # Task 1815: injuries are archived, never deleted (« Archive » hides
    # them from the lists and dashboards; « Restore » brings them back).
    active = fields.Boolean(default=True, tracking=True)
    diagnosis = fields.Char(tracking=True)

    injury_date = fields.Date(
        string="Date of Injury",
        default=_today,
    )
    injury_date_na = fields.Boolean(string="N/A", default=False)
    # Task 1544: staff + portal treatment professionals only. Coaches have
    # record access to their teams' non-hidden injuries, so without field
    # groups they could read this through JSON-RPC. Code that builds coach-
    # facing output must not read it as the coach (see _card_injury_detail).
    # Task 1582: each note is ONE « current state » text — a save replaces
    # it, every version stays in sports.injury.note.history.
    internal_notes = fields.Text(
        tracking=True,
        help="Current state (replaces the previous text; the history keeps the versions)",
        groups="base.group_user,bemade_sports_clinic.group_portal_treatment_professional",
    )
    external_notes = fields.Text(
        tracking=True,
        help="Current state (replaces the previous text; the history keeps the versions)",
    )
    predicted_resolution_date = fields.Date(tracking=True)
    resolution_date = fields.Date(
        tracking=True, help="The date when the injury was actually resolved."
    )
    stage = fields.Selection(
        selection=[
            ("unverified", "Unverified"),
            ("active", "Active"),
            ("resolved", "Resolved")
        ],
        string="Status",
        default="unverified",
        tracking=True,
        copy=False,
        help="""
        - Unverified: Injury has been reported but not yet verified by a treatment professional
        - Active: Injury has been verified and is being treated
        - Resolved: Injury has been resolved
        """
    )
    hidden_from_coaches = fields.Boolean(
        string="Hidden from Coaches",
        default=False,
        tracking=True,
        help="When checked, team coaches cannot see this injury in the portal "
             "or anywhere else. Treatment professionals and clinic admins "
             "still see it normally.",
    )
    # Task 1816: retired — read-only history (the player-level consent,
    # sports.consent.record, replaces it); never converted.
    parental_consent = fields.Selection(
        string="Former parent consent",
        readonly=True,
        selection=[("yes", "Yes"), ("no", "No"), ("na", "Not Applicable")],
        help="Whether the patient has given their consent to share injury details with their parents.",
        tracking=True,
    )
    
    # Fields for injury categorization - using Char instead of foreign keys
    # NOTE: These fields are currently retained for potential future use.
    # They provide structured injury categorization that may be valuable for
    # reporting, analytics, or enhanced injury tracking features.
    body_location = fields.Char(
        string="Body Location",
        help="The anatomical location of the injury (retained for future use)",
        tracking=True,
    )
    
    injury_type = fields.Char(
        string="Injury Type",
        help="The type of injury (e.g., sprain, fracture, strain) - retained for future use",
        tracking=True,
    )
    
    severity = fields.Selection(
        selection=[
            ("mild", "Mild"),
            ("moderate", "Moderate"),
            ("severe", "Severe"),
        ],
        string="Severity",
        help="The assessed severity of the injury (retained for future use)",
        tracking=True,
    )
    
    # Relations to new models
    # Now treatment notes are linked to patient primarily, but can be optionally linked to injuries
    treatment_note_ids = fields.One2many(
        comodel_name='sports.treatment.note',
        inverse_name='injury_id',
        string='Treatment Notes',
        help='Treatment notes specifically linked to this injury'
    )
    treatment_note_count = fields.Integer(
        string='Treatment Note Count',
        compute='_compute_treatment_note_count'
    )
    document_ids = fields.One2many(
        comodel_name='sports.injury.document',
        inverse_name='injury_id',
        string='Documents'
    )
    document_count = fields.Integer(
        string='Document Count',
        compute='_compute_document_count'
    )
    activity_count = fields.Integer(
        string='Activity Count',
        compute='_compute_activity_count'
    )
    note_history_ids = fields.One2many(
        comodel_name='sports.injury.note.history',
        inverse_name='injury_id',
        string='Note History',
        readonly=True,
        help='Append-only audit trail of internal/external note changes.',
    )
    # Task 1406: « Last note on <date> by <author> » read from the newest
    # note-history row of each scope — shown under the note fields (portal
    # page / #1412 modal, clinic dossier cards, backend form) so nobody
    # types date + name into the note text any more. Empty when the scope
    # has no history. compute_sudo: the history model is read-only and
    # rule-gated for portal users, the stamp is plain display text.
    last_internal_note_info = fields.Char(
        string='Last internal note',
        compute='_compute_last_note_info',
        compute_sudo=True,
    )
    last_external_note_info = fields.Char(
        string='Last external note',
        compute='_compute_last_note_info',
        compute_sudo=True,
    )

    @api.depends('treatment_note_ids')
    def _compute_treatment_note_count(self):
        for record in self:
            record.treatment_note_count = len(record.treatment_note_ids)
            
    @api.depends('document_ids')
    def _compute_document_count(self):
        for record in self:
            record.document_count = len(record.document_ids)
    
    def _compute_activity_count(self):
        for rec in self:
            rec.activity_count = self.env['mail.activity'].search_count([
                ('res_model', '=', 'sports.patient.injury'),
                ('res_id', '=', rec.id)
            ])
    
    @api.constrains("injury_date_na", "injury_date")
    def constrain_date_blank_only_if_na(self):
        for rec in self:
            if not rec.injury_date_na and not rec.injury_date:
                raise ValidationError(
                    _("If injury date is not set, the N/A box must be checked.")
                )

    @api.onchange("injury_date_na")
    def _onchange_injury_date_na(self):
        for rec in self:
            if rec.injury_date_na:
                rec.injury_date = None

    @api.onchange("injury_date")
    def _onchange_injury_date(self):
        for rec in self:
            if rec.injury_date:
                rec.injury_date_na = False

    def action_verify_injury(self):
        """Verify an injury, changing its status from unverified to active.
        Only treatment professionals or internal users with appropriate rights can verify injuries."""
        self.ensure_one()
        if self.stage != "unverified":
            raise UserError(_("Only unverified injuries can be verified."))
        
        # Check if current user is a treatment professional or has appropriate rights.
        # Portal treatment professionals must be allowed too: the portal injury
        # verify route/button is exposed to them and gates team access separately
        # (controllers.verify_injury -> _check_access_to_injury).
        if not (self.env.user.has_group('bemade_sports_clinic.group_sports_clinic_treatment_professional') or
                self.env.user.has_group('bemade_sports_clinic.group_portal_treatment_professional') or
                self.env.user.has_group('base.group_system')):
            raise AccessError(_("Only treatment professionals can verify injuries."))
            
        self.write({'stage': 'active'})
        self._after_verify()
        return True

    def _after_verify(self):
        """What verifying an injury does besides the stage (task 1612: the
        « Verify » button AND the app's status selector call it): log
        « Injury verified by … » and close the open verification To-Dos."""
        for injury in self:
            injury.message_post(body=_("Injury verified by %s") % self.env.user.name)
        self._close_verify_activities()

    def _close_verify_activities(self):
        """Close the open verification To-Dos about the injuries in self.
        Task 1409: they live on the patient and are keyed by the technical
        injury_id link (whatever their res_model). Task 1604: called on ANY
        transition out of « unverified » (see ``write``), not only a verify."""
        verif_acts = self.env['mail.activity'].sudo().search(
            self._verify_activity_domain() + [('active', '=', True)]
        )
        if verif_acts:
            verif_acts.action_done()

    def _activity_summary_prefix(self):
        """User-visible context prefix for an activity about this injury
        (task 1409): « [Injury: <diagnosis>] » (fr_CA « [Blessure : …] »)."""
        self.ensure_one()
        if self.hidden_from_coaches:
            # Law 25 (dev-review 2026-08-21): coaches can read patient-level
            # activities of their teams, so a hidden injury's diagnosis must
            # not travel in the title.
            return _("[Injury] ")
        return _("[Injury: %s] ", self.diagnosis or '')

    def _verify_activity_domain(self):
        """mail.activity domain of the open-or-not verification To-Dos about
        the injuries in self (task 1409: keyed on injury_id + summary marker)."""
        return [
            ('injury_id', 'in', self.ids or [0]),
            '|',
            ('summary', 'ilike', VERIFY_INJURY_SUMMARY),
            ('summary', 'ilike', VERIFY_INJURY_SUMMARY_FR),
        ]

    def _verify_activity_summary(self):
        """« [Injury: <diagnosis>] Verify injury », rendered in the context
        language (call it with the ASSIGNEE's lang — task 1661: the suffix is
        translated too, fr_CA « Vérifier la blessure »)."""
        self.ensure_one()
        return self._activity_summary_prefix() + self.env._("Verify injury")
        
    @api.model
    def _sc_clear_resolved_predicted_dates(self):
        """Review fixes 2026-10-18 (post-migrate 19.0.1.86.0): null the
        predicted resolution date of every already-RESOLVED injury, in SQL —
        no tracking, no chatter, no digest bump (a data cleanup, not a
        change anyone made). Unresolved injuries are left alone (even those
        carrying a resolution date). Returns the number of rows cleared."""
        self.env.flush_all()
        self.env.cr.execute("""
            UPDATE sports_patient_injury
               SET predicted_resolution_date = NULL
             WHERE stage = 'resolved'
               AND predicted_resolution_date IS NOT NULL
        """)
        count = self.env.cr.rowcount
        self.invalidate_model(['predicted_resolution_date'])
        return count

    def action_resolve_injury(self, resolution_date=None):
        """Mark an injury as resolved, on ``resolution_date`` (task 1604: the
        app's « Résoudre » confirms a date) or today."""
        self.ensure_one()
        if self.stage == "resolved":
            return True

        self.write({
            'stage': 'resolved',
            'resolution_date': resolution_date or fields.Date.context_today(self)
        })
        message = _("Injury marked as resolved by %s") % self.env.user.name
        self.message_post(body=message)
        return True

    # ------------------------------------------------------------------
    # Task 1631 — the injury card's pill dropdowns and backward moves
    # ------------------------------------------------------------------
    _SC_STAGE_TONES = {'unverified': 'yellow', 'active': 'red', 'resolved': 'green'}
    _SC_CONSENT_TONES = {'yes': 'green', 'no': 'red', 'na': 'ghost', '': 'yellow'}
    _SC_VISIBILITY_TONES = {'0': 'ghost', '1': 'yellow'}

    def _pk_pill_target(self, field, old_value):
        self.ensure_one()
        return {
            'model': self._name,
            'id': self.id,
            'field': field,
            'write_date': fields.Datetime.to_string(self.sudo().write_date),
            'old_value': old_value,
        }

    @staticmethod
    def _sc_pill(key, text, menu_label, value, tone, options, target):
        return {
            'key': key, 'label': menu_label, 'menu_label': menu_label,
            'value': value, 'text': text, 'title': text, 'tone': tone, 'icon': '',
            'options': options, 'target': target,
        }

    def _sc_stage_pill(self):
        """Task 1631: the card header's status pill (``bemade_portal_kit.pk_status_pill_select``).
        Every transition is offered (fixing a mistake is the point):
        « Actif » from « Non vérifié » is the verify action and « Résolu »
        from an unresolved status the resolve sheet (``action``, handled by
        sc_injury_quick.js); the other (backward) picks post ``stage``."""
        self.ensure_one()
        env = self.env
        stage = self.stage
        labels = dict(self._fields['stage']._description_selection(env))
        options = []
        for value, label in labels.items():
            action = None
            if value == 'active' and stage == 'unverified':
                action = 'injury.verify'
            elif value == 'resolved' and stage != 'resolved':
                action = 'injury.resolve'
            options.append({
                'value': value, 'label': label, 'icon': '',
                'tone': self._SC_STAGE_TONES.get(value, 'ghost'),
                'checked': value == stage, 'disabled': False, 'hint': '',
                'post': value, 'action': action,
                'from': stage if action == 'injury.resolve' else None,
            })
        return self._sc_pill(
            'stage', labels.get(stage, ''), env._("Injury status"), stage,
            self._SC_STAGE_TONES.get(stage, 'ghost'), options,
            self._pk_pill_target('stage', stage))

    def _sc_flag_pills(self):
        """Task 1631: the Details row's « Consentement parental » and
        « Visibilité » pills, ``[consent, visibility]`` (blank consent =
        yellow « To be specified », pickable)."""
        self.ensure_one()
        env = self.env
        consent = self.parental_consent or ''
        consent_labels = dict(self._fields['parental_consent']._description_selection(env))
        consent_labels[''] = env._("To be specified")
        consent_options = [{
            'value': value, 'label': label, 'icon': '',
            'tone': self._SC_CONSENT_TONES[value],
            'checked': value == consent, 'disabled': False, 'hint': '', 'post': value,
        } for value, label in consent_labels.items()]
        hidden = '1' if self.hidden_from_coaches else '0'
        visibility_labels = {'0': env._("Coaches"), '1': env._("Hidden")}
        visibility_options = [{
            'value': value, 'label': label, 'icon': '',
            'tone': self._SC_VISIBILITY_TONES[value],
            'checked': value == hidden, 'disabled': False, 'hint': '', 'post': value,
        } for value, label in visibility_labels.items()]
        return [
            self._sc_pill(
                'consent',
                env._("Former parent consent: %(value)s", value=consent_labels[consent]),
                env._("Former parent consent"), consent, self._SC_CONSENT_TONES[consent],
                consent_options, self._pk_pill_target('parental_consent', consent)),
            self._sc_pill(
                'visibility',
                env._("Visibility: %(value)s", value=visibility_labels[hidden]),
                env._("Visibility"), hidden, self._SC_VISIBILITY_TONES[hidden],
                visibility_options, self._pk_pill_target('hidden_from_coaches', hidden)),
        ]

    def _sc_predicted_before_resolve(self):
        """Task 1631: the predicted resolution date the last resolve wiped
        (read from the mail tracking of ``predicted_resolution_date``: the
        newest change to « empty » gives its old value), or False when the
        field holds a date or no such tracking exists."""
        self.ensure_one()
        if self.predicted_resolution_date:
            return False
        field = self.env['ir.model.fields']._get(self._name, 'predicted_resolution_date')
        tracking = self.env['mail.tracking.value'].sudo().search([
            ('field_id', '=', field.id),
            ('mail_message_id.model', '=', self._name),
            ('mail_message_id.res_id', '=', self.id),
        ], order='id desc', limit=1)
        if not tracking or tracking.new_value_datetime or not tracking.old_value_datetime:
            return False
        return tracking.old_value_datetime.date()

    def _sc_log_moved_back(self):
        """Task 1631: « Injury moved back to <status> by <user> » on the
        injury's chatter (a backward move from the app's status pill)."""
        labels = dict(self._fields['stage']._description_selection(self.env))
        for injury in self:
            injury.message_post(body=_(
                "Injury moved back to %(stage)s by %(user)s",
                stage=labels.get(injury.stage, injury.stage), user=self.env.user.name))

    # Task 1269 dead-code cleanup: a first ``create`` was defined here and
    # immediately shadowed by the fuller ``@api.model_create_multi`` override
    # below (Python keeps the last definition), so it never executed. Its
    # side-effects are already covered by the active override — treatment-
    # professional subscriptions via ``_manage_treatment_professional_subscriptions``
    # and injury follower propagation via ``patient_id.recompute_followers()``
    # (which subscribes the team-staff follower set onto each injury). The only
    # unique behaviour was a chatter post carrying the injury *diagnosis* onto
    # the patient thread — dead code, and PHI we deliberately do NOT resurrect.
    # The shadow is removed here so the single active ``create`` is the only one.

    def _note_history_author_id(self):
        """Resolve the authenticated author for note-history rows (task 1241).
        Task 1601: shared with the training recommendation history
        (``history_author_uid``)."""
        return history_author_uid(self.env)

    def _last_note_history(self, scope):
        """The newest sports.injury.note.history row of ``scope`` for this
        injury (by note_datetime, then id), or an empty recordset (task 1406).
        Reads through sudo: the history model is read-only / rule-gated for
        portal users and the caller only needs date + author."""
        self.ensure_one()
        rows = self.sudo().note_history_ids.filtered(lambda r: r.scope == scope)
        return rows.sorted(key=lambda r: (r.note_datetime, r.id), reverse=True)[:1]

    def _format_last_note_info(self, row):
        """« Last note on <date> by <author> » for a history row, the date in
        the reader's tz / lang; '' when there is no row; « — » when the author
        is gone (task 1406)."""
        if not row:
            return ''
        return _(
            'Last note on %(date)s by %(author)s',
            date=history_stamp_date(self, row.note_datetime),
            author=row.author_id.name or '—',
        )

    @api.depends('note_history_ids.scope', 'note_history_ids.note_datetime',
                 'note_history_ids.author_id')
    def _compute_last_note_info(self):
        for injury in self:
            injury.last_internal_note_info = injury._format_last_note_info(
                injury._last_note_history('internal'))
            injury.last_external_note_info = injury._format_last_note_info(
                injury._last_note_history('external'))

    def _prepare_note_history_vals(self, vals):
        """Build sports.injury.note.history vals for note fields that actually
        change in ``vals``, comparing old vs new per record. A save that
        doesn't change the field produces no row (task 1241).

        Task 1404: comparison is strip-normalized so whitespace-only diffs
        log nothing. Stored content stays raw (un-stripped); normalization is
        for comparison only.

        Owner review 2026-10-14 (supersedes 1404's « a clear logs nothing »):
        a genuine clear — a non-empty note made essentially empty — IS
        recorded, as ONE empty-content row (the history shows it « Cleared »,
        like the training recommendation's). Empty -> whitespace-only still
        logs nothing (nothing was there to clear)."""
        changed_fields = [f for f in note_history_scope_by_field if f in vals]
        if not changed_fields:
            return []
        history_vals = []
        author_id = self._note_history_author_id()
        now = fields.Datetime.now()
        for rec in self:
            for fname in changed_fields:
                old_norm = (rec[fname] or "").strip()
                new_norm = (vals.get(fname) or "").strip()
                if old_norm == new_norm:
                    continue
                history_vals.append({
                    'injury_id': rec.id,
                    'scope': note_history_scope_by_field[fname],
                    # A clear: an empty row (rendered « Cleared »).
                    'content': vals.get(fname) if new_norm else '',
                    'author_id': author_id,
                    'note_datetime': now,
                })
        return history_vals

    def _sc_check_external_notes_writer(self, vals_list):
        """Owner decision 2026-10-25 (#1675): the external note is written by
        treatment professionals only. A share (portal) user who is not a
        portal therapist — a coach — gets an AccessError for any
        ``external_notes`` in ``vals``, whatever the path (app, legacy
        portal, RPC). Internal users and the superuser (imports, merges,
        crons, the controllers' sudo writes) are not concerned."""
        if self.env.su or not any('external_notes' in vals for vals in vals_list):
            return
        user = self.env.user
        if not user.share:
            return
        if user.has_group('bemade_sports_clinic.group_portal_treatment_professional'):
            return
        raise AccessError(_("Only treatment professionals can edit an injury's external notes."))

    def write(self, vals):
        """Override write to refresh follower subtypes when internal notes change."""
        # Adversarial review 2026-10-22: never moved onto another player.
        # Task 1815: except by a clinic admin's « Move to another player »
        # (action_sc_move_to_patient).
        if not self.env.context.get('sc_injury_move'):
            sc_check_patient_unchanged(self, vals)
        self._sc_check_external_notes_writer([vals])
        # Detect suppression context (portal coach flows)
        suppress_followers = bool(
            self.env.context.get('mail_create_nosubscribe')
            or self.env.context.get('mail_notrack')
            or self.env.context.get('suppress_portal_mail')
        )

        # Task 1241: snapshot note changes into the append-only history.
        # Deliberately NOT gated on suppress_followers — the audit capture
        # must happen even under mail_notrack/suppress contexts; only the
        # explicit skip_note_history context disables it.
        note_history_vals = []
        if not self.env.context.get('skip_note_history'):
            note_history_vals = self._prepare_note_history_vals(vals)

        # Task 1604 (from 1612): whatever moves an injury out of
        # « unverified » (verify, the app's status selector straight to
        # « Resolved », the backend) closes its « Verify injury » To-Do.
        leaving_unverified = self.browse()
        if vals.get('stage') and vals['stage'] != 'unverified':
            leaving_unverified = self.filtered(lambda i: i.stage == 'unverified')

        # Review fixes 2026-10-18 (injury dates rule): resolving an injury —
        # whatever the path (app stage save, quick « Résoudre »,
        # action_resolve_injury, the backend) — clears its predicted
        # resolution date: once resolved only the real date matters.
        if vals.get('stage') == 'resolved' and vals.get('predicted_resolution_date') is not False:
            vals = dict(vals, predicted_resolution_date=False)

        res = super().write(vals)

        if leaving_unverified:
            leaving_unverified._close_verify_activities()

        # Task 1815: the history is strictly append-only — a note written
        # right after a clear is a NEW row (task 1631's overwrite of the
        # « Cleared » row is gone).
        if note_history_vals:
            # sudo: history rows are only ever created by server code; no
            # group holds create rights on the model.
            self.env['sports.injury.note.history'].sudo().create(note_history_vals)

        # Update subscriptions if internal_notes changes (unless suppressed)
        if not suppress_followers and 'internal_notes' in vals:
            # sudo (owner review 2026-10-14): follower-subtype upkeep reads
            # the followers' users and groups, which a portal therapist saving
            # the internal notes may not read (res.groups ACL -> 403).
            for rec in self.sudo():
                rec._manage_treatment_professional_subscriptions()

        # Task 1272: propagate non-note injury changes to the owning player's
        # dashboard rollups. Note changes are handled by the note-history hook.
        if not self.env.context.get('dashboard_bump'):
            for rec in self:
                rec._propagate_injury_dashboard(vals)

        return res

    def _propagate_injury_dashboard(self, vals):
        """Bump the owning player's dashboard rollups for this injury change
        (task 1272). Law 25: a hidden injury only ever touches the TP rollup;
        toggling visibility bumps the coach rollup only when the injury BECOMES
        visible again."""
        self.ensure_one()
        patient = self.patient_id
        if not patient:
            return
        changed = set(vals)
        roles = set()
        if 'hidden_from_coaches' in changed:
            # Becoming visible again is coach-relevant; becoming hidden is not.
            roles |= {'tp'} if self.hidden_from_coaches else {'coach', 'tp'}
        if self.hidden_from_coaches:
            if changed & (dashboard_external_injury_fields
                          | dashboard_internal_injury_fields):
                roles |= {'tp'}
        else:
            if changed & dashboard_external_injury_fields:
                roles |= {'coach', 'tp'}
            if changed & dashboard_internal_injury_fields:
                roles |= {'tp'}
        if roles:
            patient._bump_dashboard_activity(roles)
        
    def _cleanup_stale_mail_activities(self):
        """Reassign or close mail.activity records on injuries in self that
        are still assigned to users who no longer have staff access to the
        patient. Without this, tightening the portal mail.activity rule
        would silently hide stale assignee activities — leaving them
        invisible to the original assignee while still cluttering the
        backend.

        Strategy: prefer reassigning to a current head therapist on the
        patient's teams (then any therapist), so the work follows the
        team. If no replacement is available, drop the activity
        entirely — the verification cron will re-create what it needs.
        """
        Activity = self.env['mail.activity'].sudo()
        model_rec = self.env['ir.model']._get('sports.patient.injury')
        for injury in self.sudo():
            patient = injury.patient_id
            if not patient:
                continue
            current_user_ids = set(patient.team_ids.mapped('staff_ids.user_ids').ids)
            # Activities ON the injury (backend-scheduled) plus, since task
            # 1409, the patient-scoped ones that carry the technical
            # injury_id link (verification To-Dos, migrated rows).
            activities = Activity.search([
                '|',
                '&',
                ('res_model_id', '=', model_rec.id),
                ('res_id', '=', injury.id),
                ('injury_id', '=', injury.id),
            ])
            stale = activities.filtered(
                lambda a: a.user_id and a.user_id.id not in current_user_ids
            )
            if not stale:
                continue
            # Pick replacement assignee from the patient's current teams.
            therapist_staff = patient.team_ids.mapped('staff_ids').filtered(
                lambda s: s.role in ('head_therapist', 'therapist')
            )
            head = therapist_staff.filtered(lambda s: s.role == 'head_therapist')
            replacement_user = (
                (head.mapped('user_ids')[:1])
                or (therapist_staff.mapped('user_ids')[:1])
            )
            if replacement_user:
                stale.write({'user_id': replacement_user.id})
            else:
                stale.unlink()

    def _manage_treatment_professional_subscriptions(self):
        """Split follower subtypes by role: treatment professionals (group
        members) follow both external and internal note updates, everyone
        else only external updates."""
        # Skip entirely when portal flows suppress mail operations to avoid mail.followers access
        if (
            self.env.context.get('mail_create_nosubscribe')
            or self.env.context.get('mail_notrack')
            or self.env.context.get('suppress_portal_mail')
        ):
            return
        self.ensure_one()
        
        # Get the message subtypes
        external_subtype = self.env.ref('bemade_sports_clinic.subtype_patient_injury_external_update')
        internal_subtype = self.env.ref('bemade_sports_clinic.subtype_patient_injury_internal_update')
        
        # Get all followers
        followers = self.env['mail.followers'].search([
            ('res_model', '=', 'sports.patient.injury'),
            ('res_id', '=', self.id)
        ])

        # Apply silent context to follower updates to avoid notification spam
        silent_followers = followers.with_context(
            tracking_disable=True,
            mail_create_nolog=True,
            mail_create_nosubscribe=True,
            mail_auto_subscribe_no_notify=True,
            mail_notify_force_send=False,
        )

        for follower in silent_followers:
            partner = self.env['res.partner'].browse(follower.partner_id.id)
            users = self.env['res.users'].search([('partner_id', '=', partner.id)])
            
            # Check if any of the users is a treatment professional
            # Note: We can't use has_group() on non-current users, so we check group membership directly
            is_treatment_prof = False
            treatment_prof_group = self.env.ref('bemade_sports_clinic.group_sports_clinic_treatment_professional')
            for user in users:
                # Task 1639: all_group_ids (implied groups too): a clinic
                # admin is a therapist through « Administrator ».
                if treatment_prof_group in user.all_group_ids:
                    is_treatment_prof = True
                    break
            
            # Update follower subtypes based on role
            if is_treatment_prof:
                # Treatment professionals get both types of notifications
                follower.write({
                    'subtype_ids': [(6, 0, [external_subtype.id, internal_subtype.id])]
                })
            else:
                # Regular users only get external notifications
                follower.write({
                    'subtype_ids': [(6, 0, [external_subtype.id])]
                })

    def _sc_has_content(self):
        """Task 1815: notes, documents (archived ones too), note history or
        activities — a clinical record that is archived, never deleted."""
        self.ensure_one()
        record = self.sudo().with_context(active_test=False)
        return bool(record.treatment_note_ids or record.document_ids
                    or record.note_history_ids or record.activity_ids)

    def unlink(self):
        # Task 1815: an injury with content is never deleted — by anyone,
        # superuser included (archive it). The 2-minute « Undo » of a
        # just-created, still empty injury keeps working.
        for rec in self:
            if rec._sc_has_content():
                raise UserError(_(
                    "An injury with treatment notes, documents, note history or "
                    "activities cannot be deleted. Archive it instead."))
        # Capture (patient, roles) before deletion so the dashboard rollups can
        # be refreshed afterwards from the remaining injuries (task 1272).
        to_bump = []
        for rec in self:
            msg_body = _("An injury was deleted.")
            if rec.diagnosis:
                msg_body += _(" Diagnosis: %s." % rec.diagnosis)
            rec.patient_id.message_post(body=msg_body, message_type="comment")
            if rec.patient_id:
                roles = ('tp',) if rec.hidden_from_coaches else ('coach', 'tp')
                to_bump.append((rec.patient_id, set(roles)))
        res = super().unlink()
        if not self.env.context.get('dashboard_bump'):
            for patient, roles in to_bump:
                patient._bump_dashboard_activity(roles)
        return res

    # ------------------------------------------------------------------
    # Task 1815: archive / restore, the admin's wrong-player move
    # ------------------------------------------------------------------
    def _sc_refresh_patient(self, patients):
        for patient in patients.sudo():
            patient._compute_is_injured()
            patient._compute_stage()
            patient._bump_dashboard_activity({'coach', 'tp'})

    def action_sc_archive(self):
        """« Archive » (was « Delete »): hidden from lists and dashboards,
        everything kept. Logged on the player."""
        records = self.filtered('active')
        records.write({'active': False})
        for rec in records:
            rec.sudo().patient_id.message_post(
                body=_("Injury archived by %(name)s: %(diagnosis)s",
                       name=self.env.user.name, diagnosis=rec.diagnosis or _("Injury")),
                message_type="comment", subtype_xmlid="mail.mt_note")
        self._sc_refresh_patient(records.patient_id)
        return True

    def action_sc_restore(self):
        records = self.with_context(active_test=False).filtered(lambda r: not r.active)
        records.write({'active': True})
        for rec in records:
            rec.sudo().patient_id.message_post(
                body=_("Injury restored by %(name)s: %(diagnosis)s",
                       name=self.env.user.name, diagnosis=rec.diagnosis or _("Injury")),
                message_type="comment", subtype_xmlid="mail.mt_note")
        self._sc_refresh_patient(records.patient_id)
        return True

    def action_sc_move_to_patient(self, patient, reason=None):
        """A clinic admin moves a wrong-player injury to ``patient`` — its
        treatment notes (signed ones included: the same clinical record) and
        documents follow; a log on BOTH players. Never deleted, never by a
        therapist."""
        user = self.env.user
        if not (user.has_group('bemade_sports_clinic.group_sports_clinic_admin')
                or user.has_group('base.group_system')):
            raise AccessError(_("Only a clinic administrator can move an injury to another player."))
        patient = patient.sudo()
        for rec in self.sudo():
            source = rec.patient_id
            if source == patient:
                continue
            ctx = dict(sc_injury_move=True, mail_notrack=True, tracking_disable=True)
            rec.with_context(**ctx).write({'patient_id': patient.id})
            notes = rec.with_context(active_test=False).treatment_note_ids
            notes.with_context(**ctx).write({'patient_id': patient.id})
            docs = rec.with_context(active_test=False).document_ids
            docs.with_context(**ctx).write({'patient_id': patient.id})
            label = rec.diagnosis or _("Injury")
            why = (' — %s' % reason) if reason else ''
            source.message_post(
                body=_("Injury « %(diagnosis)s » moved to %(player)s by %(name)s%(why)s",
                       diagnosis=label, player=patient.display_name, name=user.name, why=why),
                message_type="comment", subtype_xmlid="mail.mt_note")
            patient.message_post(
                body=_("Injury « %(diagnosis)s » moved from %(player)s by %(name)s%(why)s",
                       diagnosis=label, player=source.display_name, name=user.name, why=why),
                message_type="comment", subtype_xmlid="mail.mt_note")
            self._sc_refresh_patient(source + patient)
        return True

    def action_view_injury_form(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "res_model": "sports.patient.injury",
            "res_id": self.id,
            "context": self.env.context,
        }

    def action_view_patient(self):
        """Smart-button back-link from the injury form to its player."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "view_mode": "form",
            "res_model": "sports.patient",
            "res_id": self.patient_id.id,
            "context": self.env.context,
        }

    def _track_subtype(self, init_values):
        return self.env.ref("mail.mt_note")

    def _track_template(self, changes):
        res = super()._track_template(changes)
        # Task 1269: the injury field-edit and internal-note per-change emails are
        # replaced by the aggregated urgent-notification cron + dashboard/digest.
        # Keep the tracking/chatter audit log (super() already recorded it) but
        # only attach the notifying templates when the legacy flag is on.
        if not legacy_change_emails_enabled(self.env):
            return res
        params = set(changes)
        external = bool(external_tracking_fields & params)
        if external:
            first_external_field = (external_tracking_fields & params).pop()
            res[first_external_field] = (
                self.env.ref(
                    "bemade_sports_clinic.mail_template_patient_injury_status_update"
                ),
                {
                    "auto_delete": False,
                    "subtype_id": self.env.ref(
                        "bemade_sports_clinic.subtype_patient_injury_external_update"
                    ).id,
                    "email_layout_xmlid": "mail.mail_notification_light",
                },
            )
        if "internal_notes" in changes:
            res["internal_notes"] = (
                self.env.ref(
                    "bemade_sports_clinic.mail_template_patient_injury_new_internal_note"
                ),
                {
                    "auto_delete": False,
                    "subtype_id": self.env.ref(
                        "bemade_sports_clinic.subtype_patient_injury_internal_update"
                    ).id,
                    "email_layout_xmlid": "mail.mail_notification_light",
                },
            )
        return res

    @api.model
    def _cron_create_injury_verification_tasks(self):
        """Create verification activities for unverified injuries.
        Task 1664: routed by sports.patient._sc_todo_route (the player's
        teams, the reporter's first; head therapist, then therapist; else a
        clinic administrator).
        Runs with sudo to avoid portal ACL constraints from coach-created injuries.
        Deduplicates by checking for existing open 'Verify injury' activities on the same injury.

        Task 1409: the To-Do is scheduled on the PATIENT (activities only live
        on patients), with the technical ``injury_id`` link and the
        « [Injury: <diagnosis>] » summary prefix as the user-visible context.
        """
        Activity = self.env['mail.activity'].sudo()
        Injury = self.sudo()
        # Find all unverified injuries
        injuries = Injury.search([('stage', '=', 'unverified')])
        if not injuries:
            return True

        # Use generic To Do activity type
        todo_type = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        patient_model_rec = self.env['ir.model']._get('sports.patient')

        Patient = self.env['sports.patient']
        for injury in injuries:
            if not injury.patient_id:
                continue
            # Already has an open verification To-Do (keyed on injury_id)?
            # ONE To-Do per injury.
            existing = Activity.search(
                injury._verify_activity_domain() + [('active', '=', True)],
                limit=1,
            )
            if existing:
                continue

            # Task 1664: the shared routing — the player's teams (the
            # reporter's teams first), head therapist then therapist with a
            # user account, else a clinic administrator. A player whose first
            # team has no therapist account no longer goes without a To-Do.
            assignee = injury.patient_id._sc_todo_route(
                Patient._sc_user_teams(injury.create_uid))
            if not assignee:
                continue

            # The prefix is stored text: render it in the ASSIGNEE's language
            # (the reader), not the cron user's.
            summary = injury.with_context(
                lang=assignee.lang or self.env.user.lang
            )._verify_activity_summary()
            vals = {
                'res_model_id': patient_model_rec.id,
                'res_id': injury.patient_id.id,
                'injury_id': injury.id,
                'user_id': assignee.id,
                'activity_type_id': todo_type.id if todo_type else False,
                'summary': summary,
                'note': _("Please verify this injury and set the appropriate status."),
                'date_deadline': fields.Date.context_today(self),
                'automated': True,
            }
            Activity.create(vals)
        return True

    @api.model_create_multi
    def create(self, vals_list):
        self._sc_check_external_notes_writer(vals_list)
        # Review fixes 2026-10-18: an injury created already resolved carries
        # no predicted resolution date (same rule as resolving one).
        vals_list = [dict(vals, predicted_resolution_date=False)
                     if vals.get('stage') == 'resolved' else vals
                     for vals in vals_list]
        # Determine context before creating to avoid mail.followers writes
        # when portal/coach creates. "Treatment professional" covers BOTH
        # internal and portal TPs — the latter must also create injuries
        # in the verified ("active") stage so they don't have to manually
        # bump the stage every time.
        is_treatment_professional = (
            self.env.user.has_group('bemade_sports_clinic.group_sports_clinic_treatment_professional')
            or self.env.user.has_group('bemade_sports_clinic.group_portal_treatment_professional')
        )
        is_admin = self.env.user.has_group('base.group_system')
        is_internal_user = self.env.user.has_group('base.group_user')
        suppress_notifications = not (is_treatment_professional or is_admin or is_internal_user)

        if suppress_notifications:
            # Disable auto-track, auto-log and auto-subscribe during create
            res = super(PatientInjury, self.with_context(
                mail_notrack=True,
                mail_create_nolog=True,
                mail_create_nosubscribe=True
            )).create(vals_list)
        else:
            res = super().create(vals_list)

        # Task 1241: seed the append-only note history for initially
        # non-empty note fields. Runs under suppression contexts too; only
        # skip_note_history disables it. Task 1404: the strip() guard below
        # is the normalized-empty skip — whitespace-only initial notes seed
        # nothing; stored content stays raw.
        if not self.env.context.get('skip_note_history'):
            history_vals = []
            author_id = self._note_history_author_id()
            now = fields.Datetime.now()
            for record in res:
                for fname, scope in note_history_scope_by_field.items():
                    # sudo (task 1544): internal_notes is group-restricted and
                    # a coach may create an injury; the value only goes to the
                    # server-side audit row, never back to the caller.
                    content = record.sudo()[fname]
                    if content and content.strip():
                        history_vals.append({
                            'injury_id': record.id,
                            'scope': scope,
                            'content': content,
                            'author_id': author_id,
                            'note_datetime': now,
                        })
            if history_vals:
                self.env['sports.injury.note.history'].sudo().create(history_vals)

        for record in res:
            # Creator role checks (re-use computed flags)
            # is_treatment_professional, is_admin, is_internal_user, suppress_notifications defined above

            # Set initial stage without chatter/autosubscribe for portal/coach creators
            # dashboard_bump: these mid-create writes must not each trigger a
            # dashboard rollup — the single explicit bump below covers the whole
            # new-injury event once (task 1272).
            if is_treatment_professional or is_admin:
                record.with_context(mail_notrack=True, mail_create_nolog=True, mail_create_nosubscribe=True, dashboard_bump=True).write({'stage': 'active'})
            else:
                record.with_context(mail_notrack=True, mail_create_nolog=True, mail_create_nosubscribe=True, dashboard_bump=True).write({'stage': 'unverified'})

            if not suppress_notifications:
                # Only internal/therapist flows adjust followers; portal/coach would 403 on mail.followers
                record._manage_treatment_professional_subscriptions()
                # Some flows rely on recomputing followers on patient; keep for staff
                record.patient_id.recompute_followers()

        # Task 1272: a new injury is recent activity for the owning player.
        # Hidden injuries surface to TP only (Law 25).
        if not self.env.context.get('dashboard_bump'):
            for record in res:
                if record.patient_id:
                    roles = {'tp'} if record.hidden_from_coaches else {'coach', 'tp'}
                    record.patient_id._bump_dashboard_activity(roles)

        return res
