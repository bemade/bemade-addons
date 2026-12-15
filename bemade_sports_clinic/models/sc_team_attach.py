"""Task 1673 — adding an EXISTING player to a team.

Before: any portal therapist could attach any player to a team they staff,
and through that team read the player's whole medical file. Now:

* ONE gate, ``sports.patient._sc_may_attach(team)``, answers ``direct`` /
  ``request`` / ``deny`` (with a reason) for every attach path of the app:

  - a clinic / system administrator: ``direct`` (they see every file);
  - the user must hold a therapist group AND be staffed as therapist or head
    therapist (``ATTACH_ROLES``, any source: manual, organization, temporary,
    event) on the TARGET team — else ``deny``;
  - the player already on one of the user's (therapist) teams, created by
    the user, or on a team of the SAME organization as the target team (both
    set): ``direct``;
  - otherwise ``request``: a ``sports.team.attach.request`` the therapist or
    head therapist of one of the player's teams (else the clinic admin)
    approves or refuses. Until then the requester sees the player's identity
    only (name, teams), never the file.

* Every membership change that ADDS a player to a team (from either side,
  ``sports.patient.team_ids`` or ``sports.team.patient_ids``) is logged on the
  player and on the team: who, which team, how.

* A portal user may not add team membership through the ORM (JSON-RPC
  ``call_kw`` included) unless the write comes from a gated controller path,
  which marks it with ``SC_ATTACH_TOKEN`` — a Python object, so it cannot be
  forged through an RPC context (JSON has no object identity).
"""
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

# The roles on the TARGET team that may attach a player (and, on one of the
# player's teams, approve a request).
ATTACH_ROLES = ('therapist', 'head_therapist')

# The unforgeable marker of a gated write (see the module docstring).
SC_ATTACH_TOKEN = object()

ATTACH_REQUEST_SUMMARY = 'Team addition request'


def _is_admin(user):
    return user.has_group('base.group_system') or user.has_group(
        'bemade_sports_clinic.group_sports_clinic_admin')


def _is_therapist(user):
    return user.has_group('bemade_sports_clinic.group_portal_treatment_professional') or user.has_group(
        'bemade_sports_clinic.group_sports_clinic_treatment_professional')


def _attach_roles_teams(env, user, teams):
    """The subset of ``teams`` where ``user`` is staffed with an attach role."""
    if not teams:
        return teams
    rows = env['sports.team.staff'].sudo().search([
        ('team_id', 'in', teams.ids),
        ('partner_id', '=', user.partner_id.id),
        ('role', 'in', list(ATTACH_ROLES)),
    ])
    return teams.filtered(lambda team: team in rows.team_id)


