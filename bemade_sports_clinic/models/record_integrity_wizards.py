# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1815: the back-end dialogs of the record-integrity rules — correct
or strike out a signed treatment note, move a wrong-player injury."""
from odoo import fields, models


class TreatmentNoteAmendWizard(models.TransientModel):
    _name = 'sports.treatment.note.amend.wizard'
    _description = 'Correct or strike out a treatment note'

    note_id = fields.Many2one('sports.treatment.note', required=True, readonly=True)
    mode = fields.Selection([('correct', 'Correct'), ('strike', 'Strike out')],
                            required=True, default='correct', readonly=True)
    original = fields.Text(related='note_id.note', string='Original note')
    text = fields.Text(string='Correction')
    reason = fields.Text(string='Reason')

    def action_confirm(self):
        self.ensure_one()
        if self.mode == 'correct':
            self.note_id.action_correct(self.text, reason=self.reason)
        else:
            self.note_id.action_strike(self.reason)
        return {'type': 'ir.actions.act_window_close'}


class InjuryMoveWizard(models.TransientModel):
    _name = 'sports.injury.move.wizard'
    _description = 'Move an injury to another player'

    injury_id = fields.Many2one('sports.patient.injury', required=True, readonly=True)
    current_patient_id = fields.Many2one(related='injury_id.patient_id', string='Current player')
    patient_id = fields.Many2one(
        'sports.patient', string='Move to', required=True,
        domain="[('id', '!=', current_patient_id)]")
    reason = fields.Char(string='Reason')

    def action_confirm(self):
        self.ensure_one()
        self.injury_id.action_sc_move_to_patient(self.patient_id, reason=self.reason)
        return {'type': 'ir.actions.act_window_close'}
