"""Task 1815 — treatment notes are signed and permanent (model level).

Acceptance criteria (professional-order record keeping: CTSQ « tenue de
dossier » art. 4, OPPQ « dossier client numérique »):

* A treatment note is a DRAFT for 2 minutes after it is written: its author
  (or a clinic admin) may change it, its author may discard it.
* After that grace — or at once with « Sign now » — it is SIGNED: stamped
  with the date signed, the author, the author's initials and professional
  title; from then on NOBODY may change or delete it: portal therapist,
  internal therapist, clinic admin, system administrator, superuser, ORM
  or JSON-RPC (call_kw) alike.
* The 5-minute cron (and any render, lazily) signs the drafts whose grace
  is over, stamped at the END of the grace (not at the cron's time).
* « Correct » adds a dated, attributed correction under the original (the
  original stays as it was); a correction is itself a draft for 2 minutes,
  then signed and immutable.
* « Strike out » marks the original entered in error, with who / when /
  why; the text stays legible; a struck note takes no more corrections.
* The professional title lives on the partner (res.users exposes it).
* Patient merges still move the notes of duplicates (the same person).

Fixtures are synthetic (public repository).
"""
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, tagged
from odoo.tools.misc import mute_logger


def backdate(records, minutes):
    """Move ``records``' create_date ``minutes`` into the past (SQL: the
    ORM never writes it)."""
    records.env.flush_all()
    records.env.cr.execute(
        "UPDATE %s SET create_date = create_date - make_interval(mins => %%s) "
        "WHERE id IN %%s" % records._table, [minutes, tuple(records.ids)])
    records.invalidate_recordset()


