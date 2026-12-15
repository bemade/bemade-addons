"""Task 1815 — signed notes and archived injuries in the app (HTTP round-trips).

Acceptance criteria:

* The note cards: a draft (the author's, within 2 minutes) keeps its
  pencil and offers « Sign now » and « Discard »; a signed note has no
  pencil, shows its signature (initials, professional title, date signed)
  and offers its author « Correct » and « Strike out ».
* POST /my/injury/note/<id>/sign, /discard, /correct, /strike do what the
  model does, for the author (or a clinic admin for correct / strike);
  anyone else is refused and nothing changes.
* The legacy edit route and the app's field save refuse a signed note
  (« Signed note — use Correct »), nothing written.
* A struck note stays on the card list, struck through, with who / when /
  why; corrections show under the original.
* « Delete injury » archives it: the card leaves the Injuries tab, an
  « Archived injuries » list shows it with « Restore ».
* « My account » shows the professional title field and a reminder when it
  is empty (therapists).

NOT claimed: the click-through on a phone (sheets, toasts, layout) — the
first /dev-review must click it. Fixtures are synthetic (public repository).
"""
import json
from datetime import timedelta

from odoo import fields
from odoo.tests import tagged

from odoo.addons.bemade_sports_clinic.tests.test_app_shell_switch_1538 import AppShellCommon
from odoo.addons.bemade_sports_clinic.tests.test_record_integrity_1815_notes import backdate


