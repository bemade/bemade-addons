# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Tasks 1813 / 1810: searchable team scope of a « res_model / res_id » row.

``ir.rule._compute_domain`` evaluates a rule's domain once per user and
CACHES the result (ormcache on the uid) until the rules are reloaded. A
domain built from ``user.….mapped(...)`` / ``user.….ids`` therefore freezes
the user's lists of teams, players and events for the life of the worker: a
player added to a staffed team after the first access stays invisible (the
« Tâches » tab of a new player showed none of their to-dos until a
restart — #1810).

A relational condition on ``user.id`` has no such problem (the cached
domain holds only the user's id; the join runs in SQL at every search), but
``res_id`` is a plain integer: it cannot be followed. These non-stored,
searchable fields give the rows on ``mail.activity``, ``mail.followers``,
``mail.message`` and ``ir.attachment`` a relational face:

* ``sc_team_ids`` — the teams of the record the row hangs on: a player's
  teams, an injury's player's teams, the team itself, an event's teams
  (an attachment on a to-do: the to-do's record's teams). Rules read
  ``('sc_team_ids.staff_ids.user_ids', 'in', user.id)``.
* ``sc_direct_user_ids`` — the users tied to the record itself rather than
  through a team: an event's assigned staff (the therapists who cover it,
  task 1714) and a quick note's owner (task 1244). Rules read
  ``('sc_direct_user_ids', 'in', user.id)``.

The search methods resolve the condition to an id sub-query at search time
(sudo, archived records included, like the record rules they mirror), so the
rule domain stays a constant per user.
"""
from odoo import api, fields, models
from odoo.fields import Domain

# The records whose rows are team-scoped, and how to reach their teams.
_TEAM_PATHS = {
    'sports.team': 'id',
    'sports.patient': 'team_ids',
    'sports.patient.injury': 'patient_id.team_ids',
    'sports.event': 'team_ids',
}


def _sub_domain(operator, value):
    """The comodel domain of an ``in`` / ``any`` condition, or None."""
    if operator == 'in':
        return Domain('id', 'in', list(value))
    if operator in ('any', 'any!'):
        if isinstance(value, Domain):
            return value
        if isinstance(value, (list, tuple)):
            return Domain(value)
        # a Query
        return Domain('id', 'in', value)
    return None


class ScRecordScopeMixin(models.AbstractModel):
    _name = 'sc.record.scope.mixin'
    _description = 'Sports clinic: team scope of a res_model / res_id row'

    # The fields that name the related record (mail.message uses « model »).
    _sc_scope_model_field = 'res_model'
    _sc_scope_id_field = 'res_id'
    # Rows on a to-do follow the to-do's record (attachments only).
    _sc_scope_through_activity = False

    sc_team_ids = fields.Many2many(
        comodel_name='sports.team',
        string='Clinic Teams (scope)',
        compute='_compute_sc_scope',
        search='_search_sc_team_ids',
        compute_sudo=True,
    )
    sc_direct_user_ids = fields.Many2many(
        comodel_name='res.users',
        string='Clinic Users (scope)',
        compute='_compute_sc_scope',
        search='_search_sc_direct_user_ids',
        compute_sudo=True,
    )

    # ------------------------------------------------------------------
    # Compute (display only; the rules use the search methods)
    # ------------------------------------------------------------------
    def _sc_scope_target(self):
        """The related clinic record of this row, sudo, or an empty value."""
        self.ensure_one()
        model = self[self._sc_scope_model_field]
        res_id = self[self._sc_scope_id_field]
        if self._sc_scope_through_activity and model == 'mail.activity' and res_id:
            activity = self.env['mail.activity'].sudo().browse(res_id).exists()
            model, res_id = activity.res_model, activity.res_id
        if not model or not res_id or model not in self.env:
            return None
        return self.env[model].sudo().with_context(active_test=False).browse(res_id).exists()

    def _compute_sc_scope(self):
        Teams = self.env['sports.team']
        Users = self.env['res.users']
        for row in self:
            target = row._sc_scope_target()
            teams, users = Teams, Users
            if target:
                path = _TEAM_PATHS.get(target._name)
                if path == 'id':
                    teams = target
                elif path:
                    teams = target.mapped(path)
                if target._name == 'sports.event':
                    users = target.assigned_staff_ids
                elif target._name == 'sports.quick.note':
                    users = target.user_id
            row.sc_team_ids = teams
            row.sc_direct_user_ids = users

    # ------------------------------------------------------------------
    # Search (what the record rules use)
    # ------------------------------------------------------------------
    def _sc_scope_domain(self, record_queries):
        """``record_queries``: {model: Query of its ids in scope}. The rows on
        those records (and, for attachments, on the to-dos of those
        records)."""
        mfield, ifield = self._sc_scope_model_field, self._sc_scope_id_field
        branches = [
            Domain(mfield, '=', model) & Domain(ifield, 'in', query)
            for model, query in record_queries.items()
        ]
        if self._sc_scope_through_activity and record_queries:
            activities = self.env['mail.activity'].sudo().with_context(active_test=False)._search(
                Domain.OR(
                    Domain('res_model', '=', model) & Domain('res_id', 'in', query)
                    for model, query in record_queries.items()
                ))
            branches.append(Domain(mfield, '=', 'mail.activity') & Domain(ifield, 'in', activities))
        return Domain.OR(branches) if branches else Domain.FALSE

    @api.model
    def _search_sc_team_ids(self, operator, value):
        team_domain = _sub_domain(operator, value)
        if team_domain is None:
            return NotImplemented
        queries = {}
        for model, path in _TEAM_PATHS.items():
            Model = self.env[model].sudo().with_context(active_test=False)
            if path == 'id':
                queries[model] = Model._search(team_domain)
            else:
                queries[model] = Model._search(Domain(path, 'any', team_domain))
        return self._sc_scope_domain(queries)

    @api.model
    def _search_sc_direct_user_ids(self, operator, value):
        user_domain = _sub_domain(operator, value)
        if user_domain is None:
            return NotImplemented
        events = self.env['sports.event'].sudo().with_context(active_test=False)
        notes = self.env['sports.quick.note'].sudo().with_context(active_test=False)
        return self._sc_scope_domain({
            'sports.event': events._search(Domain('assigned_staff_ids', 'any', user_domain)),
            'sports.quick.note': notes._search(Domain('user_id', 'any', user_domain)),
        })


class MailActivity(models.Model):
    _name = 'mail.activity'
    _inherit = ['mail.activity', 'sc.record.scope.mixin']


class MailFollowers(models.Model):
    _name = 'mail.followers'
    _inherit = ['mail.followers', 'sc.record.scope.mixin']


class MailMessage(models.Model):
    _name = 'mail.message'
    _inherit = ['mail.message', 'sc.record.scope.mixin']
    _sc_scope_model_field = 'model'


class IrAttachment(models.Model):
    _name = 'ir.attachment'
    _inherit = ['ir.attachment', 'sc.record.scope.mixin']
    _sc_scope_through_activity = True