@tagged('-at_install', 'post_install')
class TestNoteSigning1815(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.team = env['sports.team'].create({'name': 'RI Team'})
        portal_g = env.ref('base.group_portal').id
        internal_g = env.ref('base.group_user').id
        tp_g = env.ref('bemade_sports_clinic.group_portal_treatment_professional').id
        int_tp_g = env.ref('bemade_sports_clinic.group_sports_clinic_treatment_professional').id
        admin_g = env.ref('bemade_sports_clinic.group_sports_clinic_admin').id

        def _user(name, login, groups):
            return env['res.users'].with_context(no_reset_password=True).create({
                'name': name, 'login': login, 'group_ids': [Command.set(groups)]})

        cls.tp = _user('Paula Portal', 'ri.tp@example.com', [portal_g, tp_g])
        cls.tp2 = _user('Quinn Second', 'ri.tp2@example.com', [portal_g, tp_g])
        cls.int_tp = _user('Ivan Internal', 'ri.int@example.com', [internal_g, int_tp_g])
        cls.admin = _user('Ada Admin', 'ri.admin@example.com', [internal_g, int_tp_g, admin_g])
        cls.system = env.ref('base.user_admin')
        for user in (cls.tp, cls.tp2, cls.int_tp, cls.admin):
            env['sports.team.staff'].create({
                'team_id': cls.team.id, 'partner_id': user.partner_id.id, 'role': 'therapist'})
        cls.tp.partner_id.sc_professional_title = 'pht'
        cls.patient = env['sports.patient'].create({'first_name': 'Rita', 'last_name': 'Record'})
        cls.patient.team_ids = [Command.set([cls.team.id])]
        cls.Note = env['sports.treatment.note']

    def _note(self, user=None, text='Synthetic treatment note'):
        user = user or self.tp
        return self.Note.sudo().create({
            'patient_id': self.patient.id, 'note': text, 'user_id': user.id})

    # ------------------------------------------------------------------
    # Grace window
    # ------------------------------------------------------------------
    def test_new_note_is_a_draft_the_author_can_fix(self):
        note = self._note()
        self.assertEqual(note.state, 'draft')
        self.assertFalse(note._sc_is_locked())
        note.with_user(self.tp).sudo().write({'note': 'Fixed within the grace'})
        self.assertEqual(note.note, 'Fixed within the grace')
        self.assertTrue(note._can_portal_edit(self.tp))

    def test_author_can_discard_a_draft(self):
        note = self._note()
        note.with_user(self.tp).sudo().action_discard()
        self.assertFalse(note.exists())

    def test_other_therapist_cannot_discard(self):
        note = self._note()
        with self.assertRaises(AccessError):
            note.with_user(self.tp2).sudo().action_discard()

    def test_grace_over_locks_the_note(self):
        note = self._note()
        backdate(note, 3)
        self.assertTrue(note._sc_is_locked())
        self.assertFalse(note._can_portal_edit(self.tp))
        self.assertFalse(note._can_portal_edit(self.admin))

    # ------------------------------------------------------------------
    # Signing
    # ------------------------------------------------------------------
    def test_sign_now_stamps_the_signature(self):
        note = self._note()
        note.with_user(self.tp).sudo().action_sign_now()
        self.assertEqual(note.state, 'signed')
        self.assertTrue(note.signed_on)
        self.assertEqual(note.signed_by_id, self.tp)
        self.assertEqual(note.signed_initials, 'PP')
        self.assertEqual(note.signed_title, 'pht')
        self.assertIn('PP, pht', note.signature_label)

    def test_only_the_author_signs_now(self):
        note = self._note()
        with self.assertRaises(AccessError):
            note.with_user(self.tp2).sudo().action_sign_now()

    def test_cron_signs_due_drafts_at_the_end_of_the_grace(self):
        due = self._note(text='Due note')
        fresh = self._note(text='Fresh note')
        backdate(due, 10)
        self.Note._cron_sign_due()
        self.assertEqual(due.state, 'signed')
        self.assertEqual(fresh.state, 'draft')
        self.assertEqual(due.signed_on, due.create_date + timedelta(minutes=2))

    def test_lazy_sign_on_render(self):
        note = self._note()
        backdate(note, 5)
        note._sc_sign_due()
        self.assertEqual(note.state, 'signed')

    def test_missing_title_signs_with_initials_only(self):
        note = self._note(user=self.tp2)
        note.with_user(self.tp2).sudo().action_sign_now()
        self.assertEqual(note.signed_initials, 'QS')
        self.assertFalse(note.signed_title)
        self.assertIn('QS', note.signature_label)

    # ------------------------------------------------------------------
    # Immutability after signing — everyone, every path
    # ------------------------------------------------------------------
    def _signed(self, user=None):
        note = self._note(user=user)
        note.sudo().with_user(user or self.tp).action_sign_now()
        return note

    def test_signed_note_refuses_write_for_everyone(self):
        note = self._signed()
        actors = [
            note.with_user(self.tp).sudo(),
            note.with_user(self.int_tp),
            note.with_user(self.admin),
            note.with_user(self.system),
            note.sudo(),
        ]
        for record in actors:
            for vals in ({'note': 'Rewritten'}, {'date': fields.Date.today() - timedelta(days=1)},
                         {'user_id': self.tp2.id}, {'state': 'draft'}, {'signed_on': False}):
                with self.subTest(user=record.env.user.login, su=record.env.su, vals=vals), \
                        self.assertRaises(UserError):
                    record.write(vals)
        self.assertEqual(note.note, 'Synthetic treatment note')

    def test_signed_note_refuses_unlink_for_everyone(self):
        note = self._signed()
        for record in (note.with_user(self.int_tp), note.with_user(self.admin),
                       note.with_user(self.system), note.sudo()):
            with self.subTest(user=record.env.user.login, su=record.env.su), \
                    self.assertRaises(UserError):
                record.unlink()
        self.assertTrue(note.exists())

    def test_expired_draft_refuses_write_even_before_the_cron(self):
        note = self._note()
        backdate(note, 3)
        with self.assertRaises(UserError):
            note.with_user(self.admin).write({'note': 'Too late'})
        with self.assertRaises(UserError):
            note.sudo().unlink()

    def test_call_kw_write_and_unlink_refused(self):
        from odoo.service.model import call_kw
        note = self._signed(user=self.int_tp)
        env = self.env(user=self.admin)
        with mute_logger('odoo.http'), self.assertRaises(UserError):
            call_kw(env['sports.treatment.note'], 'write', [[note.id], {'note': 'RPC rewrite'}], {})
        with mute_logger('odoo.http'), self.assertRaises(UserError):
            call_kw(env['sports.treatment.note'], 'unlink', [[note.id]], {})

    def test_patient_merge_still_moves_signed_notes(self):
        note = self._signed()
        other = self.env['sports.patient'].create({'first_name': 'Rita', 'last_name': 'Record Dup'})
        note.sudo().with_context(sc_patient_merge=True).write({'patient_id': other.id})
        self.assertEqual(note.patient_id, other)

    def test_technical_writes_still_allowed(self):
        """mail.thread bookkeeping on a signed note is not clinical content."""
        note = self._signed()
        note.sudo().message_post(body='Synthetic log line')

    # ------------------------------------------------------------------
    # Corrections
    # ------------------------------------------------------------------
    def test_correction_keeps_the_original(self):
        note = self._signed()
        correction = note.with_user(self.tp).sudo().action_correct(
            'Synthetic corrected statement', reason='Typo')
        self.assertEqual(note.note, 'Synthetic treatment note')
        self.assertEqual(correction.note_id, note)
        self.assertEqual(correction.user_id, self.tp)
        self.assertEqual(correction.reason, 'Typo')
        self.assertTrue(correction.create_date)
        self.assertEqual(note.correction_ids, correction)
        self.assertTrue(note.correction_label)

    def test_correction_needs_a_signed_note(self):
        note = self._note()
        with self.assertRaises(UserError):
            note.with_user(self.tp).sudo().action_correct('Too early')

    def test_correction_by_another_therapist_refused(self):
        note = self._signed()
        with self.assertRaises(AccessError):
            note.with_user(self.tp2).sudo().action_correct('Not mine')

    def test_admin_may_correct(self):
        note = self._signed()
        correction = note.with_user(self.admin).action_correct('Admin correction')
        self.assertEqual(correction.user_id, self.admin)

    def test_correction_is_signed_and_immutable_after_its_grace(self):
        note = self._signed()
        correction = note.with_user(self.tp).sudo().action_correct('First wording')
        correction.with_user(self.tp).sudo().write({'text': 'Second wording'})
        self.assertEqual(correction.text, 'Second wording')
        backdate(correction, 3)
        self.env['sports.treatment.note.correction']._cron_sign_due()
        self.assertEqual(correction.state, 'signed')
        self.assertEqual(correction.signed_title, 'pht')
        for record in (correction.sudo(), correction.with_user(self.admin)):
            with self.assertRaises(UserError):
                record.write({'text': 'Third wording'})
            with self.assertRaises(UserError):
                record.unlink()

    def test_signed_note_with_corrections_cannot_be_unlinked(self):
        note = self._signed()
        note.with_user(self.tp).sudo().action_correct('Synthetic addition')
        with self.assertRaises(UserError):
            note.sudo().unlink()

    # ------------------------------------------------------------------
    # Strike-out
    # ------------------------------------------------------------------
    def test_strike_out_keeps_the_text_and_records_why(self):
        note = self._signed()
        note.with_user(self.tp).sudo().action_strike('Wrong player')
        self.assertTrue(note.struck)
        self.assertEqual(note.struck_reason, 'Wrong player')
        self.assertEqual(note.struck_by_id, self.tp)
        self.assertTrue(note.struck_on)
        self.assertEqual(note.note, 'Synthetic treatment note')
        self.assertTrue(note.struck_label)

    def test_strike_needs_a_reason(self):
        note = self._signed()
        with self.assertRaises(UserError):
            note.with_user(self.tp).sudo().action_strike('  ')

    def test_struck_note_is_final(self):
        note = self._signed()
        note.with_user(self.tp).sudo().action_strike('Wrong visit')
        with self.assertRaises(UserError):
            note.with_user(self.tp).sudo().action_strike('Again')
        with self.assertRaises(UserError):
            note.with_user(self.tp).sudo().action_correct('After strike')
        with self.assertRaises(UserError):
            note.sudo().write({'struck': False})

    def test_strike_by_another_therapist_refused(self):
        note = self._signed()
        with self.assertRaises(AccessError):
            note.with_user(self.tp2).sudo().action_strike('Not mine')

    def test_active_notes_domain_excludes_struck(self):
        kept = self._signed()
        struck = self._signed()
        struck.with_user(self.tp).sudo().action_strike('Wrong player')
        found = self.Note.sudo().search(
            [('patient_id', '=', self.patient.id)] + self.Note._sc_summary_domain())
        self.assertIn(kept, found)
        self.assertNotIn(struck, found)

    # ------------------------------------------------------------------
    # Professional title
    # ------------------------------------------------------------------
    def test_professional_title_on_user_and_partner(self):
        self.tp2.sc_professional_title = 'T.S.'
        self.assertEqual(self.tp2.partner_id.sc_professional_title, 'T.S.')
