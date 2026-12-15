"""Task 1815 — injuries are archived, never deleted (model level).

Acceptance criteria:

* An injury has an ``active`` flag: « Archive » hides it from the lists and
  dashboards (everything kept), « Restore » brings it back.
* No injury that carries treatment notes, documents (archived ones too),
  note history or activities can be unlinked — by anyone, superuser
  included. An empty injury (the 2-minute « Undo » of a just-created one)
  still can.
* A patient with injuries (archived ones too) or treatment notes cannot be
  deleted (archive the patient instead).
* A clinic admin moves a wrong-player injury (its notes and documents
  follow), with a log on BOTH players; nobody else can.
* The injury note history is append-only: no row is ever rewritten or
  deleted — a note written right after a clear is a NEW row (the 1631
  « overwrite the Cleared row » is gone).
* « Other medical history » is tracked (who / when / old value).

Fixtures are synthetic (public repository).
"""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged


@tagged('-at_install', 'post_install')
class TestInjuryArchive1815(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.team = env['sports.team'].create({'name': 'RI Injury Team'})
        portal_g = env.ref('base.group_portal').id
        internal_g = env.ref('base.group_user').id
        tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
        int_tp_g = env.ref('bemade_sports_clinic.group_sports_clinic_treatment_professional').id
        admin_g = env.ref('bemade_sports_clinic.group_sports_clinic_admin').id

        def _user(name, login, groups):
            return env['res.users'].with_context(no_reset_password=True).create({
                'name': name, 'login': login, 'group_ids': [Command.set(groups)]})

        cls.tp = _user('Tess Portal', 'rii.tp@example.com', [portal_g, tp_g])
        cls.int_tp = _user('Ian Internal', 'rii.int@example.com', [internal_g, int_tp_g])
        cls.admin = _user('Alma Admin', 'rii.admin@example.com', [internal_g, int_tp_g, admin_g])
        for user in (cls.tp, cls.int_tp, cls.admin):
            env['sports.team.staff'].create({
                'team_id': cls.team.id, 'partner_id': user.partner_id.id, 'role': 'therapist'})
        cls.patient = env['sports.patient'].create({'first_name': 'Ivy', 'last_name': 'Injured'})
        cls.other = env['sports.patient'].create({'first_name': 'Olly', 'last_name': 'Other'})
        (cls.patient + cls.other).write({'team_ids': [Command.set([cls.team.id])]})

    def _injury(self, patient=None, **vals):
        return self.env['sports.patient.injury'].create(dict(
            {'patient_id': (patient or self.patient).id, 'diagnosis': 'Synthetic sprain'}, **vals))

    # ------------------------------------------------------------------
    # Archive / restore
    # ------------------------------------------------------------------
    def test_archive_hides_and_restore_shows(self):
        injury = self._injury()
        injury.with_user(self.tp).sudo().action_sc_archive()
        self.assertFalse(injury.active)
        self.assertNotIn(injury, self.patient.injury_ids)
        self.assertIn(injury, self.patient.with_context(active_test=False).injury_ids)
        injury.with_user(self.tp).sudo().action_sc_restore()
        self.assertTrue(injury.active)
        self.assertIn(injury, self.patient.injury_ids)

    def test_archive_keeps_notes(self):
        injury = self._injury()
        note = self.env['sports.treatment.note'].create({
            'patient_id': self.patient.id, 'injury_id': injury.id,
            'note': 'Synthetic follow-up', 'user_id': self.tp.id})
        injury.action_sc_archive()
        self.assertTrue(note.exists())
        self.assertEqual(note.injury_id, injury)

    # ------------------------------------------------------------------
    # No unlink of an injury with content
    # ------------------------------------------------------------------
    def test_empty_injury_can_still_be_unlinked(self):
        injury = self._injury()
        injury.unlink()
        self.assertFalse(injury.exists())

    def test_injury_with_note_cannot_be_unlinked(self):
        injury = self._injury()
        self.env['sports.treatment.note'].create({
            'patient_id': self.patient.id, 'injury_id': injury.id,
            'note': 'Synthetic follow-up', 'user_id': self.tp.id})
        for record in (injury.with_user(self.admin), injury.sudo()):
            with self.assertRaises(UserError):
                record.unlink()

    def test_injury_with_history_cannot_be_unlinked(self):
        injury = self._injury(external_notes='Synthetic external note')
        self.assertTrue(injury.note_history_ids)
        with self.assertRaises(UserError):
            injury.sudo().unlink()

    def test_injury_with_archived_document_cannot_be_unlinked(self):
        injury = self._injury()
        doc = self.env['sports.injury.document'].create({
            'name': 'synthetic.pdf', 'injury_id': injury.id, 'patient_id': self.patient.id,
            'file_content': b'JVBERi0=', 'file_name': 'synthetic.pdf'})
        doc.active = False
        with self.assertRaises(UserError):
            injury.sudo().unlink()

    def test_injury_with_activity_cannot_be_unlinked(self):
        injury = self._injury()
        injury.activity_schedule('mail.mail_activity_data_todo', summary='Synthetic to-do',
                                 user_id=self.env.uid)
        with self.assertRaises(UserError):
            injury.sudo().unlink()

    # ------------------------------------------------------------------
    # Patient deletion
    # ------------------------------------------------------------------
    def test_patient_with_injury_cannot_be_deleted(self):
        injury = self._injury(patient=self.other)
        injury.action_sc_archive()
        with self.assertRaises(UserError):
            self.other.sudo().unlink()

    def test_patient_with_note_cannot_be_deleted(self):
        self.env['sports.treatment.note'].create({
            'patient_id': self.other.id, 'note': 'Synthetic general note', 'user_id': self.tp.id})
        with self.assertRaises(UserError):
            self.other.sudo().unlink()

    def test_empty_patient_can_be_deleted(self):
        blank = self.env['sports.patient'].create({'first_name': 'Blank', 'last_name': 'Player'})
        blank.unlink()
        self.assertFalse(blank.exists())

    # ------------------------------------------------------------------
    # Wrong-player move
    # ------------------------------------------------------------------
    def test_admin_moves_a_wrong_player_injury(self):
        injury = self._injury()
        note = self.env['sports.treatment.note'].create({
            'patient_id': self.patient.id, 'injury_id': injury.id,
            'note': 'Synthetic follow-up', 'user_id': self.tp.id})
        note._sc_sign()
        before_src = len(self.patient.message_ids)
        before_dst = len(self.other.message_ids)
        injury.with_user(self.admin).action_sc_move_to_patient(self.other, reason='Wrong player picked')
        self.assertEqual(injury.patient_id, self.other)
        self.assertEqual(note.patient_id, self.other)
        self.assertEqual(note.state, 'signed')
        self.assertGreater(len(self.patient.message_ids), before_src)
        self.assertGreater(len(self.other.message_ids), before_dst)

    def test_therapist_cannot_move_an_injury(self):
        injury = self._injury()
        for user in (self.tp, self.int_tp):
            with self.assertRaises(AccessError):
                injury.with_user(user).sudo().action_sc_move_to_patient(self.other)

    def test_plain_write_still_cannot_move(self):
        injury = self._injury()
        with self.assertRaises(AccessError):
            injury.with_user(self.admin).write({'patient_id': self.other.id})

    # ------------------------------------------------------------------
    # History append-only
    # ------------------------------------------------------------------
    def test_note_after_clear_is_a_new_history_row(self):
        injury = self._injury(internal_notes='Synthetic first text')
        injury.write({'internal_notes': False})
        cleared = injury.note_history_ids.filtered(lambda r: r.scope == 'internal' and not r.content)
        self.assertEqual(len(cleared), 1)
        injury.write({'internal_notes': 'Synthetic second text'})
        rows = injury.note_history_ids.filtered(lambda r: r.scope == 'internal')
        self.assertEqual(len(rows), 3)
        self.assertFalse(cleared.content, "the « Cleared » row is never rewritten")

    def test_history_rows_cannot_be_rewritten_or_deleted(self):
        injury = self._injury(internal_notes='Synthetic text')
        row = injury.note_history_ids
        with self.assertRaises(UserError):
            row.sudo().write({'content': 'Rewritten'})
        with self.assertRaises(UserError):
            row.sudo().unlink()

    # ------------------------------------------------------------------
    # Tracking of the other clinical texts
    # ------------------------------------------------------------------
    def test_clinical_texts_are_tracked(self):
        tracked = self.patient._track_get_fields()
        for fname in ('medical_history_other', 'team_info_notes'):
            self.assertIn(fname, tracked)