class SportsPatientAttach(models.Model):
    _inherit = 'sports.patient'

    # ------------------------------------------------------------------
    # The gate
    # ------------------------------------------------------------------
    def _sc_attach_role_ok(self, team, user=None):
        """May ``user`` attach players to ``team`` at all (the role part of
        the gate)? Clinic / system admins: yes; else a therapist group and a
        therapist / head therapist staff row on ``team``."""
        user = user or self.env.user
        if _is_admin(user):
            return True
        return bool(_is_therapist(user) and _attach_roles_teams(self.env, user, team.sudo()))

    def _sc_may_attach(self, team, user=None):
        """``(verdict, reason)`` for attaching this player to ``team``.

        verdict: ``direct`` / ``request`` / ``deny``;
        reason: ``admin``, ``already``, ``own_player``, ``created``,
        ``same_org`` (direct), ``other_org`` (request), ``role`` (deny)."""
        self.ensure_one()
        user = user or self.env.user
        player = self.sudo().with_context(active_test=False)
        team = team.sudo()
        if _is_admin(user):
            return 'direct', 'admin'
        if not self._sc_attach_role_ok(team, user):
            return 'deny', 'role'
        current = player.team_ids
        if team in player.team_ids:
            return 'direct', 'already'
        if _attach_roles_teams(self.env, user, current):
            return 'direct', 'own_player'
        if player.create_uid == user:
            return 'direct', 'created'
        org = team.parent_id
        if org and any(other.parent_id == org for other in current):
            return 'direct', 'same_org'
        return 'request', 'other_org'

    def _sc_attach_verdict_for_open(self, team, user=None):
        """The gate for a player the user may ALREADY open (the player
        form's Teams checklist): only the role on ``team`` counts — a
        ``request`` verdict becomes ``direct`` (``own_player``)."""
        verdict, how = self._sc_may_attach(team, user)
        if verdict == 'request':
            return 'direct', 'own_player'
        return verdict, how

    def _sc_attach_writer(self, how, attach_request=None):
        """This recordset, sudo, marked as a gated write (``how``: the
        audit wording key; ``attach_request``: the approved request)."""
        return self.sudo().with_context(
            sc_attach_token=SC_ATTACH_TOKEN, sc_attach_how=how,
            sc_attach_request_id=attach_request.id if attach_request else False)

    def _sc_attach_to_team(self, team, how, attach_request=None):
        """Link this player to ``team`` (reactivating an archived player),
        as a gated write. The caller ran the gate."""
        self.ensure_one()
        writer = self.with_context(active_test=False)._sc_attach_writer(how, attach_request)
        vals = {}
        if not writer.active:
            vals['active'] = True
        if team not in writer.team_ids:
            vals['team_ids'] = [fields.Command.link(team.id)]
        if vals:
            writer.write(vals)
        return writer

    # ------------------------------------------------------------------
    # The write guard + the audit
    # ------------------------------------------------------------------
    def write(self, vals):
        if 'team_ids' not in vals:
            return super().write(vals)
        records = self.sudo().with_context(active_test=False)
        before = {player.id: set(player.team_ids.ids) for player in records}

        def added_pairs():
            records.invalidate_recordset(['team_ids'])
            return [(player.id, team_id) for player in records
                    for team_id in set(player.team_ids.ids) - before[player.id]]

        if self._sc_attach_guarded():
            with self.env.cr.savepoint():
                res = super().write(vals)
                if added_pairs():
                    raise AccessError(self._sc_attach_guard_message())
        else:
            res = super().write(vals)
        self._sc_attach_log(added_pairs())
        return res

    def _sc_attach_guarded(self):
        """Does a membership ADD by the current env need the gate's token?
        A portal (share) user's own write without it does."""
        env = self.env
        return (not env.su and env.user._is_portal()
                and env.context.get('sc_attach_token') is not SC_ATTACH_TOKEN)

    def _sc_attach_guard_message(self):
        return self.env._("A player can only be added to a team from the app's « Add a player » panel.")

    def _sc_attach_how_label(self, how, attach_request=None):
        if how == 'request' and attach_request:
            return self.env._("request #%(id)s from %(user)s, approved",
                     id=attach_request.id, user=attach_request.requested_by_id.name)
        return {
            'admin': self.env._("clinic administrator"),
            'own_player': self.env._("already one of this user's players"),
            'created': self.env._("player created by this user"),
            'same_org': self.env._("already on a team of the same organization"),
        }.get(how) or self.env._("back office")

    @api.model
    def _sc_attach_log(self, pairs):
        """Post the attach note on the player and on the team for each
        ``(player_id, team_id)`` added, and close the pending requests the
        attach answers."""
        if not pairs:
            return
        env = self.env
        Request = env['sports.team.attach.request'].sudo()
        approving = Request.browse(env.context.get('sc_attach_request_id') or [])
        how = env.context.get('sc_attach_how') or ('admin' if _is_admin(env.user) else 'backoffice')
        label = self._sc_attach_how_label(how, approving.exists())
        user = env.user.name
        Patient = self.sudo().with_context(active_test=False)
        Team = env['sports.team'].sudo().with_context(active_test=False)
        for player_id, team_id in pairs:
            player, team = Patient.browse(player_id), Team.browse(team_id)
            player.message_post(
                body=self.env._("Added to team %(team)s by %(user)s (%(how)s).",
                       team=team.name, user=user, how=label),
                subtype_xmlid='mail.mt_note')
            team.message_post(
                body=self.env._("%(player)s added to the team by %(user)s (%(how)s).",
                       player=player.name, user=user, how=label),
                subtype_xmlid='mail.mt_note')
        others = Request.search([('state', '=', 'pending'), ('id', 'not in', approving.ids)]).filtered(
            lambda req: (req.patient_id.id, req.team_id.id) in set(pairs))
        others._sc_close('cancelled')


