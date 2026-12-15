# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1836: the remote consent channels in the app (therapists).

* ``/my/team/<id>/consent`` — the team's consent page: the team link (URL,
  QR code, poster, renew, disable), « Send the form » to every player to
  collect with an e-mail, and the « Consents to match » queue.
* ``/my/team/<id>/consent/poster`` — the printable poster (team name and QR
  code only).
* ``/my/player/<id>/consent/link`` — a personal link, by e-mail or copied
  (shown once at ``/my/player/<id>/consent/link/<link_id>``).
* ``/my/consent/link/<id>/revoke`` — revoke, or report as sent by mistake.
* ``/my/consent/submission/<id>/match`` / ``/reject`` — the queue.

Gate: a therapist staff on the team (or the player's team), or a clinic
admin. The models are read sudo after that check (no portal ACL on them).
"""
from odoo import fields, http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request

from odoo.addons.bemade_portal_kit.tools import pk_format_date

from .consent_portal import ConsentPortal

SESSION_LINK_SHOW = 'sc_consent_link_show'


class ConsentLinksPortal(ConsentPortal):

    # ------------------------------------------------------------------
    # Access
    # ------------------------------------------------------------------
    def _sc_consent_team(self, team_id):
        """The team, for a therapist staff on it or a clinic admin."""
        if not self._sc_consent_allowed():
            raise AccessError(request.env._("Only therapists record consents."))
        if self._is_clinic_admin():
            team = request.env['sports.team'].browse(self._sc_record_id(team_id))
            if not team.exists():
                raise MissingError(request.env._("Team not found"))
            return team
        return self._check_team_access(team_id, check_staff=True)

    def _sc_team_consent_url(self, team):
        return '/my/team/%s/consent' % team.id

    def _sc_flash_back(self, url, message, kind='success'):
        request.session['notification'] = {'type': kind, 'title': '', 'message': message, 'sticky': False}
        return request.redirect(url)

    @staticmethod
    def _sc_error_text(error):
        return str(error.args[0] if error.args else error)

    # ------------------------------------------------------------------
    # The player's consent card: personal links
    # ------------------------------------------------------------------
    def _sc_consent_values(self, player):
        result = super()._sc_consent_values(player)
        env = request.env
        Link = env['sports.consent.link']
        states = dict(Link._fields['state']._description_selection(env))
        channels = dict(Link._fields['channel']._description_selection(env))
        tones = {'active': 'green', 'used': 'ghost', 'expired': 'ghost', 'revoked': 'red', 'locked': 'red'}
        links = Link.sudo().search([('patient_id', '=', player.id)], limit=10)
        result['links'] = [{
            'id': link.id,
            'recipient': link.recipient_name or '',
            'channel': channels.get(link.channel, ''),
            'when': pk_format_date(env, link.create_date),
            'expires': pk_format_date(env, link.expires_at),
            'state': link.state,
            'state_label': (env._("Sent by mistake") if link.revoke_reason == 'misdirected'
                            else states.get(link.state, '')),
            'tone': tones.get(link.state, 'ghost'),
            'revoke_url': '/my/consent/link/%s/revoke' % link.id if not link.revoked_at else False,
        } for link in links]
        result['link_recipients'] = [
            {'key': key, 'label': label, 'email': email}
            for key, label, email in Link._sc_recipients(player)]
        result['link_url'] = '/my/player/%s/consent/link' % player.id
        result['link_days'] = Link._sc_expiry_days()
        return result

    @http.route(['/my/player/<int:player_id>/consent/link'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_consent_link_create(self, player_id, **post):
        env = request.env
        try:
            player = self._sc_consent_player(player_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        channel = post.get('channel')
        try:
            link, token = env['sports.consent.link']._sc_issue(
                player, post.get('recipient') or '', channel, env.user)
        except (ValidationError, UserError) as error:
            return self._sc_consent_back(player, self._sc_error_text(error), 'danger')
        if channel == 'email':
            return self._sc_consent_back(player, env._("Form sent to %(name)s.", name=link.recipient_name))
        request.session[SESSION_LINK_SHOW] = {'id': link.id, 'token': token}
        return request.redirect('/my/player/%s/consent/link/%s' % (player.id, link.id))

    @http.route(['/my/player/<int:player_id>/consent/link/<int:link_id>'], type='http', auth='user',
                website=True, methods=['GET'], multilang=False, sitemap=False)
    def sc_consent_link_show(self, player_id, link_id, **kw):
        """The copied link, shown ONCE (only its hash is kept)."""
        try:
            player = self._sc_consent_player(player_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        link = request.env['sports.consent.link'].sudo().browse(link_id).exists()
        if not link or link.patient_id != player.sudo():
            raise request.not_found()
        shown = request.session.pop(SESSION_LINK_SHOW, None) or {}
        url = link._sc_url(shown['token']) if shown.get('id') == link.id else False
        return self._sc_render('bemade_sports_clinic.sc_app_consent_link_created', {
            'player': player, 'patient': player, 'link_url': url,
            'recipient': link.recipient_name or '',
            'expires': pk_format_date(request.env, link.expires_at),
            'back_url': self._sc_consent_tab_url(player),
            'page_name': 'my_player_consent',
        })

    @http.route(['/my/consent/link/<int:link_id>/revoke'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_consent_link_revoke(self, link_id, **post):
        env = request.env
        link = env['sports.consent.link'].sudo().browse(link_id).exists()
        if not link:
            raise request.not_found()
        try:
            player = self._sc_consent_player(link.patient_id.id)
        except AccessError:
            return self._sc_refused()
        reason = 'misdirected' if post.get('reason') == 'misdirected' else 'revoked'
        link._sc_revoke(reason, env.user)
        message = (env._("Link revoked and reported as sent by mistake (privacy incident).")
                   if reason == 'misdirected' else env._("Link revoked."))
        return self._sc_consent_back(player, message)

    # ------------------------------------------------------------------
    # The team's consent page
    # ------------------------------------------------------------------
    @http.route(['/my/team/<int:team_id>/consent'], type='http', auth='user',
                website=True, methods=['GET'], multilang=False, sitemap=False)
    def sc_team_consent(self, team_id, **kw):
        env = request.env
        try:
            team = self._sc_consent_team(team_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        steam = team.sudo()
        link = env['sports.consent.team.link']._sc_current_for(steam)
        today = fields.Date.context_today(steam)
        submissions = env['sports.consent.submission'].sudo().search(
            [('team_id', '=', steam.id), ('state', '=', 'pending')])
        holder_labels = dict(env['sports.consent.submission']._fields['holder_type']._description_selection(env))
        players = steam.patient_ids.filtered('active').sorted(
            lambda p: (p.last_name or '', p.first_name or '', p.id))
        live = link and link.valid_until >= today
        return self._sc_render('bemade_sports_clinic.sc_app_team_consent', {
            'team': team,
            'link': link if live else False,
            'link_url': link._sc_url() if live else False,
            'link_qr': link._sc_qr_data_uri() if live else False,
            'link_valid_until': pk_format_date(env, link.valid_until) if live else '',
            'link_action_url': '/my/team/%s/consent/link' % steam.id,
            'poster_url': '/my/team/%s/consent/poster' % steam.id,
            'bulk_url': '/my/team/%s/consent/send' % steam.id,
            'bulk_count': len(steam._sc_consent_bulk_targets()),
            'to_collect': steam._sc_consent_to_collect_count(),
            'submissions': [{
                'id': sub.id,
                'name': '%s %s' % (sub.first_name, sub.last_name),
                'dob': pk_format_date(env, sub.date_of_birth),
                'holder': '%s%s' % (holder_labels.get(sub.holder_type, ''),
                                    (' · %s' % sub.holder_name) if sub.holder_name else ''),
                'relationship': sub.holder_relationship or '',
                'when': pk_format_date(env, sub.submitted_at),
                'given': ', '.join(sub.given_purpose_ids.mapped('name')),
                'match_url': '/my/consent/submission/%s/match' % sub.id,
                'reject_url': '/my/consent/submission/%s/reject' % sub.id,
            } for sub in submissions],
            'players': [(p.id, p._portal_list_name(), pk_format_date(env, p.date_of_birth)
                         if p.date_of_birth else '') for p in players],
            'back_url': '/my/team?team_id=%s&tab=players' % steam.id,
        })

    @http.route(['/my/team/<int:team_id>/consent/link'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_team_consent_link(self, team_id, **post):
        env = request.env
        try:
            team = self._sc_consent_team(team_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        Link = env['sports.consent.team.link']
        action = post.get('action')
        url = self._sc_team_consent_url(team)
        if action in ('create', 'rotate'):
            Link._sc_issue(team.sudo(), env.user)
            return self._sc_flash_back(url, env._("New team link created. The previous one no longer works.")
                                       if action == 'rotate' else env._("Team link created."))
        if action == 'disable':
            Link._sc_current_for(team.sudo())._sc_disable(env.user)
            return self._sc_flash_back(url, env._("Team link disabled."))
        return request.redirect(url)

    @http.route(['/my/team/<int:team_id>/consent/poster'], type='http', auth='user',
                website=True, methods=['GET'], multilang=False, sitemap=False)
    def sc_team_consent_poster(self, team_id, **kw):
        """The printable poster: the team's name and the QR code only."""
        try:
            team = self._sc_consent_team(team_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        link = request.env['sports.consent.team.link']._sc_current_for(team.sudo())
        if not link or link.valid_until < fields.Date.context_today(link):
            return request.redirect(self._sc_team_consent_url(team))
        return request.render('bemade_sports_clinic.sc_consent_team_poster', {
            'team_name': team.sudo().name,
            'link_url': link._sc_url(),
            'link_qr': link._sc_qr_data_uri(480),
            'valid_until': pk_format_date(request.env, link.valid_until),
        })

    @http.route(['/my/team/<int:team_id>/consent/send'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_team_consent_send(self, team_id, **post):
        env = request.env
        try:
            team = self._sc_consent_team(team_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        count = team.sudo()._sc_consent_bulk_send(env.user)
        return self._sc_flash_back(self._sc_team_consent_url(team),
                                   env._("Form sent to %(count)s player(s).", count=count))

    # ------------------------------------------------------------------
    # The matching queue
    # ------------------------------------------------------------------
    def _sc_submission(self, submission_id):
        sub = request.env['sports.consent.submission'].sudo().browse(submission_id).exists()
        if not sub:
            raise MissingError(request.env._("Form not found."))
        return sub, self._sc_consent_team(sub.team_id.id)

    @http.route(['/my/consent/submission/<int:submission_id>/match'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_consent_submission_match(self, submission_id, **post):
        env = request.env
        try:
            sub, team = self._sc_submission(submission_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        url = self._sc_team_consent_url(team)
        patient = env['sports.patient'].sudo().browse(self._int_or_none(post.get('player_id')) or 0).exists()
        if not patient:
            return self._sc_flash_back(url, env._("Choose a player of this team."), 'danger')
        try:
            with env.cr.savepoint():
                sub._sc_match(patient, env.user)
        except (ValidationError, UserError) as error:
            return self._sc_flash_back(url, self._sc_error_text(error), 'danger')
        return self._sc_flash_back(url, env._("Consent recorded for %(name)s.", name=patient._portal_list_name()))

    @http.route(['/my/consent/submission/<int:submission_id>/reject'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_consent_submission_reject(self, submission_id, **post):
        env = request.env
        try:
            sub, team = self._sc_submission(submission_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        url = self._sc_team_consent_url(team)
        try:
            sub._sc_reject(post.get('reason'), env.user)
        except UserError as error:
            return self._sc_flash_back(url, self._sc_error_text(error), 'danger')
        return self._sc_flash_back(url, env._("Form rejected."))