@tagged('post_install', '-at_install')
class TestRecordIntegrityPortal1815(AppShellCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.tp.partner_id.sc_professional_title = 'pht'

    def setUp(self):
        super().setUp()
        self._switch(True)

    def _note(self, text='Synthetic portal note'):
        return self.env['sports.treatment.note'].create({
            'patient_id': self.player.id, 'note': text, 'user_id': self.tp.id})

    def _signed(self, text='Synthetic signed note'):
        note = self._note(text)
        note._sc_sign()
        return note

    def _post(self, url, **data):
        data['csrf_token'] = self._csrf()
        return self.url_open(url, data=data, allow_redirects=False)

    @property
    def notes_url(self):
        return '/my/patient/notes?patient_id=%s' % self.player.id

    def _card(self, tree, note):
        cards = tree.xpath('//*[@data-sc-note-id="%s"]' % note.id)
        self.assertEqual(len(cards), 1)
        return cards[0]

    # ------------------------------------------------------------------
    # Cards
    # ------------------------------------------------------------------
    def test_draft_card_offers_sign_and_discard(self):
        note = self._note()
        self._login_tp()
        _html, tree = self._get(self.notes_url)
        card = self._card(tree, note)
        self.assertTrue(card.xpath('.//*[@data-pk-edit-toggle]'))
        self.assertTrue(card.xpath('.//*[@data-sc-note-action="sign"]'))
        self.assertTrue(card.xpath('.//*[@data-sc-note-action="discard"]'))
        self.assertFalse(card.xpath('.//*[@data-sc-note-action="correct"]'))

    def test_signed_card_shows_signature_and_amend_actions(self):
        note = self._signed()
        self._login_tp()
        _html, tree = self._get(self.notes_url)
        card = self._card(tree, note)
        self.assertFalse(card.xpath('.//*[@data-pk-edit-toggle]'))
        signature = ' '.join(card.xpath('.//*[@data-sc-note-signature]//text()'))
        self.assertIn('pht', signature)
        self.assertTrue(card.xpath('.//*[@data-sc-note-action="correct"]'))
        self.assertTrue(card.xpath('.//*[@data-sc-note-action="strike"]'))

    def test_expired_draft_is_signed_on_render(self):
        note = self._note()
        backdate(note, 5)
        self._login_tp()
        _html, tree = self._get(self.notes_url)
        note.invalidate_recordset()
        self.assertEqual(note.state, 'signed')
        self.assertFalse(self._card(tree, note).xpath('.//*[@data-pk-edit-toggle]'))

    def test_struck_and_corrected_cards(self):
        corrected = self._signed('Synthetic corrected note')
        corrected.with_user(self.tp).sudo().action_correct('Synthetic correction text', reason='Typo')
        struck = self._signed('Synthetic struck note')
        struck.with_user(self.tp).sudo().action_strike('Wrong player')
        self._login_tp()
        _html, tree = self._get(self.notes_url)
        card = self._card(tree, corrected)
        self.assertIn('Synthetic correction text', ' '.join(card.xpath('.//*[@data-sc-note-correction]//text()')))
        self.assertIn('Synthetic corrected note', ' '.join(card.xpath('.//text()')))
        card = self._card(tree, struck)
        self.assertTrue(card.xpath('.//*[contains(@class, "o_sc_note_struck")]'))
        self.assertIn('Wrong player', ' '.join(card.xpath('.//*[@data-sc-note-struck]//text()')))
        self.assertFalse(card.xpath('.//*[@data-sc-note-action="correct"]'))

    # ------------------------------------------------------------------
    # Routes
    # ------------------------------------------------------------------
    def test_sign_route(self):
        note = self._note()
        self._login_tp()
        resp = self._post('/my/injury/note/%s/sign' % note.id, return_url=self.notes_url)
        self.assertEqual(resp.status_code, 303)
        self.assertEqual(note.state, 'signed')

    def test_discard_route_within_grace(self):
        note = self._note()
        self._login_tp()
        resp = self._post('/my/injury/note/%s/discard' % note.id, return_url=self.notes_url)
        self.assertEqual(resp.status_code, 303)
        self.assertFalse(note.exists())

    def test_discard_route_after_grace_refused(self):
        note = self._note()
        backdate(note, 3)
        self._login_tp()
        resp = self._post('/my/injury/note/%s/discard' % note.id, return_url=self.notes_url)
        self.assertIn('error=note_signed', resp.headers.get('Location', ''))
        self.assertTrue(note.exists())

    def test_correct_route(self):
        note = self._signed()
        self._login_tp()
        resp = self._post('/my/injury/note/%s/correct' % note.id, return_url=self.notes_url,
                          text='Synthetic correction', reason='Wrong dose')
        self.assertIn('success=note_corrected', resp.headers.get('Location', ''))
        self.assertEqual(note.correction_ids.text, 'Synthetic correction')
        self.assertEqual(note.correction_ids.reason, 'Wrong dose')

    def test_strike_route_needs_a_reason(self):
        note = self._signed()
        self._login_tp()
        resp = self._post('/my/injury/note/%s/strike' % note.id, return_url=self.notes_url, reason='')
        self.assertIn('error=strike_reason', resp.headers.get('Location', ''))
        self.assertFalse(note.struck)
        resp = self._post('/my/injury/note/%s/strike' % note.id, return_url=self.notes_url,
                          reason='Wrong visit')
        self.assertIn('success=note_struck', resp.headers.get('Location', ''))
        self.assertTrue(note.struck)

    def test_coach_cannot_use_the_note_routes(self):
        note = self._signed()
        self._login_coach()
        for action in ('sign', 'discard', 'correct', 'strike'):
            resp = self._post('/my/injury/note/%s/%s' % (note.id, action),
                              return_url=self.notes_url, text='x', reason='x')
            self.assertNotEqual(resp.status_code, 200, action)
        self.assertFalse(note.correction_ids)
        self.assertFalse(note.struck)

    def test_legacy_edit_route_refuses_signed_note(self):
        note = self._signed()
        self._login_tp()
        resp = self._post('/my/injury/note/%s/edit' % note.id, return_url=self.notes_url,
                          note='Rewritten')
        self.assertIn('error=note_signed', resp.headers.get('Location', ''))
        self.assertEqual(note.note, 'Synthetic signed note')

    def test_app_save_refuses_signed_note_with_message(self):
        note = self._signed()
        self._login_tp()
        note.invalidate_recordset()
        resp = self.url_open('/my/app/save/sports.treatment.note/%s' % note.id, data={
            'field': 'note', 'value': 'Rewritten',
            'write_date': fields.Datetime.to_string(note.write_date),
            'csrf_token': self._csrf()}, allow_redirects=False)
        self.assertEqual(resp.status_code, 400)
        self.assertIn('Correct', json.loads(resp.text).get('message', ''))
        self.assertEqual(note.note, 'Synthetic signed note')

    # ------------------------------------------------------------------
    # Injuries
    # ------------------------------------------------------------------
    def test_delete_route_archives(self):
        injury = self.env['sports.patient.injury'].create({
            'patient_id': self.player.id, 'diagnosis': 'Synthetic archived sprain'})
        self._login_tp()
        self._post('/my/injury/delete', injury_id=injury.id,
                   return_url='/my/player?player_id=%s&tab=injuries' % self.player.id)
        self.assertTrue(injury.exists())
        self.assertFalse(injury.active)
        _html, tree = self._get('/my/player?player_id=%s&tab=injuries' % self.player.id)
        self.assertFalse(tree.xpath('//*[@data-sc-injury-id="%s"]' % injury.id))
        _html, tree = self._get('/my/player?player_id=%s&tab=injuries&archived=1' % self.player.id)
        self.assertTrue(tree.xpath('//*[@data-sc-archived-injury="%s"]' % injury.id))
        self._post('/my/injury/%s/restore' % injury.id,
                   return_url='/my/player?player_id=%s&tab=injuries' % self.player.id)
        self.assertTrue(injury.active)

    def test_coach_cannot_archive(self):
        injury = self.env['sports.patient.injury'].create({
            'patient_id': self.player.id, 'diagnosis': 'Synthetic coach sprain'})
        self._login_coach()
        self._post('/my/injury/delete', injury_id=injury.id, return_url='/my/players')
        self.assertTrue(injury.active)

    # ------------------------------------------------------------------
    # Professional title
    # ------------------------------------------------------------------
    def test_account_title_reminder(self):
        self.tp.partner_id.sc_professional_title = False
        self._login_tp()
        _html, tree = self._get('/my/account')
        self.assertTrue(tree.xpath('//*[@data-sc-title-reminder]'))
        self.tp.partner_id.sc_professional_title = 'pht'
        _html, tree = self._get('/my/account')
        self.assertFalse(tree.xpath('//*[@data-sc-title-reminder]'))
        self.assertTrue(tree.xpath('//*[@data-pk-section="account.professional_title"]'))