class SportsTeamAttach(models.Model):
    _inherit = 'sports.team'

    def write(self, vals):
        if 'patient_ids' not in vals:
            return super().write(vals)
        records = self.sudo().with_context(active_test=False)
        before = {team.id: set(team.patient_ids.ids) for team in records}

        def added_pairs():
            records.invalidate_recordset(['patient_ids'])
            return [(player_id, team.id) for team in records
                    for player_id in set(team.patient_ids.ids) - before[team.id]]

        Patient = self.env['sports.patient']
        if Patient._sc_attach_guarded():
            with self.env.cr.savepoint():
                res = super().write(vals)
                if added_pairs():
                    raise AccessError(Patient._sc_attach_guard_message())
        else:
            res = super().write(vals)
        Patient._sc_attach_log(added_pairs())
        return res


class SportsTeamAttachRequest(models.Model):
    """A therapist's request to add a player they cannot add directly (task
    1673). Portal users never read it through the ORM (no ACL): the app's
    routes run sudo behind ``_sc_may_decide`` / the requester check."""
    _name = 'sports.team.attach.request'
    _description = 'Team addition request'
    _inherit = ['mail.thread']
    _order = 'create_date desc, id desc'
    _rec_name = 'patient_id'

    patient_id = fields.Many2one('sports.patient', string='Player', required=True,
                                 ondelete='cascade', index=True)
    team_id = fields.Many2one('sports.team', string='Team', required=True,
                              ondelete='cascade', index=True)
    requested_by_id = fields.Many2one('res.users', string='Requested by', required=True,
                                      default=lambda self: self.env.user, ondelete='cascade')
    reason = fields.Text()
    state = fields.Selection([
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('refused', 'Refused'),
        ('cancelled', 'Cancelled'),
    ], default='pending', required=True, tracking=True, index=True)
    approver_id = fields.Many2one('res.users', string='Assigned to', ondelete='set null')
    activity_id = fields.Many2one('mail.activity', string='To-do', ondelete='set null')
    decided_by_id = fields.Many2one('res.users', string='Decided by', ondelete='set null')
    decided_on = fields.Datetime()
    refusal_reason = fields.Text()

    # -- creation ---------------------------------------------------------
    @api.model
    def _sc_request(self, patient, team, reason=''):
        """The pending request of the current user for ``patient`` on
        ``team`` — reused when one exists, else created (post on the team,
        To-Do for the approver). Runs sudo; the caller ran the gate."""
        Request = self.sudo()
        existing = Request.search([
            ('patient_id', '=', patient.id), ('team_id', '=', team.id),
            ('requested_by_id', '=', self.env.user.id), ('state', '=', 'pending')], limit=1)
        if existing:
            return existing
        req = Request.create({
            'patient_id': patient.id, 'team_id': team.id,
            'requested_by_id': self.env.user.id, 'reason': (reason or '').strip() or False,
        })
        req._sc_assign()
        team.sudo().message_post(
            body=self.env._("%(user)s asked to add %(player)s to the team (request #%(id)s).",
                   user=self.env.user.name, player=patient.sudo().name, id=req.id),
            subtype_xmlid='mail.mt_note')
        return req

    def _sc_approver(self):
        """Who decides: a head therapist staffed on one of the player's
        teams, else a therapist there, else the clinic admin
        (``base.user_admin``). Never the requester."""
        self.ensure_one()
        teams = self.patient_id.sudo().team_ids
        staff = self.env['sports.team.staff'].sudo().search(
            [('team_id', 'in', teams.ids or [0]), ('role', 'in', list(ATTACH_ROLES))], order='id')
        for role in ('head_therapist', 'therapist'):
            users = staff.filtered(lambda s: s.role == role).mapped('user_ids').filtered(
                lambda u: u.active and u != self.requested_by_id)
            if users:
                return users[:1]
        return self.env.ref('base.user_admin', raise_if_not_found=False) or self.env['res.users']

    def _sc_assign(self):
        todo = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        model_id = self.env['ir.model']._get_id('sports.patient')
        for req in self.sudo():
            approver = req._sc_approver()
            if not approver:
                continue
            lang = approver.lang or self.env.lang
            this = req.with_context(lang=lang)
            activity = self.env['mail.activity'].sudo().with_context(
                lang=lang, mail_activity_quick_update=True).create({
                    'res_model_id': model_id,
                    'res_id': req.patient_id.id,
                    'activity_type_id': todo.id if todo else False,
                    'summary': this._sc_summary(),
                    'note': this._sc_todo_note(),
                    'user_id': approver.id,
                    'date_deadline': fields.Date.context_today(approver),
                })
            req.write({'approver_id': approver.id, 'activity_id': activity.id})

    def _sc_summary(self):
        return self.env._("Team addition request")

    def _sc_todo_note(self):
        self.ensure_one()
        body = self.env._("%(user)s asks to add this player to team %(team)s. "
                 "Approve or refuse it from « To do » on the home page.",
                 user=self.requested_by_id.name, team=self.team_id.name)
        note = Markup('<p>%s</p>') % body
        if self.reason:
            note += Markup('<p>%s</p>') % self.env._("Reason: %s", self.reason)
        return note

    # -- who may do what --------------------------------------------------
    def _sc_may_decide(self, user=None):
        """A clinic / system admin, or a therapist / head therapist staffed
        on one of the player's teams (never the requester)."""
        self.ensure_one()
        user = user or self.env.user
        if _is_admin(user):
            return True
        if user == self.sudo().requested_by_id or not _is_therapist(user):
            return False
        teams = self.sudo().patient_id.team_ids
        return bool(_attach_roles_teams(self.env, user, teams))

    @api.model
    def _sc_decidable(self, teams=None):
        """The pending requests the current user may decide, newest first;
        ``teams``: only those whose player is on one of them."""
        domain = [('state', '=', 'pending')]
        if teams is not None:
            domain.append(('patient_id.team_ids', 'in', teams.ids or [0]))
        user = self.env.user
        pending = self.sudo().search(domain)
        if _is_admin(user):
            return pending
        if not _is_therapist(user):
            return pending.browse()
        mine = self.env['sports.team.staff'].sudo().search([
            ('partner_id', '=', user.partner_id.id), ('role', 'in', list(ATTACH_ROLES))]).team_id
        return pending.filtered(lambda req: req.requested_by_id != user and (
            req.patient_id.team_ids & mine))

    # -- decisions --------------------------------------------------------
    def _sc_check_decide(self):
        for req in self.sudo():
            if req.state != 'pending':
                raise UserError(self.env._("This request was already answered."))
            if not req._sc_may_decide():
                raise AccessError(self.env._("You can't answer this request."))

    def action_sc_approve(self):
        self._sc_check_decide()
        for req in self.sudo():
            req.write({'state': 'approved', 'decided_by_id': self.env.user.id,
                       'decided_on': fields.Datetime.now()})
            req.patient_id.with_env(self.env)._sc_attach_to_team(req.team_id, 'request', req)
            req._sc_close_activity(self.env._("Approved."))
            req._sc_notify(self.env._("Your request to add %(player)s to %(team)s was approved. "
                             "The player is now on the team.",
                             player=req.patient_id.name, team=req.team_id.name))
        return True

    def action_sc_refuse(self, reason=''):
        self._sc_check_decide()
        reason = (reason or '').strip()
        for req in self.sudo():
            req.write({'state': 'refused', 'decided_by_id': self.env.user.id,
                       'decided_on': fields.Datetime.now(), 'refusal_reason': reason or False})
            req._sc_close_activity(self.env._("Refused.") + (' ' + reason if reason else ''))
            message = self.env._("Your request to add %(player)s to %(team)s was refused.",
                        player=req.patient_id.name, team=req.team_id.name)
            if reason:
                message += ' ' + self.env._("Reason: %s", reason)
            req._sc_notify(message)
        return True

    def _sc_close(self, state):
        """Close pending requests answered by another path (``cancelled``)."""
        for req in self.sudo():
            req.write({'state': state, 'decided_on': fields.Datetime.now()})
            req._sc_close_activity(self.env._("Closed: the player is already on the team."))

    def _sc_close_activity(self, feedback):
        activity = self.activity_id.sudo().exists()
        if activity:
            activity.action_feedback(feedback=feedback)

    def _sc_notify(self, body):
        """Tell the requester (e-mail / inbox), from the team."""
        partner = self.requested_by_id.partner_id
        if partner:
            self.team_id.sudo().message_notify(
                partner_ids=partner.ids, body=body, subject=self.env._("Team addition request"))
