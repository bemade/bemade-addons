from odoo import models, fields, api, _, Command
from odoo.addons.phone_validation.tools import phone_validation
from odoo.exceptions import ValidationError, AccessError, UserError
from odoo.tools.misc import format_datetime
from datetime import timedelta
import logging


_logger = logging.getLogger(__name__)

# Roles allowed to author/edit/dismiss the team announcement (task 1270). All
# other staff (coaches included) get read-only access.
ANNOUNCEMENT_TP_ROLES = ("head_therapist", "therapist", "doctor")

# Task 1533: horizon (days) of the « Upcoming events » block. ONE window for
# the team dashboard, its portal view and the morning briefing's event union
# (which reads dashboard_upcoming_event_ids). Configurable in Settings via the
# ir.config_parameter below; the default lives in code, like the activity
# window (task 1392) — no data record.
DASHBOARD_UPCOMING_EVENTS_DAYS_PARAM = "bemade_sports_clinic.dashboard_upcoming_events_days"
DASHBOARD_UPCOMING_EVENTS_DAYS_DEFAULT = 14


class SportsTeam(models.Model):
    _name = "sports.team"
    _description = "Sports Team"
    _inherit = ["mail.thread", "mail.activity.mixin"]

    name = fields.Char()
    event_ids = fields.Many2many(
        comodel_name="sports.event",
        relation="sports_event_team_rel",
        column1="team_id",
        column2="event_id",
        string="Events",
    )
    patient_ids = fields.Many2many(
        comodel_name="sports.patient",
        relation="sports_team_patient_rel",
        column1="team_id",
        column2="patient_id",
        string="Players",
        tracking=True,
    )
    player_count = fields.Integer(compute="_compute_player_counts")
    injured_count = fields.Integer(compute="_compute_player_counts")
    healthy_count = fields.Integer(compute="_compute_player_counts")
    # Three-way team-health breakdown (task 1272) for the red/yellow/green
    # dashboard header. The existing injured_count/healthy_count are only
    # two-way (injured vs not) — insufficient to separate no_play from
    # practice_ok. Reuse the existing sports.patient.stage scheme.
    stage_no_play_count = fields.Integer(
        string="No Play", compute="_compute_stage_counts"
    )
    stage_practice_ok_count = fields.Integer(
        string="Practice OK", compute="_compute_stage_counts"
    )
    stage_healthy_count = fields.Integer(
        string="Healthy", compute="_compute_stage_counts"
    )
    # Backend team-dashboard page (task 1272): players with recent TP-visible
    # activity, ranked by TP dashboard score. Non-stored — recomputed per read
    # so the recency window applies live.
    dashboard_active_patient_ids = fields.Many2many(
        comodel_name="sports.patient",
        string="Recently Active Players",
        compute="_compute_dashboard_active_patients",
    )
    # Portal dashboard (task 1382, digest epic): red/yellow players who are NOT
    # in the recent-changes set, so they stay visible below it. Cheap compute —
    # reuses stage + the existing active set only; no per-player audit query.
    dashboard_watchlist_patient_ids = fields.Many2many(
        comodel_name="sports.patient",
        string="Other Players to Watch",
        compute="_compute_dashboard_watchlist_patients",
    )
    dashboard_upcoming_event_ids = fields.Many2many(
        comodel_name="sports.event",
        string="Upcoming Events",
        compute="_compute_dashboard_upcoming_events",
    )
    # Task 1272 (deferred from #1273): per-team toggle. When on, the player's
    # position is shown as card context on this team's dashboards (portal cards
    # + backend kanban digest). Default off; other teams are unaffected.
    show_position_on_dashboard = fields.Boolean(
        string="Show Player Position on Dashboard",
        default=True,
        help="When enabled, each player's position is shown as context on this "
        "team's dashboard cards.",
    )
    activity_count = fields.Integer(compute="_compute_activity_count")
    # Daily dashboard-digest snapshots (task 1267). One per local date; the
    # capture/purge crons on sports.team.digest maintain them.
    digest_ids = fields.One2many(
        comodel_name="sports.team.digest",
        inverse_name="team_id",
        string="Daily Digests",
    )
    digest_count = fields.Integer(compute="_compute_digest_count")
    digest_retention_days = fields.Integer(
        string="Digest Retention (days)",
        default=365,
        help="How long this team's daily dashboard-digest snapshots are kept "
        "before the purge cron removes them. Set to 0 to keep indefinitely.",
    )
    parent_id = fields.Many2one(
        comodel_name="res.partner",
        string="Parent Organization",
        ondelete="restrict",
        tracking=True,
    )
    staff_ids = fields.One2many(
        comodel_name="sports.team.staff",
        inverse_name="team_id",
        tracking=True,
    )
    # Task 1416: the team form shows the staff in two sections. « Staff » =
    # the lasting rows (manual + organization, editable there); « Temporary
    # staff » = the rows that exist only inside a window (temporary access
    # grants and #539 event coverage), read-only — managed by the grant /
    # the event. Both are subsets of ``staff_ids`` (same inverse, domain).
    permanent_staff_ids = fields.One2many(
        comodel_name="sports.team.staff",
        inverse_name="team_id",
        string="Staff",
        domain=[("source", "in", ("manual", "org"))],
        copy=False,
    )
    temp_staff_ids = fields.One2many(
        comodel_name="sports.team.staff",
        inverse_name="team_id",
        string="Temporary Staff",
        domain=[("source", "in", ("temp", "event"))],
        readonly=True,
        copy=False,
    )
    staff_grant_ids = fields.One2many(
        comodel_name="sports.staff.grant",
        inverse_name="team_id",
        string="Temporary Access Grants",
        copy=False,
    )
    staff_grant_count = fields.Integer(
        compute="_compute_staff_grant_count", string="Temporary Access"
    )
    head_coach_id = fields.Many2one(
        comodel_name="res.partner",
        compute="_compute_head_coach",
        store=True,
    )
    head_coach_name = fields.Char(
        related="head_coach_id.name",
        string="Head Coach Name",
    )
    head_therapist_id = fields.Many2one(
        comodel_name="res.partner",
        compute="_compute_head_therapist",
        store=True,
        string="Head Therapist",
    )
    head_therapist_name = fields.Char(
        related="head_therapist_id.name",
        string="Head Therapist Name",
    )
    website = fields.Char()
    # Team announcement (task 1270, digest epic slice F). A single TP-authored,
    # all-staff-visible note with an OPTIONAL soft deadline. It stays on the
    # dashboard until a TP dismisses it; the deadline only drives a visual
    # "expired" flag (see _compute_announcement_is_expired). Every change is
    # audited into sports.team.note.history via the write/create hooks. Law 25:
    # broadcast to coaches + emailed, so it must never carry player PHI — the
    # compose surfaces warn the author (backend + portal).
    announcement = fields.Text(
        string="Team Announcement",
        tracking=True,
        help="A note visible to all team staff (coaches included) on the "
        "dashboard and in the morning briefing email. Do NOT include "
        "confidential medical information about any player.",
    )
    announcement_deadline = fields.Date(
        string="Valid Until",
        help="Optional. When set and passed, the announcement is flagged as "
        "expired but stays on the dashboard until a treatment professional "
        "dismisses it.",
    )
    announcement_author_id = fields.Many2one(
        comodel_name="res.users",
        string="Announcement Author",
        readonly=True,
    )
    announcement_date = fields.Datetime(
        string="Announcement Posted On",
        readonly=True,
    )
    announcement_is_expired = fields.Boolean(
        string="Announcement Expired",
        compute="_compute_announcement_is_expired",
        help="True when the announcement has a deadline that has passed. Blank "
        "deadline never expires.",
    )
    note_history_ids = fields.One2many(
        comodel_name="sports.team.note.history",
        inverse_name="team_id",
        string="Announcement History",
        readonly=True,
    )
    # Portal /my/teams "recent activity" sort (task 1401). The most recent
    # PLAYER activity on the team, per dashboard role, pushed here incrementally
    # by sports.patient._bump_dashboard_activity (the ONE site that writes the
    # patient dashboard_last_activity_<role> stamps) — never recomputed over the
    # roster. Two role-scoped stamps, mirroring the patient fields, because the
    # Law 25 discipline of this addon applies to ORDER too: a coach's list must
    # not move on TP-only activity (internal notes, hidden injuries), not even
    # implicitly. NULL = no recorded player activity yet; sorts last.
    last_player_activity_coach_at = fields.Datetime(
        string="Last Coach-visible Player Activity",
        index=True,
        copy=False,
        readonly=True,
    )
    last_player_activity_tp_at = fields.Datetime(
        string="Last TP-visible Player Activity",
        index=True,
        copy=False,
        readonly=True,
    )
    allowed_user_ids = fields.Many2many(
        comodel_name="res.users",
        compute="_compute_allowed_user_ids",
        inverse="_inverse_allowed_user_ids",
    )

    def _roster(self):
        """The full roster, archived members included.

        ``patient_ids`` is read under ``active_test``, which silently drops
        archived players from the very field we need to sync. The Law 25 clock
        sync below MUST go through this — an archived-but-rostered player is an
        allowed state, and a naive read would make _sync_date_left_last_team skip
        the player it was called for. Established idiom in this addon (cf.
        base_partner_merge, patient_merge_wizard).
        """
        return self.sudo().with_context(active_test=False).patient_ids

    def write(self, vals):
        editing_announcement = (
            "announcement" in vals or "announcement_deadline" in vals
        )
        if editing_announcement:
            for rec in self:
                if not rec._user_can_edit_announcement():
                    raise AccessError(
                        _(
                            "Only treatment professionals assigned to this team "
                            "can edit the team announcement."
                        )
                    )
        old_announcements = {}
        if "announcement" in vals:
            vals = dict(vals)
            vals.setdefault("announcement_author_id", self.env.user.id)
            vals.setdefault("announcement_date", fields.Datetime.now())
            old_announcements = {
                rec.id: (rec.announcement or "").strip() for rec in self
            }
        previous_patients = self._roster()
        # Task 1415: a team changing organization drops the old organization's
        # propagated staff and receives the new one's. Re-parenting runs that
        # sync sudo, so only internal users may change a team's organization
        # (a portal TP with team write access must not be able to pull an
        # organization's staff onto a team — review finding).
        # Task 1659: and only an ADMIN among them — the organization's staff
        # lines follow the team (sudo), so re-parenting is a staff change.
        if "parent_id" in vals and not self.env.su and not self._sc_staff_admin(self.env.user):
            raise AccessError(
                _("Only clinic administrators can change a team's parent organization.")
            )
        old_parents = (
            {rec.id: rec.parent_id for rec in self} if "parent_id" in vals else {}
        )
        res = super().write(vals)
        if "name" in vals:
            # Task 1796: the team's staff channel is named after the team.
            self.env["portal.kit"]._sc_chat_sync_teams(self)
        if "parent_id" in vals:
            self._sync_organization_staff(old_parents)
        if "staff_ids" in vals or "patient_ids" in vals:
            current_patients = self._roster()
            (current_patients | previous_patients).recompute_followers()
            if "patient_ids" in vals:
                # Maintain the Law 25 retention clock on the team side too. The
                # helper is idempotent and self-correcting, so the union of the
                # previous and current rosters handles joins and leaves in one
                # pass. This is the team-side path that used to leave players
                # teamless with a NULL clock (never anonymized) and let a stale
                # clock survive a rejoin (anonymized early).
                (current_patients | previous_patients)._sync_date_left_last_team()
                # Task 1800: a player who left the team a removal was
                # requested for has the request answered.
                self._sc_removal_requesters()._sc_resolve_removal_requests()
        if "announcement" in vals:
            self._log_announcement_history(old_announcements)
        return res

    @api.model_create_multi
    def create(self, vals_list):
        res = super().create(vals_list)
        # Task 1415: a team created under an organization gets its staff.
        if res.filtered("parent_id"):
            res.filtered("parent_id")._sync_organization_staff()
        for index, rec in enumerate(res):
            if "staff_ids" in vals_list[index] or "patient_ids" in vals_list[index]:
                patients = rec._roster()
                patients.recompute_followers()
                if "patient_ids" in vals_list[index]:
                    patients._sync_date_left_last_team()
            if (vals_list[index].get("announcement") or "").strip():
                # Stamp authorship and open the audit trail for a team created
                # with an announcement already set.
                stamp = {}
                if not vals_list[index].get("announcement_author_id"):
                    stamp["announcement_author_id"] = self.env.user.id
                if not vals_list[index].get("announcement_date"):
                    stamp["announcement_date"] = fields.Datetime.now()
                if stamp:
                    super(SportsTeam, rec).write(stamp)
                rec._log_announcement_history({rec.id: ""})
        return res

    # --------------------------------------------------------- announcement (1270)
    @api.onchange("announcement")
    def _onchange_announcement_law25_warning(self):
        """Law 25 (task 1380): the announcement is broadcast to coaches and
        emailed, so it must never carry player PHI. On the backend, surface a
        native warning popup as soon as the author composes/edits content —
        replacing the permanent inline banner. Gated to content present so
        clearing/dismissing the announcement stays silent."""
        if (self.announcement or "").strip():
            return {
                "warning": {
                    "title": _("Privacy (Law 25)"),
                    "message": _(
                        "Visible to all team staff (coaches included) and sent "
                        "by email — do not include any confidential medical "
                        "information about a player."
                    ),
                }
            }

    @api.depends("announcement_deadline")
    def _compute_announcement_is_expired(self):
        today = fields.Date.context_today(self)
        for rec in self:
            rec.announcement_is_expired = bool(
                rec.announcement_deadline and rec.announcement_deadline < today
            )

    @api.model
    def _sc_staff_admin(self, user):
        """Task 1659: who may change staff composition — a clinic
        administrator or a system administrator (internal)."""
        return bool(user._is_internal() and (
            user.has_group("base.group_system")
            or user.has_group("bemade_sports_clinic.group_sports_clinic_admin")))

    def _user_can_edit_announcement(self, user=None):
        """Whether ``user`` (default: current) may author/edit/dismiss THIS
        team's announcement. Admins/system always may; otherwise only staff
        holding a treatment-professional role on this team."""
        self.ensure_one()
        user = user or self.env.user
        if user.has_group("base.group_system") or user.has_group(
            "bemade_sports_clinic.group_sports_clinic_admin"
        ):
            return True
        return bool(
            self.sudo().staff_ids.filtered(
                lambda s: s.role in ANNOUNCEMENT_TP_ROLES and user in s.user_ids
            )
        )

    def _log_announcement_history(self, old_by_id):
        """Append one audit row per team whose announcement text changed. The
        action is inferred from the transition: cleared -> ``dismiss``, first
        content -> ``set``, otherwise ``edit``. Created via sudo() so the
        read-only model stays append-only from every role."""
        History = self.env["sports.team.note.history"].sudo()
        for rec in self:
            old = old_by_id.get(rec.id, "")
            new = (rec.announcement or "").strip()
            if new == old:
                continue
            if not new:
                action = "dismiss"
            elif not old and self.env.context.get("sc_announcement_restore"):
                # Task 1663: the undo of an archive.
                action = "restore"
            elif not old:
                action = "set"
            else:
                action = "edit"
            History.create(
                {
                    "team_id": rec.id,
                    "body": rec.announcement or "",
                    "author_id": self.env.user.id,
                    "action": action,
                }
            )

    def action_dismiss_announcement(self):
        """Clear the announcement and log a ``dismiss`` history entry. TP-only
        (enforced by the write guard). 'Stay until dismissed': the deadline is
        only a visual flag, so this is the sole way an announcement leaves the
        dashboard."""
        for rec in self:
            if not rec._user_can_edit_announcement():
                raise AccessError(
                    _(
                        "Only treatment professionals assigned to this team can "
                        "dismiss the team announcement."
                    )
                )
            rec.write({"announcement": False, "announcement_deadline": False})
        return True

    def _sc_removal_requesters(self):
        """Task 1800: the players (active or not) with a removal request
        about these teams."""
        return self.env["sports.patient"].sudo().with_context(active_test=False).search(
            [("pending_removal_team_id", "in", self.ids)])

    def unlink(self):
        to_recompute = self._roster()
        # Task 1800: a deleted team answers the removal requests about it.
        # Before super(): the FK's SET NULL would otherwise leave a request
        # without a team, which the database refuses.
        self._sc_removal_requesters()._sc_clear_removal_requests()
        res = super().unlink()
        to_recompute.recompute_followers()
        # The team is gone; players left teamless by its deletion need their
        # retention clock stamped.
        to_recompute._sync_date_left_last_team()
        return res

    def _sync_organization_staff(self, old_parents=None):
        """Task 1415: (re)apply the organization staff lines to these teams.

        ``old_parents`` (team id -> previous res.partner) lets a re-parent
        drop the previous organization's propagated rows on the team before
        the new organization's lines are applied. Runs sudo: the trigger may
        be a clinic user editing the team form who has no write access on the
        organization lines."""
        Line = self.env["sports.organization.staff"].sudo().with_context(
            active_test=False
        )
        for team in self:
            orgs = team.parent_id
            old = (old_parents or {}).get(team.id)
            if old and old != team.parent_id:
                orgs |= old
            if not orgs:
                continue
            lines = Line.search([("organization_id", "in", orgs.ids)])
            if lines:
                lines._sync(teams=team)

    @api.depends("patient_ids.is_injured")
    def _compute_player_counts(self):
        for rec in self:
            rec.player_count = len(rec.patient_ids)
            rec.injured_count = len(rec.patient_ids.filtered(lambda p: p.is_injured))
            rec.healthy_count = rec.player_count - rec.injured_count

    @api.depends("patient_ids.stage")
    def _compute_stage_counts(self):
        for rec in self:
            players = rec.patient_ids
            rec.stage_no_play_count = len(
                players.filtered(lambda p: p.stage == "no_play")
            )
            rec.stage_practice_ok_count = len(
                players.filtered(lambda p: p.stage == "practice_ok")
            )
            rec.stage_healthy_count = len(
                players.filtered(lambda p: p.stage == "healthy")
            )

    @api.depends(
        "patient_ids.dashboard_last_activity_tp", "patient_ids.dashboard_score_tp"
    )
    def _compute_dashboard_active_patients(self):
        cutoff = self.env["sports.patient"]._dashboard_window_cutoff()
        for rec in self:
            active = rec.patient_ids.filtered(
                lambda p: p.dashboard_last_activity_tp
                and p.dashboard_last_activity_tp >= cutoff
            ).sorted(key=lambda p: p.dashboard_score_tp, reverse=True)
            rec.dashboard_active_patient_ids = active

    @api.depends(
        "patient_ids.stage",
        "patient_ids.dashboard_last_activity_tp",
        "patient_ids.dashboard_score_tp",
    )
    def _compute_dashboard_watchlist_patients(self):
        # Red (no_play) + yellow (practice_ok) players who are NOT already in the
        # recent-changes set, ordered red -> yellow then alpha (sort_order splits
        # severity; last_name/first_name break ties). Set difference against the
        # SAME active set the recent-changes list renders from, so no player can
        # appear in both lists.
        for rec in self:
            active = rec.dashboard_active_patient_ids
            watchlist = rec.patient_ids.filtered(
                lambda p: p.stage in ("no_play", "practice_ok") and p not in active
            ).sorted(
                key=lambda p: (p.sort_order, p.last_name or "", p.first_name or "")
            )
            rec.dashboard_watchlist_patient_ids = watchlist

    @api.model
    def _dashboard_upcoming_events_days(self):
        """Horizon (days) of the upcoming-events block (task 1533). Configurable
        via ``DASHBOARD_UPCOMING_EVENTS_DAYS_PARAM``; defaults to 14; a
        non-numeric value falls back to the default and a zero/negative value
        is floored to 1 (mirrors ``sports.patient._dashboard_window_hours``)."""
        raw = self.env["ir.config_parameter"].sudo().get_param(
            DASHBOARD_UPCOMING_EVENTS_DAYS_PARAM, DASHBOARD_UPCOMING_EVENTS_DAYS_DEFAULT
        )
        try:
            days = int(raw)
        except (TypeError, ValueError):
            days = DASHBOARD_UPCOMING_EVENTS_DAYS_DEFAULT
        return max(days, 1)

    @api.model
    def _dashboard_upcoming_events_domain(self):
        """``sports.event`` domain of the upcoming-events block: starts between
        now and now + the configured horizon, not cancelled. Shared by the team
        dashboard compute and the morning briefing's assigned-events lookup
        (task 1636) so the two can never drift."""
        now = fields.Datetime.now()
        horizon = now + timedelta(days=self._dashboard_upcoming_events_days())
        return [
            ("date_start", ">=", now),
            ("date_start", "<=", horizon),
            ("state", "!=", "cancelled"),
        ]

    @api.depends("event_ids.date_start", "event_ids.state")
    def _compute_dashboard_upcoming_events(self):
        # Non-stored: a window change in Settings is live on the next read.
        domain = self._dashboard_upcoming_events_domain()
        for rec in self:
            events = rec.event_ids.filtered_domain(domain).sorted(
                key=lambda e: e.date_start
            )
            rec.dashboard_upcoming_event_ids = events

    @api.depends("staff_ids.role")
    def _compute_head_coach(self):
        for rec in self:
            staff = rec.staff_ids.filtered(lambda r: r.role == "head_coach")
            rec.head_coach_id = staff.partner_id if staff else False

    @api.depends("staff_ids.role")
    def _compute_head_therapist(self):
        for rec in self:
            staff = rec.staff_ids.filtered(lambda r: r.role == "head_therapist")
            rec.head_therapist_id = staff.partner_id if staff else False

    def _compute_activity_count(self):
        for rec in self:
            rec.activity_count = self.env['mail.activity'].search_count([
                ('res_model', '=', 'sports.team'),
                ('res_id', '=', rec.id)
            ])

    def _compute_digest_count(self):
        counts = dict(
            self.env["sports.team.digest"]._read_group(
                [("team_id", "in", self.ids)],
                groupby=["team_id"],
                aggregates=["__count"],
            )
        )
        for rec in self:
            rec.digest_count = counts.get(rec, 0)

    def action_view_digests(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Daily Digests"),
            "res_model": "sports.team.digest",
            "view_mode": "list,form",
            "domain": [("team_id", "=", self.id)],
            "context": {"default_team_id": self.id, "create": False},
        }

    def _staff_grant_domain(self):
        """Task 1416: the grants that concern this team — team-scoped ones
        and the organization-scoped ones of its parent organization."""
        self.ensure_one()
        domain = [("team_id", "=", self.id)]
        if self.parent_id:
            domain = [
                "|", ("team_id", "=", self.id),
                "&", ("scope", "=", "organization"),
                ("organization_id", "=", self.parent_id.id),
            ]
        return domain

    @api.depends("staff_grant_ids.state", "parent_id")
    def _compute_staff_grant_count(self):
        Grant = self.env["sports.staff.grant"]
        for rec in self:
            rec.staff_grant_count = Grant.search_count(
                rec._staff_grant_domain()
                + [("state", "in", ("scheduled", "active"))]
            ) if rec.id else 0

    def action_view_staff_grants(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": _("Temporary Access"),
            "res_model": "sports.staff.grant",
            "view_mode": "list,form",
            "domain": self._staff_grant_domain(),
            "context": {
                "default_scope": "team",
                "default_team_id": self.id,
                "search_default_open": 1,
            },
        }

    def _compute_allowed_user_ids(self):
        for rec in self:
            rec.allowed_user_ids = rec.staff_ids.user_ids

    def _inverse_allowed_user_ids(self):
        for rec in self:
            removed_staff = rec.staff_ids.filtered(
                lambda staff: staff.user_ids not in rec.allowed_user_ids
            )
            added_users = rec.allowed_user_ids - rec.staff_ids.user_ids
            removed_staff.unlink()
            self.env["sports.team.staff"].create(
                [
                    {
                        "team_id": rec.id,
                        "partner_id": user.partner_id.id,
                        "role": "other",
                    }
                    for user in added_users
                ]
            )

    def _bump_last_player_activity(self, roles, stamp):
        """Push a player-activity ``stamp`` to these teams for ``roles``
        (subset of ``('coach', 'tp')``), write-if-newer only (task 1401).

        Called from sports.patient._bump_dashboard_activity with the patient's
        teams, so the portal "recent activity" order follows player activity
        without any compute over the roster. Runs sudo: the trigger is usually a
        portal coach/TP editing a player or injury, who has no write access to
        the team record. Only the stamp fields are written; tracking/followers
        are left out of it.
        """
        roles = tuple(r for r in ("coach", "tp") if r in roles)
        if not roles or not self or not stamp:
            return
        for role in roles:
            field = "last_player_activity_%s_at" % role
            stale = self.sudo().filtered(
                lambda t: not t[field] or t[field] < stamp
            )
            if stale:
                stale.with_context(
                    tracking_disable=True, mail_notrack=True
                ).write({field: stamp})

    def remove_access(self, user):
        self.staff_ids.filtered(lambda staff: user in staff.user_ids).unlink()

    def _dashboard_url(self, base_url, internal=False):
        """Return this team's dashboard link for ONE recipient (task 1396).

        Shared *formatter* for every notification surface (urgent alerts,
        morning briefing) so the link shapes cannot drift apart again:
          - ``internal`` -> the backend action link, falling back to
            ``base_url`` when the action cannot be resolved;
          - otherwise -> the portal team dashboard, ``""`` without a base URL.

        Deciding *who* is internal stays with the caller on purpose: each
        surface holds a different and more accurate signal (a ``res.partner``
        on the urgent path, the recipient ``res.users`` itself on the briefing
        path). Only the formatting is shared.
        """
        self.ensure_one()
        if internal:
            action = self.env.ref(
                "bemade_sports_clinic.action_view_team",
                raise_if_not_found=False,
            )
            if not action:  # pragma: no cover - action always present
                return base_url
            return "%s/odoo/action-%s/%s" % (base_url, action.id, self.id)
        return "%s/my/team?team_id=%s" % (base_url, self.id) if base_url else ""


