# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1836: the public consent pages (no account).

* ``/consent/t/<token>`` — the team link (QR code): the athlete's name and
  date of birth, the holder, the form, a signature. The answer is ALWAYS
  the same « Thank you » (POST-Redirect-GET, nothing echoed), whether or
  not a player matched.
* ``/consent/p/<token>`` — a personal link: the athlete's date of birth
  first (3 tries, then locked), then the same form with the holder
  prefilled. Single use.

Kiosk parity (controllers/clinic_kiosk.py, #1397 / #1433):
* no roster, no name, no « found / not found » before the identity is
  checked; one generic « link not valid » page for every refused link;
* every response ``Cache-Control: no-store`` + ``Pragma: no-cache`` +
  ``X-Robots-Tag: noindex``; CSRF on every POST; nothing in localStorage;
* rate limits per IP (and per token) on the submissions and the date-of-
  birth tries (in memory, per worker, like the kiosk);
* French first, ``?lang=en`` for one request; ``multilang=False`` (a link
  must never 303 to ``/<lang>/…``);
* log lines carry ids only (the models log).
"""
import base64
import binascii
import logging
import re

from dateutil.relativedelta import relativedelta

from odoo import fields, http
from odoo.exceptions import UserError, ValidationError
from odoo.http import request

from .clinic_kiosk import ClinicKiosk, KioskRateLimiter
from ..models.consent import sc_age_on, sc_holder_type_for

_logger = logging.getLogger(__name__)

MAX_SIGNATURE_BYTES = 2 * 1024 * 1024
_DATA_URL = re.compile(r'^data:image/png;base64,(?P<data>[A-Za-z0-9+/=\s]+)$')
_TOKEN = re.compile(r'^[A-Za-z0-9_\-]{16,128}$')
# Submissions per IP: 10 per 10 minutes (a family fills a few forms), then
# 15 minutes locked. Per team token: 60 per 10 minutes.
consent_submit_limiter = KioskRateLimiter(max_attempts=10, window=600, lockout=900)
consent_token_limiter = KioskRateLimiter(max_attempts=60, window=600, lockout=900)
# Date-of-birth tries per IP (a link itself locks after 3 misses).
consent_dob_limiter = KioskRateLimiter(max_attempts=10, window=600, lockout=900)
# The personal links whose date of birth this session checked.
SESSION_VERIFIED = 'sc_consent_links_ok'
SESSION_DONE = 'sc_consent_link_done'
SESSION_CLAIM = 'sc_consent_claim'
ERROR_FLAGS = ('incomplete', 'signature', 'holder', 'dob')
# The #1231 account page (defined by #1231).
CLAIM_URL = '/consent/account'


class ConsentPublic(http.Controller):

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _ip():
        return request.httprequest.remote_addr or ''

    @staticmethod
    def _lang_suffix(kw, sep='?'):
        return (sep + 'lang=en') if kw.get('lang') == 'en' else ''

    def _render(self, template, values, status=200):
        values = dict(values)
        values.setdefault('lang_en', False)
        values.setdefault('lang_toggle_url', False)
        response = request.render(template, values, status=status)
        return ClinicKiosk._no_store(response)

    def _invalid(self, kw):
        """ONE page for every refused link (unknown, expired, used, revoked,
        locked, disabled)."""
        return self._render('bemade_sports_clinic.sc_consent_public_invalid', {
            'lang_en': kw.get('lang') == 'en'}, status=404)

    @staticmethod
    def _decode_signature(value):
        match = _DATA_URL.match((value or '').strip())
        if not match:
            return None
        try:
            raw = base64.b64decode(match.group('data'), validate=False)
        except (binascii.Error, ValueError):
            return None
        if not raw.startswith(b'\x89PNG') or len(raw) > MAX_SIGNATURE_BYTES:
            return None
        return base64.b64encode(raw)

    @staticmethod
    def _parse_dob(value):
        try:
            dob = fields.Date.to_date((value or '').strip() or None)
        except ValueError:
            return None
        today = fields.Date.context_today(request.env['res.users'])
        if not dob or dob > today or dob < today - relativedelta(years=100):
            return None
        return dob

    def _form_values(self, version, kw, action):
        """The form's values (no player data)."""
        purposes = version.sudo().purpose_ids.filtered('active')
        return {
            'version': version.sudo(),
            'purposes': purposes,
            'action': action,
            'error': kw.get('error') if kw.get('error') in ERROR_FLAGS else False,
            'lang_en': kw.get('lang') == 'en',
            'holder_age': 14,
        }

    @staticmethod
    def _purposes_from_post(version, dob, post):
        """``{purpose_id: given}`` for the purposes asked at the typed age."""
        today = fields.Date.context_today(request.env['res.users'])
        age = sc_age_on(dob, today)
        return {
            purpose.id: bool(post.get('purpose_%s' % purpose.id))
            for purpose in version.sudo().purpose_ids
            if purpose.active and purpose._sc_applies_at(age)
        }

    # ------------------------------------------------------------------
    # Team link
    # ------------------------------------------------------------------
    @http.route(['/consent/t/<string:token>'], type='http', auth='public', website=True,
                sitemap=False, methods=['GET'], multilang=False)
    def sc_consent_team_page(self, token, **kw):
        ClinicKiosk._force_lang(kw)
        link = request.env['sports.consent.team.link']._sc_find(token) if _TOKEN.match(token) else None
        if not link:
            return self._invalid(kw)
        base = '/consent/t/%s' % token
        toggle = base if kw.get('lang') == 'en' else base + '?lang=en'
        if kw.get('done') in ('1', 'locked'):
            return self._render('bemade_sports_clinic.sc_consent_public_done', {
                'locked': kw.get('done') == 'locked', 'again_url': base + self._lang_suffix(kw),
                'claim_url': False, 'lang_en': kw.get('lang') == 'en', 'lang_toggle_url': toggle,
                'team_name': link.team_id.name,
            })
        version = request.env['sports.consent.form.version']._sc_current()
        if not version:
            return self._invalid(kw)
        values = self._form_values(version, kw, base)
        values.update({'mode': 'team', 'team_name': link.team_id.name, 'lang_toggle_url': toggle,
                       'holder_type': False, 'holder_name': '', 'holder_relationship': ''})
        return self._render('bemade_sports_clinic.sc_consent_public_form', values)

    @http.route(['/consent/t/<string:token>'], type='http', auth='public', website=True,
                sitemap=False, methods=['POST'], multilang=False)
    def sc_consent_team_submit(self, token, **post):
        ClinicKiosk._force_lang(post)
        base = '/consent/t/%s' % token
        lang = self._lang_suffix(post, '&')

        def back(flag):
            return request.redirect('%s?%s%s' % (base, flag, lang), code=303)

        link = request.env['sports.consent.team.link']._sc_find(token) if _TOKEN.match(token) else None
        if not link:
            return self._invalid(post)
        ip_key = consent_submit_limiter.key_for(self._ip())
        token_key = consent_token_limiter.key_for(token)
        if consent_submit_limiter.is_locked(ip_key) or consent_token_limiter.is_locked(token_key):
            _logger.info("consent team link %s: submission refused (rate limit)", link.id)
            return back('done=locked')
        # Every submission counts (matched or not: the answer must not differ).
        if consent_submit_limiter.record_failure(ip_key) | consent_token_limiter.record_failure(token_key):
            _logger.info("consent team link %s: locked (rate limit)", link.id)
            return back('done=locked')
        first, last = (post.get('first_name') or '').strip(), (post.get('last_name') or '').strip()
        dob = self._parse_dob(post.get('date_of_birth'))
        if not first or not last or not dob:
            return back('error=incomplete')
        signature = self._decode_signature(post.get('signature'))
        if not signature:
            return back('error=signature')
        today = fields.Date.context_today(link)
        holder_type = sc_holder_type_for(dob, today)
        holder_name = (post.get('holder_name') or '').strip()
        relationship = (post.get('holder_relationship') or '').strip()
        if holder_type == 'parent_guardian' and not (holder_name and relationship):
            return back('error=holder')
        version = request.env['sports.consent.form.version']._sc_current(today)
        try:
            with request.env.cr.savepoint():
                link._sc_submit({
                    'first_name': first, 'last_name': last, 'date_of_birth': dob,
                    'holder_name': holder_name if holder_type == 'parent_guardian' else '',
                    'holder_relationship': relationship if holder_type == 'parent_guardian' else '',
                    'purposes': self._purposes_from_post(version, dob, post),
                    'signature': signature, 'ip': self._ip(),
                })
        except (ValidationError, UserError):
            # The file disagrees (e.g. the holder for its date of birth):
            # the same answer, nothing recorded; logged with ids only.
            _logger.info("consent team link %s: submission refused by the consent rules", link.id)
        return back('done=1')

    # ------------------------------------------------------------------
    # Personal link
    # ------------------------------------------------------------------
    def _personal(self, token):
        if not _TOKEN.match(token or ''):
            return request.env['sports.consent.link'].browse()
        return request.env['sports.consent.link']._sc_find(token)

    @staticmethod
    def _verified(link):
        return link.id in (request.session.get(SESSION_VERIFIED) or [])

    @http.route(['/consent/p/<string:token>'], type='http', auth='public', website=True,
                sitemap=False, methods=['GET'], multilang=False)
    def sc_consent_link_page(self, token, **kw):
        ClinicKiosk._force_lang(kw)
        link = self._personal(token)
        base = '/consent/p/%s' % token
        toggle = base if kw.get('lang') == 'en' else base + '?lang=en'
        if link and kw.get('done') == '1' and request.session.get(SESSION_DONE) == link.id:
            claim = request.session.get(SESSION_CLAIM)
            return self._render('bemade_sports_clinic.sc_consent_public_done', {
                'locked': False, 'again_url': False, 'lang_en': kw.get('lang') == 'en',
                'lang_toggle_url': toggle, 'team_name': False,
                'claim_url': ('%s?claim=%s' % (CLAIM_URL, claim)) if claim else False,
            })
        if not link or not link._sc_usable():
            return self._invalid(kw)
        link._sc_log('open', self._ip())
        if not self._verified(link):
            return self._render('bemade_sports_clinic.sc_consent_public_check', {
                'action': base + '/verify', 'lang_en': kw.get('lang') == 'en',
                'lang_toggle_url': toggle, 'error': kw.get('error') == 'dob',
            })
        version = request.env['sports.consent.form.version']._sc_current()
        if not version:
            return self._invalid(kw)
        values = self._form_values(version, kw, base)
        holder = link._sc_form_values()
        values.update({'mode': 'personal', 'team_name': False, 'lang_toggle_url': toggle,
                       'holder_type': holder['holder_type'], 'holder_name': holder['holder_name'],
                       'holder_relationship': holder['holder_relationship']})
        age = holder['age']
        values['purposes'] = values['purposes'].filtered(lambda p: p._sc_applies_at(age))
        return self._render('bemade_sports_clinic.sc_consent_public_form', values)

    @http.route(['/consent/p/<string:token>/verify'], type='http', auth='public', website=True,
                sitemap=False, methods=['POST'], multilang=False)
    def sc_consent_link_verify(self, token, **post):
        ClinicKiosk._force_lang(post)
        link = self._personal(token)
        base = '/consent/p/%s' % token
        lang = self._lang_suffix(post, '&')
        if not link or not link._sc_usable():
            return self._invalid(post)
        ip_key = consent_dob_limiter.key_for(self._ip())
        if consent_dob_limiter.is_locked(ip_key):
            _logger.info("consent link %s: date-of-birth check refused (rate limit)", link.id)
            return request.redirect('%s?error=dob%s' % (base, lang), code=303)
        dob = self._parse_dob(post.get('date_of_birth'))
        if link._sc_check_dob(dob, self._ip()):
            verified = list(request.session.get(SESSION_VERIFIED) or [])
            request.session[SESSION_VERIFIED] = (verified + [link.id])[-10:]
            return request.redirect(base + self._lang_suffix(post), code=303)
        consent_dob_limiter.record_failure(ip_key)
        return request.redirect('%s?error=dob%s' % (base, lang), code=303)

    @http.route(['/consent/p/<string:token>'], type='http', auth='public', website=True,
                sitemap=False, methods=['POST'], multilang=False)
    def sc_consent_link_submit(self, token, **post):
        ClinicKiosk._force_lang(post)
        link = self._personal(token)
        base = '/consent/p/%s' % token
        lang = self._lang_suffix(post, '&')
        if not link or not link._sc_usable() or not self._verified(link):
            return self._invalid(post)
        ip_key = consent_submit_limiter.key_for(self._ip())
        if consent_submit_limiter.is_locked(ip_key) or consent_submit_limiter.record_failure(ip_key):
            return self._invalid(post)
        signature = self._decode_signature(post.get('signature'))
        if not signature:
            return request.redirect('%s?error=signature%s' % (base, lang), code=303)
        holder = link._sc_form_values()
        holder_name = (post.get('holder_name') or '').strip()
        relationship = (post.get('holder_relationship') or '').strip()
        if not holder_name or (holder['holder_type'] == 'parent_guardian' and not relationship):
            return request.redirect('%s?error=holder%s' % (base, lang), code=303)
        today = fields.Date.context_today(link)
        version = request.env['sports.consent.form.version']._sc_current(today)
        try:
            with request.env.cr.savepoint():
                link._sc_submit({
                    'holder_name': holder_name, 'holder_relationship': relationship,
                    'purposes': self._purposes_from_post(version, link.sudo().patient_id.date_of_birth, post),
                    'signature': signature,
                }, self._ip())
        except (ValidationError, UserError):
            _logger.info("consent link %s: submission refused by the consent rules", link.id)
            return self._invalid(post)
        request.session[SESSION_VERIFIED] = [
            lid for lid in (request.session.get(SESSION_VERIFIED) or []) if lid != link.id]
        request.session[SESSION_DONE] = link.id
        request.session[SESSION_CLAIM] = (
            link._sc_claim_issue() if link._sc_account_claim_enabled() else False)
        return request.redirect('%s?done=1%s' % (base, lang), code=303)
