# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1231: player and parent accounts — the therapist's side and the
claim after a consent link.

* Player page › « Infos » › « Accès au portail » (therapists of the
  player's teams, key ``patient.family_portal``): who may hold an account
  today (the athlete 14 and over; a mother / father contact while the age
  rule lets a parent see the player), with « Inviter par courriel » /
  « Copier le lien d'inscription » and « Révoquer ». The sign-up link is
  Odoo's (``auth_signup``); a copied link is shown once.
* ``/consent/account?claim=<token>`` (public, the #1836 hook behind
  ``bemade_sports_clinic.consent_account_claim``): « Créer mon compte »
  after a personal consent link — the athlete's date of birth, an e-mail
  and a password; single use, bound to the link's player and holder.
"""
import logging

from odoo import fields, http
from odoo.exceptions import AccessError, MissingError, UserError, ValidationError
from odoo.http import request

from .clinic_kiosk import ClinicKiosk, KioskRateLimiter
from .consent_links_portal import ConsentLinksPortal
from .consent_public import ConsentPublic

_logger = logging.getLogger(__name__)

SESSION_INVITE_SHOW = 'sc_family_invite_show'
claim_limiter = KioskRateLimiter(max_attempts=10, window=600, lockout=900)


class FamilyInvitePortal(ConsentLinksPortal):

    def _sc_family_portal_allowed(self, values):
        env = request.env
        return bool(values.get('is_treatment_prof') or self._is_clinic_admin()) and env['portal.kit'].pk_can(
            'patient.family_portal', env.user._sc_app_roles(), is_system=env.user.has_group('base.group_system'))

    def _sc_player_values(self, player, values, kw):
        result = super()._sc_player_values(player, values, kw)
        if self._sc_family_portal_allowed(values):
            result['sc_family_portal'] = self._sc_family_portal_values(player)
        return result

    def _sc_family_portal_values(self, player):
        env = request.env
        rows = []
        for row in player.sudo()._sc_family_candidates():
            user = row['user']
            active = bool(user and user.active and user.has_group(
                'bemade_sports_clinic.group_portal_player' if row['kind'] == 'player'
                else 'bemade_sports_clinic.group_portal_parent'))
            state = 'none'
            if active:
                state = 'active' if user.login_date else 'invited'
            rows.append({
                'key': row['key'],
                'kind': row['kind'],
                'kind_label': env._("Athlete") if row['kind'] == 'player' else env._("Parent"),
                'name': row['name'],
                'has_email': bool(row['email']),
                'allowed': row['allowed'],
                'state': state,
                'state_label': {'none': env._("No account"), 'invited': env._("Invited"),
                                'active': env._("Account active")}[state],
                'user_id': user.id if active else False,
            })
        return {
            'rows': rows,
            'invite_url': '/my/player/%s/portal/invite' % player.id,
            'revoke_url': '/my/player/%s/portal/revoke' % player.id,
        }

    def _sc_family_portal_player(self, player_id):
        if not (self._is_treatment_professional() or self._is_clinic_admin()):
            raise AccessError(request.env._("Only therapists give portal access."))
        return self._check_access_to_patient(player_id)

    @http.route(['/my/player/<int:player_id>/portal/invite'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_family_invite(self, player_id, **post):
        env = request.env
        try:
            player = self._sc_family_portal_player(player_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        channel = post.get('channel')
        try:
            with env.cr.savepoint():
                user, url = env['sc.family.portal']._sc_invite(player, post.get('key') or '', channel, env.user)
        except (ValidationError, UserError) as error:
            return self._sc_consent_back(player, self._sc_error_text(error), 'danger')
        if channel == 'email':
            return self._sc_consent_back(player, env._("Invitation sent to %(name)s.", name=user.partner_id.name))
        request.session[SESSION_INVITE_SHOW] = {'player': player.id, 'url': url, 'name': user.partner_id.name}
        return request.redirect('/my/player/%s/portal/link' % player.id)

    @http.route(['/my/player/<int:player_id>/portal/link'], type='http', auth='user',
                website=True, methods=['GET'], multilang=False, sitemap=False)
    def sc_family_invite_link(self, player_id, **kw):
        """The copied sign-up link, shown ONCE."""
        try:
            player = self._sc_family_portal_player(player_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        shown = request.session.pop(SESSION_INVITE_SHOW, None) or {}
        ok = shown.get('player') == player.id
        return self._sc_render('bemade_sports_clinic.sc_family_invite_link', {
            'player': player, 'patient': player,
            'invite_url': shown.get('url') if ok else False,
            'recipient': shown.get('name') if ok else '',
            'back_url': self._sc_consent_tab_url(player),
            'page_name': 'my_player_consent',
        })

    @http.route(['/my/player/<int:player_id>/portal/revoke'], type='http', auth='user',
                website=True, methods=['POST'], multilang=False, sitemap=False)
    def sc_family_revoke(self, player_id, **post):
        env = request.env
        try:
            player = self._sc_family_portal_player(player_id)
        except MissingError:
            raise request.not_found()
        except AccessError:
            return self._sc_refused()
        user = env['res.users'].sudo().browse(self._int_or_none(post.get('user_id')) or 0).exists()
        if not user or user not in player.sudo()._sc_family_users():
            return self._sc_consent_back(player, env._("This account is not linked to this player."), 'danger')
        try:
            with env.cr.savepoint():
                env['sc.family.portal']._sc_revoke(player, user, env.user)
        except (ValidationError, UserError) as error:
            return self._sc_consent_back(player, self._sc_error_text(error), 'danger')
        return self._sc_consent_back(player, env._("Portal access revoked."))


class FamilyClaimPublic(ConsentPublic):

    def _sc_claim_page(self, token, kw, error=False, status=200):
        return self._render('bemade_sports_clinic.consent_public_account', {
            'action': '/consent/account', 'claim': token, 'error': error,
            'email': (kw.get('email') or '').strip(), 'lang_en': kw.get('lang') == 'en',
        }, status=status)

    @staticmethod
    def _sc_claim_link(token):
        Link = request.env['sports.consent.link']
        if not Link._sc_account_claim_enabled() or not token or len(token) > 128:
            return Link.browse()
        return Link._sc_claim_check(token)

    @http.route(['/consent/account'], type='http', auth='public', website=True, sitemap=False,
                methods=['GET'], multilang=False)
    def sc_family_claim(self, claim=None, **kw):
        ClinicKiosk._force_lang(kw)
        if not self._sc_claim_link(claim):
            return self._invalid(kw)
        return self._sc_claim_page(claim, kw)

    @http.route(['/consent/account'], type='http', auth='public', website=True, sitemap=False,
                methods=['POST'], multilang=False)
    def sc_family_claim_submit(self, claim=None, **post):
        ClinicKiosk._force_lang(post)
        if not self._sc_claim_link(claim):
            return self._invalid(post)
        ip_key = claim_limiter.key_for(self._ip())
        if claim_limiter.is_locked(ip_key):
            return self._invalid(post)
        if (post.get('password') or '') != (post.get('confirm_password') or ''):
            return self._sc_claim_page(claim, post, 'password_match', status=400)
        dob = self._parse_dob(post.get('date_of_birth'))
        Family = request.env['sc.family.portal'].sudo()
        if not Family._sc_claim_check_dob(claim, dob):
            claim_limiter.record_failure(ip_key)
            if not self._sc_claim_link(claim):
                return self._invalid(post)
            return self._sc_claim_page(claim, post, 'dob', status=400)
        try:
            with request.env.cr.savepoint():
                user = Family._sc_claim(claim, post.get('email'), post.get('password'))
        except ValidationError as error:
            return self._sc_claim_page(claim, post, str(error.args[0] if error.args else error), status=400)
        except UserError:
            return self._invalid(post)
        _logger.info("family claim: account %s created", user.id)
        return request.redirect('/web/login', code=303)