# Task 1796: the staff-row fields that change a team's staff channel.
CHAT_FIELDS = frozenset({"role", "team_id", "partner_id", "source"})


class TeamStaff(models.Model):
    _name = "sports.team.staff"
    _description = "Sports Team Staff"
    # Task 1645: the mobile (the partner's phone) is normalized / refused.
    _inherit = ["sc.phone.mixin"]
    _sc_phone_fields = ("mobile",)

    def _sc_phone_country(self, vals=None):
        partner = self.env["res.partner"]
        if vals and vals.get("partner_id"):
            partner = partner.browse(vals["partner_id"])
        partner = partner or self[:1].partner_id
        return partner.country_id or self.env.company.country_id

    sequence = fields.Integer()
    team_id = fields.Many2one(
        comodel_name="sports.team",
        string="Team",
        required=True,
        ondelete="cascade",
    )
    partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Staff Member",
        required=True,
        domain=[("is_company", "=", False)],
        ondelete="cascade",
    )
    active = fields.Boolean(related="partner_id.active")
    role = fields.Selection(
        selection=[
            ("head_coach", "Head Coach"),
            ("head_therapist", "Head Therapist"),
            ("coach", "Coach"),
            ("therapist", "Therapist"),
            ("doctor", "Doctor"),
            ("other", "Other"),
        ],
        required=True,
    )
    mobile = fields.Char(related="partner_id.phone", readonly=False)
    name = fields.Char(related="partner_id.name", readonly=False)
    parent_id = fields.Many2one(
        related="partner_id.parent_id",
        readonly=False,
        string="Organization",
        domain=[("is_company", "=", True)],
    )
    email = fields.Char(related="partner_id.email", readonly=False)
    user_ids = fields.One2many(related="partner_id.user_ids", readonly=True)
    has_portal_access = fields.Boolean(
        compute="_compute_has_portal_access", compute_sudo=True
    )
    silent_notifications = fields.Boolean(
        string="No Notifications",
        help="When checked, this staff member is granted access but is not "
             "added as a follower of the team's patients/injuries — they "
             "won't receive automatic notifications.",
    )
    is_auto_created = fields.Boolean(
        string="Auto-Created",
        default=False,
        help="True when this staff record was created automatically by an "
             "event-coverage assignment. Auto-created records are removed "
             "when their referencing events end or are cancelled.",
    )
    temporary_event_ids = fields.Many2many(
        comodel_name="sports.event",
        relation="sports_team_staff_event_rel",
        column1="staff_id",
        column2="event_id",
        string="Granting Events",
        help="Events that justify this temporary access. When the last "
             "event is removed and the record is auto-created, the record "
             "is unlinked.",
    )
    # Task 1415: provenance of the row. ``manual`` = hand-made on the team,
    # ``org`` = propagated from an organization staff line (task 1415),
    # ``event`` = temporary event coverage (task 539, ``is_auto_created``).
    # Distinct from ``is_auto_created`` on purpose: that flag is #539's and
    # its cleanup cron purges on it. Precedence: manual > org > event.
    # Task 1416 adds ``temp`` = dated temporary access (sports.staff.grant):
    # the row exists only inside the grant's window. Precedence:
    # manual > org > temp > event.
    source = fields.Selection(
        selection=[
            ("manual", "Manual"),
            ("org", "Organization"),
            ("temp", "Temporary access"),
            ("event", "Event coverage"),
        ],
        string="Source",
        default="manual",
        required=True,
        index=True,
        help="Manual: added on the team. Organization: propagated from the "
             "organization's staff list (edit it there). Temporary access: "
             "dated grant (replacement), present only inside its window. "
             "Event coverage: temporary access granted by an event assignment.",
    )
    org_staff_line_id = fields.Many2one(
        comodel_name="sports.organization.staff",
        string="Organization Staff Line",
        ondelete="set null",
        index=True,
        help="The organization staff line this row is propagated from "
             "(source = Organization).",
    )
    grant_id = fields.Many2one(
        comodel_name="sports.staff.grant",
        string="Temporary Access Grant",
        ondelete="set null",
        index=True,
        help="The temporary access grant this row is materialized from "
             "(source = Temporary access).",
    )
    temp_access_label = fields.Char(
        compute="_compute_temp_access_label",
        compute_sudo=True,
        string="Temporary Access",
        help="Why this row is temporary and until when (temporary access "
             "grant / event coverage).",
    )

    _team_staff_unique = models.Constraint(
        'unique(team_id, partner_id)',
        "Each partner can only be related to a given team once.",
    )

    # Fields an organization-sourced row takes from its organization line;
    # editing them on the team row is refused (the nightly reconcile would
    # silently revert it anyway) unless the org sync itself is writing.
    _ORG_LOCKED_FIELDS = ("role", "partner_id", "team_id", "silent_notifications")

    def _is_org_sync(self):
        return bool(self.env.context.get("org_staff_sync"))

    def _check_org_locked(self, vals=None, unlinking=False):
        """Task 1415: organization-sourced rows are managed at the organization.

        Raises when a backend user edits a locked field or deletes such a row
        outside the reconciler; the org line's override / exclusion is the way
        to change a single team. Bypassed by the ``org_staff_sync`` context
        (reconciler, promotion wizard, archive purge)."""
        if self._is_org_sync():
            return
        if not unlinking and not (vals and set(vals) & set(self._ORG_LOCKED_FIELDS)):
            return
        locked = self.filtered(lambda s: s.source == "org")
        if locked:
            raise UserError(
                _(
                    "%(names)s: this staff member comes from the organization "
                    "%(org)s. Manage it at the organization (override the role "
                    "or exclude this team on the organization staff line)."
                )
                % {
                    "names": ", ".join(locked.mapped("display_name")),
                    "org": ", ".join(
                        locked.mapped("org_staff_line_id.organization_id.display_name")
                    ) or "-",
                }
            )
        # Task 1416: temporary rows are owned by their grant (the hourly
        # reconcile would recreate a deleted row while the grant is active).
        temp = self.filtered(lambda s: s.source == "temp")
        if temp:
            raise UserError(
                _(
                    "%(names)s: this staff member holds a temporary access "
                    "(grant %(grants)s). Manage it on the grant: revoke it or "
                    "change its dates."
                )
                % {
                    "names": ", ".join(temp.mapped("display_name")),
                    "grants": ", ".join(
                        "#%s" % g.id for g in temp.mapped("grant_id")
                    ) or "-",
                }
            )

    @api.depends(
        "source", "grant_id.date_end",
        "temporary_event_ids.name", "temporary_event_ids.date_end",
        "temporary_event_ids.therapist_end",
    )
    def _compute_temp_access_label(self):
        """Task 1416: the badge shown in the « Temporary staff » sections."""
        for rec in self:
            label = False
            if rec.source == "temp" and rec.grant_id:
                label = _("Temporary · until %s") % format_datetime(
                    self.env, rec.grant_id.date_end, dt_format="short"
                )
            elif rec.source == "event":
                events = rec.temporary_event_ids.sudo()
                ends = [e.therapist_end or e.date_end for e in events]
                ends = [e for e in ends if e]
                names = events.mapped("name")
                shown = ", ".join(names[:2]) + (
                    " +%d" % (len(names) - 2) if len(names) > 2 else ""
                )
                if ends:
                    label = _("Event coverage · %(event)s · until %(end)s") % {
                        "event": shown or "-",
                        "end": format_datetime(self.env, max(ends), dt_format="short"),
                    }
                else:
                    label = _("Event coverage · %s") % (shown or "-")
            rec.temp_access_label = label

    def action_open_grant(self):
        """Open the temporary access grant this row is materialized from."""
        self.ensure_one()
        grant = self.grant_id
        if not grant:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": "sports.staff.grant",
            "res_id": grant.id,
            "view_mode": "form",
            "target": "current",
        }

    @api.model
    def _reconcile_timed_rows(self, now=None):
        """Task 1416: the ONE hourly job for every timed staff row.

        1. temporary access grants (``source = temp``): open the windows that
           began, close the ones that ended / were revoked, update the grant
           states — ``sports.staff.grant._reconcile_all``;
        2. event coverage (``source = event``, task 539): re-sync every event
           whose access window [start − lead, end] touches now (± 1 day) plus
           every event still linked to a coverage row, so rows appear at
           ``start − lead`` and disappear after the end / on cancel.

        Grants first, then events: a temp row handed back to an open event
        (precedence temp > event) is re-evaluated by the event pass in the
        same run. ``now`` is for tests. Returns the counts it logs."""
        now = now or fields.Datetime.now()
        counts = self.env["sports.staff.grant"]._reconcile_all(now)

        Event = self.env["sports.event"].sudo().with_context(active_test=False)
        Staff = self.env["sports.team.staff"].sudo().with_context(active_test=False)
        lead = Event._event_coverage_lead_hours()
        horizon = now + timedelta(hours=lead, days=1)
        floor = now - timedelta(days=1)
        window_events = Event.search([
            ("state", "!=", "cancelled"),
            "|", ("therapist_start", "<=", horizon),
            "&", ("therapist_start", "=", False), ("date_start", "<=", horizon),
            "|", ("therapist_end", ">=", floor),
            "&", ("therapist_end", "=", False), ("date_end", ">=", floor),
        ])
        linked_events = Staff.search([("source", "=", "event")]).temporary_event_ids
        events = window_events | linked_events
        before = set(Staff.search([("source", "=", "event")]).ids)
        if events:
            events._sync_event_auto_staff(now)
        after = set(Staff.search([("source", "=", "event")]).ids)
        counts.update({
            "events": len(events),
            "event_rows_created": len(after - before),
            "event_rows_removed": len(before - after),
            "event_rows": len(after),
        })
        _logger.info(
            "[SportsTeam] timed staff reconcile: grants=%(grants)s activated=%(activated)s "
            "expired=%(expired)s revoked=%(revoked)s temp rows +%(rows_created)s "
            "-%(rows_removed)s | events=%(events)s coverage rows +%(event_rows_created)s "
            "-%(event_rows_removed)s (now %(event_rows)s)",
            {k: counts.get(k, 0) for k in (
                "grants", "activated", "expired", "revoked", "rows_created",
                "rows_removed", "events", "event_rows_created",
                "event_rows_removed", "event_rows")},
        )
        return counts

    def action_open_org_staff_line(self):
        """Open the organization staff line this row is propagated from."""
        self.ensure_one()
        line = self.org_staff_line_id
        if not line:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": "sports.organization.staff",
            "res_id": line.id,
            "view_mode": "form",
            "target": "current",
        }

    def _is_follower_eligible(self):
        """Whether this staff member should be auto-subscribed as a follower
        of the team's patients/injuries.

        Eligible only while they still hold clinic access:
          - not flagged silent,
          - their contact is active, and
          - if the contact has any user account at all, at least one of those
            users is active. A user whose portal access was revoked (archived)
            must stop receiving notifications even though the contact may
            legitimately stay active; a pure contact that never had a user
            remains a valid follower.
        """
        self.ensure_one()
        if self.silent_notifications:
            return False
        partner = self.partner_id
        if not partner.active:
            return False
        all_users = partner.with_context(active_test=False).user_ids
        if all_users and not all_users.filtered("active"):
            return False
        return True

    @api.constrains("role")
    def _constrain_role(self):
        teams = self.mapped("team_id")
        for team in teams:
            if len(team.staff_ids.filtered(lambda r: r.role == "head_coach")) > 1:
                raise ValidationError(_("A team can have only one head coach."))
            if len(team.staff_ids.filtered(lambda r: r.role == "head_therapist")) > 1:
                raise ValidationError(_("A team can have only one head therapist."))

    @api.onchange("mobile", "partner_id")
    def _onchange_mobile_validation(self):
        if self.mobile:
            self.mobile = self._phone_format(self.mobile, force_format="INTERNATIONAL")

    def _phone_format(self, number, force_format="INTERNATIONAL"):
        country = self.partner_id.country_id or self.env.company.country_id
        if not country or not number:
            return number
        return phone_validation.phone_format(
            number,
            country.code if country else None,
            country.phone_code if country else None,
            force_format=force_format,
            raise_exception=False,
        )

    @api.depends("user_ids", "user_ids.group_ids")
    def _compute_has_portal_access(self):
        for rec in self:
            # Check if the partner has any active users with portal or internal access
            # Use direct group membership check instead of has_group() to avoid security violations
            portal_group = self.env.ref('base.group_portal')
            user_group = self.env.ref('base.group_user')
            rec.has_portal_access = (
                bool(rec.user_ids.filtered(lambda r: portal_group in r.group_ids))
                or bool(rec.user_ids.filtered(lambda r: user_group in r.group_ids))
            )

    def action_revoke_portal_access(self):
        """Public method to revoke portal access with proper permission checks."""
        # Check permissions - only admins and system users can revoke portal access
        if not (self.env.user.has_group('bemade_sports_clinic.group_sports_clinic_admin') or 
                self.env.user.has_group('base.group_system')):
            raise AccessError(_("You don't have permission to revoke portal access"))
        
        # Call the private implementation
        return self._action_revoke_portal_access()
    
    def _action_revoke_portal_access(self):
        """Private method containing the actual sudo operations for revoking portal access."""
        group_public = self.env.ref("base.group_public")

        # Archiving the user triggers the staff purge, which DELETES this
        # staff row (dev-review 2026-07-04) — capture the partner first and
        # never touch self afterwards.
        partner = self.partner_id
        # Deactivate the user and set to public user type (standard Odoo approach)
        if self.user_ids:
            self.user_ids.sudo().write(
                {
                    "group_ids": [(6, 0, [group_public.id])],  # Set to public user only
                    "active": False,
                }
            )

        # If there's an active signup invitation, cancel it. Archiving any
        # remaining users is idempotent, so no has_portal_access guard needed
        # (self may already be deleted here).
        if partner:
            Partner = self.env['res.partner'].sudo()
            # signup_valid comes from auth_signup, which may not be installed.
            if 'signup_valid' in Partner._fields:
                Partner.invalidate_model(['signup_valid'])
            users = self.env['res.users'].sudo().search([('partner_id', '=', partner.id)])
            users.write({'active': False})

    def action_grant_portal_access(self):
        wiz = self.env["portal.wizard"].create(
            {"partner_ids": [(4, self.partner_id.id)]}
        )
        return wiz._action_open_modal()

    def _staff_batch(self):
        """Task 1415: the organization reconciler creates / updates / deletes
        many rows in one pass and runs the follower recompute ONCE per touched
        team and the portal-group update ONCE per touched user at the end.
        While ``sports_staff_batch`` is set the per-row side effects below are
        skipped; the caller owns them (see
        ``sports.organization.staff._apply_staff_side_effects``)."""
        return bool(self.env.context.get("sports_staff_batch"))

    @api.model_create_multi
    def create(self, vals_list):
        res = super().create(vals_list)
        # Task 1796: the team's staff channel follows its staff (batch too).
        self.env["portal.kit"]._sc_chat_sync_teams(res.team_id)
        if self._staff_batch():
            return res

        # Review fixes 2026-10-24: an event-coverage row (auto-created from
        # an event assignment) never changes portal groups — it used to
        # grant the portal TP group to whoever was put on an event.
        granting = res.filtered(lambda s: s.source != 'event')

        # Update all portal group memberships for new records
        granting._update_all_portal_groups()

        # Update group membership based on staff roles
        affected_users = granting.mapped('user_ids')
        if affected_users:
            for user in affected_users.sudo():
                granting._update_all_portal_groups(user)
        
        # Handle follower recomputation
        res.team_id.mapped("patient_ids").recompute_followers()
        return res

    def unlink(self):
        self._check_org_locked(unlinking=True)
        # Task 1796: the team's staff channel follows its staff (batch too).
        chat_teams = self.team_id
        if self._staff_batch():
            res = super().unlink()
            self.env["portal.kit"]._sc_chat_sync_teams(chat_teams.exists())
            return res
        # Store affected partners and users before deletion. Review fixes
        # 2026-10-24: event-coverage rows grant no group, so removing one
        # changes none either.
        affected_partners = self.mapped('partner_id')
        affected_users = self.filtered(lambda s: s.source != 'event').mapped('user_ids')

        # Standard processing for follower recomputation
        patients = self.team_id.mapped("patient_ids")
        res = super().unlink()
        patients.recompute_followers()

        # Reassign or drop mail.activity records on the affected patients'
        # injuries that still point at ex-staff users — the activity rule
        # won't grant access to the ex-staff user anymore, so leaving the
        # activity assigned to them produces a 403 in the portal next time
        # they open their to-dos (/my/app/activities). Reassign to a current team therapist or
        # drop.
        if patients:
            patients.injury_ids.sudo()._cleanup_stale_mail_activities()

        # After deletion, update group memberships for all affected users
        # Use a new empty recordset to avoid using the deleted recordset
        empty_staff = self.env['sports.team.staff']
        if affected_users:
            for user in affected_users.sudo():
                # Use the comprehensive group update method for each affected user
                empty_staff._update_all_portal_groups(user)

        self.env["portal.kit"]._sc_chat_sync_teams(chat_teams.exists())
        return res

    def _has_therapist_role(self):
        """Check if the staff member has a therapist role.
        
        Returns:
            bool: True if the staff member has a therapist role, False otherwise.
        """
        return self.role in {'head_therapist', 'therapist'}
    
    def _has_coach_role(self):
        """Check if the staff member has a coach role.
        
        Returns:
            bool: True if the staff member has a coach role, False otherwise.
        """
        return self.role in {'head_coach', 'coach'}
    
    def _get_treatment_professional_group(self):
        """Get the treatment professional security group.
        
        Returns:
            record: The treatment professional security group record.
        """
        return self.env.ref('bemade_sports_clinic.group_sports_clinic_treatment_professional')
    
    def _get_portal_coach_group(self):
        """Get the portal team coach security group.
        
        Returns:
            record: The portal team coach security group record.
        """
        return self.env.ref('bemade_sports_clinic.group_portal_team_coach')
    
    def _update_user_group_membership(self, user, should_have_access, treatment_prof_group):
        """Update group membership for a single user.
        
        Args:
            user (res.users): The user to update
            should_have_access (bool): Whether the user should have treatment professional access
            treatment_prof_group (res.groups): The treatment professional group
        """
        # Use direct group membership check instead of has_group() to avoid security violations
        has_access = treatment_prof_group in user.group_ids
        
        if should_have_access and not has_access:
            user.sudo().write({'group_ids': [(4, treatment_prof_group.id)]})
        elif not should_have_access and has_access:
            user.sudo().write({'group_ids': [(3, treatment_prof_group.id)]})
    
    def _get_staff_with_therapist_roles(self, partner_id):
        """Get all staff records with therapist roles for a partner.
        
        Args:
            partner_id (int): ID of the partner to check
            
        Returns:
            recordset: Staff records with therapist roles
        """
        # Review fixes 2026-10-24: event-coverage rows never count (they
        # grant no portal group).
        return self.env['sports.team.staff'].sudo().search([
            ('partner_id', '=', partner_id),
            ('role', 'in', ['head_therapist', 'therapist', 'doctor']),
            ('source', '!=', 'event'),
        ])
    
    def _get_staff_with_coach_roles(self, partner_id):
        """Get all staff records with coach roles for a partner.
        
        Args:
            partner_id (int): ID of the partner to check
            
        Returns:
            recordset: Staff records with coach roles
        """
        # Review fixes 2026-10-24: event-coverage rows never count (they
        # grant no portal group).
        return self.env['sports.team.staff'].sudo().search([
            ('partner_id', '=', partner_id),
            ('role', 'in', ['head_coach', 'coach']),
            ('source', '!=', 'event'),
        ])
    
    def update_all_treatment_professional_groups(self):
        """Manual method to update treatment professional group assignments for all staff.
        
        This can be called to refresh group assignments after role changes or system updates.
        Useful for fixing cases where staff members were added but not assigned to correct groups.
        
        Updated to use comprehensive group assignment that handles both therapist and coach roles.
        """
        all_staff = self.env['sports.team.staff'].search([])
        all_staff._update_all_portal_groups()
        return True
    
    def update_all_portal_groups(self):
        """Manual method to update all portal group assignments for all staff.
        
        This can be called to refresh group assignments after role changes or system updates.
        Useful for fixing cases where staff members were added but not assigned to correct groups.
        """
        all_staff = self.env['sports.team.staff'].search([])
        all_staff._update_all_portal_groups()
        return True
    
    def _update_all_portal_groups(self, specific_user=None):
        """Update all portal group assignments based on staff roles.
        
        This method ensures that users have the appropriate portal group memberships
        based on their roles. It handles both therapist and coach roles.
        
        Args:
            specific_user (res.users, optional): If provided, only update this specific user.
                                                Otherwise, update all users for the staff records.
        """
        # Skip if in module installation context to avoid demo data conflicts
        if self.env.context.get('module'):
            return
            
        treatment_prof_group = self._get_treatment_professional_group()
        portal_treatment_prof_group = self.env.ref('bemade_sports_clinic.group_portal_treatment_professional')
        portal_coach_group = self._get_portal_coach_group()
        portal_group = self.env.ref('base.group_portal')
        user_group = self.env.ref('base.group_user')
        
        if specific_user:
            # Process only the specific user
            has_therapist_role = bool(self._get_staff_with_therapist_roles(specific_user.partner_id.id))
            has_coach_role = bool(self._get_staff_with_coach_roles(specific_user.partner_id.id))

            # Log basic diagnostic info without relying on xml_id (not a real field)
            _logger.debug(
                "[SportsTeam] _update_all_portal_groups specific_user=%s partner_id=%s has_therapist_role=%s has_coach_role=%s group_ids=%s",
                specific_user.id,
                specific_user.partner_id.id,
                has_therapist_role,
                has_coach_role,
                specific_user.group_ids.ids,
            )
            
            # Handle internal users
            if user_group in specific_user.group_ids:
                # Internal users get treatment professional group for therapist roles
                if has_therapist_role and treatment_prof_group not in specific_user.group_ids:
                    specific_user.sudo().write({'group_ids': [(4, treatment_prof_group.id)]})
                    _logger.debug("[SportsTeam] Added internal treatment group to user %s", specific_user.id)
                elif not has_therapist_role and treatment_prof_group in specific_user.group_ids:
                    specific_user.sudo().write({'group_ids': [(3, treatment_prof_group.id)]})
                    _logger.debug("[SportsTeam] Removed internal treatment group from user %s", specific_user.id)
            # Handle portal users
            elif portal_group in specific_user.group_ids:
                # Portal users get appropriate portal groups
                if has_therapist_role and portal_treatment_prof_group not in specific_user.group_ids:
                    specific_user.sudo().write({'group_ids': [(4, portal_treatment_prof_group.id)]})
                    _logger.debug("[SportsTeam] Added portal treatment group to user %s", specific_user.id)
                elif not has_therapist_role and portal_treatment_prof_group in specific_user.group_ids:
                    specific_user.sudo().write({'group_ids': [(3, portal_treatment_prof_group.id)]})
                    _logger.debug("[SportsTeam] Removed portal treatment group from user %s", specific_user.id)

                if has_coach_role and portal_coach_group not in specific_user.group_ids:
                    specific_user.sudo().write({'group_ids': [(4, portal_coach_group.id)]})
                    _logger.debug("[SportsTeam] Added portal coach group to user %s", specific_user.id)
                elif not has_coach_role and portal_coach_group in specific_user.group_ids:
                    specific_user.sudo().write({'group_ids': [(3, portal_coach_group.id)]})
                    _logger.debug("[SportsTeam] Removed portal coach group from user %s", specific_user.id)
            return
        
        # Process staff members with users if no specific user provided
        for staff in self.filtered('user_ids'):
            has_therapist_role = bool(self._get_staff_with_therapist_roles(staff.partner_id.id))
            has_coach_role = bool(self._get_staff_with_coach_roles(staff.partner_id.id))
            
            for user in staff.user_ids:
                # Handle internal users
                if user_group in user.group_ids:
                    # Internal users get treatment professional group for therapist roles
                    if has_therapist_role and treatment_prof_group not in user.group_ids:
                        user.sudo().write({'group_ids': [(4, treatment_prof_group.id)]})
                    elif not has_therapist_role and treatment_prof_group in user.group_ids:
                        user.sudo().write({'group_ids': [(3, treatment_prof_group.id)]})
                # Handle portal users
                elif portal_group in user.group_ids:
                    # Portal users get appropriate portal groups
                    if has_therapist_role and portal_treatment_prof_group not in user.group_ids:
                        user.sudo().write({'group_ids': [(4, portal_treatment_prof_group.id)]})
                    elif not has_therapist_role and portal_treatment_prof_group in user.group_ids:
                        user.sudo().write({'group_ids': [(3, portal_treatment_prof_group.id)]})
                        
                    if has_coach_role and portal_coach_group not in user.group_ids:
                        user.sudo().write({'group_ids': [(4, portal_coach_group.id)]})
                    elif not has_coach_role and portal_coach_group in user.group_ids:
                        user.sudo().write({'group_ids': [(3, portal_coach_group.id)]})
    
    def _update_treatment_professional_group(self, specific_user=None):
        """Update treatment professional status based on staff role.
        
        This method ensures that users with therapist roles have the appropriate
        group memberships. It handles both internal and portal users appropriately.
        
        For internal users, this manages group membership directly.
        For portal users, it manages the portal treatment professional group.
        
        Args:
            specific_user (res.users, optional): If provided, only update this specific user.
                                                Otherwise, update all users for the staff records.
        """
        # Skip if in module installation context to avoid demo data conflicts
        if self.env.context.get('module'):
            return
            
        treatment_prof_group = self._get_treatment_professional_group()
        portal_treatment_prof_group = self.env.ref('bemade_sports_clinic.group_portal_treatment_professional')
        
        if specific_user:
            # Process only the specific user
            staff = self.filtered(lambda s: specific_user in s.user_ids)
            if not staff:
                # Check if the user has any therapist roles through their partner
                has_therapist_role = bool(self._get_staff_with_therapist_roles(specific_user.partner_id.id))
                users_to_process = specific_user
            else:
                # Check if this partner has any staff records with therapist roles
                has_therapist_role = bool(self._get_staff_with_therapist_roles(specific_user.partner_id.id))
                users_to_process = specific_user
            
            # Apply the appropriate group membership
            # Use direct group membership check instead of has_group() to avoid security violations
            portal_group = self.env.ref('base.group_portal')
            if portal_group not in users_to_process.group_ids:
                # Internal user
                if has_therapist_role and treatment_prof_group not in users_to_process.group_ids:
                    users_to_process.sudo().write({'group_ids': [(4, treatment_prof_group.id)]})
                elif not has_therapist_role and treatment_prof_group in users_to_process.group_ids:
                    users_to_process.sudo().write({'group_ids': [(3, treatment_prof_group.id)]})
            else:
                # Portal user
                if has_therapist_role and portal_treatment_prof_group not in users_to_process.group_ids:
                    users_to_process.sudo().write({'group_ids': [(4, portal_treatment_prof_group.id)]})
                elif not has_therapist_role and portal_treatment_prof_group in users_to_process.group_ids:
                    users_to_process.sudo().write({'group_ids': [(3, portal_treatment_prof_group.id)]})
            return
        
        # Process staff members with users if no specific user provided
        for staff in self.filtered('user_ids'):
            # Check if this partner has any staff records with therapist roles
            has_therapist_role = bool(self._get_staff_with_therapist_roles(staff.partner_id.id))
            
            # Process each user linked to this partner
            portal_group = self.env.ref('base.group_portal')
            user_group = self.env.ref('base.group_user')
            for user in staff.user_ids:
                # Handle internal users
                if user_group in user.group_ids:
                    self._update_user_group_membership(user, has_therapist_role, treatment_prof_group)
                # Handle portal users
                elif portal_group in user.group_ids:
                    if has_therapist_role and portal_treatment_prof_group not in user.group_ids:
                        user.sudo().write({'group_ids': [(4, portal_treatment_prof_group.id)]})
                    elif not has_therapist_role and portal_treatment_prof_group in user.group_ids:
                        user.sudo().write({'group_ids': [(3, portal_treatment_prof_group.id)]})
    
    def write(self, vals):
        self._check_org_locked(vals)
        previous_patients = self.team_id.patient_ids if 'team_id' in vals else self.env['sports.patient']
        # Task 1796: the staff channels of the old and the new team.
        chat_teams = self.team_id if CHAT_FIELDS.intersection(vals) else self.env['sports.team']
        result = super().write(vals)
        if chat_teams:
            self.env["portal.kit"]._sc_chat_sync_teams(chat_teams | self.team_id)
        if self._staff_batch():
            return result

        # Review fixes 2026-10-24: a row adopted out of event coverage
        # (``source`` changed) starts / stops counting for the groups.
        if 'role' in vals or 'team_id' in vals or 'source' in vals:
            self._update_all_portal_groups()

        if 'team_id' in vals or 'silent_notifications' in vals or 'role' in vals:
            affected_patients = self.team_id.patient_ids | previous_patients
            affected_patients.recompute_followers()
            # If team_id moved a staff member to a different team, the
            # patients on the *previous* team may have stale injury
            # activities to clean up. (silent_notifications and role
            # changes don't affect access to the patient itself.)
            if 'team_id' in vals and previous_patients:
                previous_patients.injury_ids.sudo()._cleanup_stale_mail_activities()

        return result
