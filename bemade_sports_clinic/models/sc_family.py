# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1231: player and parent accounts (the « family » of a player) in
the client app (``models/sc_client_app.py``).

Identity
--------
* A **player** account is the user of the player's own partner
  (``sports.patient.partner_id.user_ids``), in ``group_portal_player``.
* A **parent** account is the user of the partner linked to one of the
  player's contacts (``sports.patient.contact.partner_id``); one parent
  partner may be linked to the contacts of several players (siblings). The
  user is in ``group_portal_parent``.

Parent visibility (#1821 age rule), stored on the contact
(``sc_parent_access``) because record rules and caches cannot do date
arithmetic:

* under 14: the parent sees and acts;
* 14 to 17: the parent sees only while the athlete's ``parents`` consent is
  given (``sports.patient.consent_ok('parents')``);
* 18 and over, no date of birth, an archived player: nothing.

It is recomputed by a daily cron (birthdays), at once when a consent or a
withdrawal is recorded, and when the date of birth changes.

Least privilege
---------------
A family account gets NO ORM access to the clinic's models: a user whose
groups are a family group and no staff group (and no back-end group) loses
every ``sports.*`` model from ``ir.model.access`` (``_get_allowed_models``),
so JSON-RPC answers ``AccessError`` on any of them, whatever the portal
ACLs say. The family pages read through sudo after an identity check,
from an explicit per-page allowlist (``controllers/app_family.py``).
"""
import logging

from odoo import Command, api, fields, models, tools
from odoo.exceptions import UserError, ValidationError

from .consent import PARENTS, sc_age_on
from .patient_contact import PARENT_CONTACT_TYPES  # mother, father, guardian (never « other »)

_logger = logging.getLogger(__name__)

PLAYER_GROUP = 'bemade_sports_clinic.group_portal_player'
PARENT_GROUP = 'bemade_sports_clinic.group_portal_parent'
FAMILY_GROUPS = (PLAYER_GROUP, PARENT_GROUP)
# Under this age the parent sees and acts; from it to ADULT_AGE, only with
# the athlete's « parents » consent; from ADULT_AGE, never.
PARENT_FULL_AGE = 14
ADULT_AGE = 18
# The athlete may hold an account from this age.
PLAYER_ACCOUNT_AGE = 14
# A family account never reads these models through the ORM.
FAMILY_DENIED_PREFIXES = ('sports.',)
# The groups that make a user staff (a staff member who is also a parent
# keeps the staff ACLs).
STAFF_GROUP_XMLIDS = (
    'base.group_user',
    'bemade_sports_clinic.group_portal_team_coach',
    'bemade_sports_clinic.group_portal_treatment_professional',
    'bemade_sports_clinic.group_sports_clinic_treatment_professional',
    'bemade_sports_clinic.group_sports_clinic_admin',
)
# Claim (« Create my account » after a personal consent link): date of
# birth tries before the claim is spent.
CLAIM_DOB_MAX_FAILURES = 3


def sc_parent_access_on(date_of_birth, on_date, parents_given):
    """The #1821 rule: may a parent see the player at ``on_date``?"""
    age = sc_age_on(date_of_birth, on_date)
    if age is None or age >= ADULT_AGE:
        return False
    if age < PARENT_FULL_AGE:
        return True
    return bool(parents_given)


class SportsPatientContact(models.Model):
    _inherit = 'sports.patient.contact'

    partner_id = fields.Many2one(
        'res.partner', string='Portal account', ondelete='set null', index=True, copy=False,
        groups='bemade_sports_clinic.group_sports_clinic_user,'
               'bemade_sports_clinic.group_portal_treatment_professional',
        help="Task 1231: the partner of this contact's portal account (a parent). One parent "
             "partner may be linked to the contacts of several players.")
    sc_parent_access = fields.Boolean(
        string='Parent sees the player', copy=False, readonly=True,
        help="Task 1231: the #1821 age rule, recomputed daily and when a consent changes: under "
             "14 yes; 14 to 17 only with the athlete's consent to inform the parents; 18 and over "
             "no.")

    def _sc_refresh_parent_access(self, on_date=None):
        """Recompute ``sc_parent_access`` of ``self`` (sudo). Returns the
        contacts whose value changed."""
        contacts = self.sudo().with_context(active_test=False).filtered('id')
        if not contacts:
            return contacts
        on_date = on_date or fields.Date.context_today(self)
        patients = contacts.patient_id
        teens = patients.filtered(
            lambda p: p.active and p.date_of_birth
            and PARENT_FULL_AGE <= (sc_age_on(p.date_of_birth, on_date) or 0) < ADULT_AGE)
        parents_given = self.env['sports.patient'].sudo()._sc_consent_statuses(
            teens.ids, PARENTS, on_date) if teens else {}
        changed = self.browse()
        for contact in contacts:
            patient = contact.patient_id
            value = bool(
                patient and patient.active
                and contact.contact_type in PARENT_CONTACT_TYPES
                and sc_parent_access_on(patient.date_of_birth, on_date,
                                        parents_given.get(patient.id) == 'given'))
            if contact.sc_parent_access != value:
                contact.sc_parent_access = value
                changed |= contact
        if changed:
            self.env['res.users']._sc_family_access_changed(changed.partner_id)
        return changed

    @api.model_create_multi
    def create(self, vals_list):
        contacts = super().create(vals_list)
        contacts._sc_refresh_parent_access()
        return contacts

    def write(self, vals):
        result = super().write(vals)
        if 'contact_type' in vals:
            # Owner review 2026-12-19: only a mother / father / guardian
            # contact gives a parent access.
            self._sc_refresh_parent_access()
        return result

    @api.model
    def _cron_sc_family_access(self):
        """Daily: birthdays move a parent's access (14, 18)."""
        contacts = self.sudo().with_context(active_test=False).search([('patient_id', '!=', False)])
        changed = contacts._sc_refresh_parent_access()
        if changed:
            _logger.info("family access: %s contact(s) changed: ids %s", len(changed), changed.ids)
        return True


class SportsPatient(models.Model):
    _inherit = 'sports.patient'

    def write(self, vals):
        result = super().write(vals)
        if {'date_of_birth', 'active'} & set(vals):
            self.sudo().with_context(active_test=False).contact_ids._sc_refresh_parent_access()
        return result

    def _sc_availability_label(self):
        """« Available » (Match: Yes) / « Unavailable » (anything else):
        the family home's « My status » (moved here from #1816, whose coach
        view now shows the Match / Practice pills)."""
        self.ensure_one()
        if self.sudo().match_status == 'yes':
            return self.env._("Available to play")
        return self.env._("Unavailable to play")

    def _sc_family_users(self):
        """The active portal users of this player's family: the player's
        own account and the parent accounts of its contacts (sudo)."""
        self.ensure_one()
        patient = self.sudo()
        users = patient.partner_id.user_ids
        users |= patient.contact_ids.partner_id.user_ids
        return users.filtered(lambda u: u.active and u.share)

    def _sc_family_candidates(self, on_date=None):
        """``[{key, kind, name, email, contact, partner, user, allowed}]`` —
        who may hold a portal account for this player today: the athlete
        (14 and over), and the mother / father / guardian contacts while the age rule
        lets a parent see the player (sudo)."""
        self.ensure_one()
        patient = self.sudo()
        on_date = on_date or fields.Date.context_today(self)
        age = sc_age_on(patient.date_of_birth, on_date)
        rows = []
        player_user = patient.partner_id.user_ids.filtered(lambda u: u.share)[:1]
        rows.append({
            'key': 'athlete', 'kind': 'player', 'name': patient.name or '',
            'email': (patient.email or '').strip(), 'contact': self.env['sports.patient.contact'],
            'partner': patient.partner_id, 'user': player_user,
            'allowed': age is not None and age >= PLAYER_ACCOUNT_AGE,
        })
        for contact in patient.contact_ids.filtered(lambda c: c.contact_type in PARENT_CONTACT_TYPES):
            rows.append({
                'key': 'contact_%s' % contact.id, 'kind': 'parent', 'name': contact.name or '',
                'email': (contact.email or '').strip(), 'contact': contact,
                'partner': contact.partner_id,
                'user': contact.partner_id.user_ids.filtered(lambda u: u.share)[:1],
                'allowed': bool(contact.sc_parent_access),
            })
        return rows


class SportsConsentLink(models.Model):
    _inherit = 'sports.consent.link'

    claim_dob_failures = fields.Integer(string='Wrong dates of birth (account)', copy=False)


class SportsConsentRecord(models.Model):
    _inherit = 'sports.consent.record'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records.sudo().patient_id.contact_ids._sc_refresh_parent_access()
        return records


class SportsConsentWithdrawal(models.Model):
    _inherit = 'sports.consent.withdrawal'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records.sudo().patient_id.contact_ids._sc_refresh_parent_access()
        return records


class ResUsers(models.Model):
    _inherit = 'res.users'

    # ------------------------------------------------------------------
    # Who is family, and of whom
    # ------------------------------------------------------------------
    def _sc_is_family_only(self):
        """A family account (player / parent group) with no staff or
        back-end group: it never reads a clinic model through the ORM."""
        self.ensure_one()
        return self.env['ir.model.access']._sc_family_only_groups(set(self._get_group_ids()))

    def _sc_player_ids(self):
        """The player this user's account is (active players whose own
        partner is the user's), in ``group_portal_player``."""
        self.ensure_one()
        if not self.share or not self.has_group(PLAYER_GROUP):
            return self.env['sports.patient'].sudo()
        return self.env['sports.patient'].sudo().search([('partner_id', '=', self.partner_id.id)])

    def _sc_parent_player_ids(self):
        """The players this parent account may see today (the age /
        consent rule, ``sc_parent_access``), in ``group_portal_parent``."""
        self.ensure_one()
        if not self.share or not self.has_group(PARENT_GROUP):
            return self.env['sports.patient'].sudo()
        contacts = self.env['sports.patient.contact'].sudo().search([
            ('partner_id', '=', self.partner_id.id), ('sc_parent_access', '=', True)])
        return contacts.patient_id.filtered('active')

    def _sc_family_player_ids(self):
        """Every player this account sees: its own file and its children."""
        self.ensure_one()
        return (self._sc_player_ids() | self._sc_parent_player_ids()).sorted(
            lambda p: ((p.first_name or '').lower(), p.id))

    def _sc_family_relation(self, patient):
        """``'player'``, ``'parent'`` or False: how this account sees
        ``patient`` (re-checked on every request)."""
        self.ensure_one()
        if patient in self._sc_player_ids():
            return 'player'
        if patient in self._sc_parent_player_ids():
            return 'parent'
        return False

    def _sc_family_contact(self, patient):
        """The contact of ``patient`` this parent account is linked to."""
        self.ensure_one()
        return self.env['sports.patient.contact'].sudo().search([
            ('patient_id', '=', patient.id), ('partner_id', '=', self.partner_id.id)], limit=1)

    @api.model
    def _sc_family_access_changed(self, partners):
        """Hook: the parent access of ``partners`` changed (nothing to do:
        the pages and the chat read it at request time)."""
        return True

    # ------------------------------------------------------------------
    # Invitation, claim, revocation
    # ------------------------------------------------------------------
    @api.model
    def _sc_family_group_for(self, kind):
        return self.env.ref(PLAYER_GROUP if kind == 'player' else PARENT_GROUP)

    @api.model
    def _sc_family_account(self, partner, kind, email, password=None):
        """The portal account of ``partner`` in the family group of ``kind``
        (``'player'`` / ``'parent'``): created when missing (login =
        ``email``), otherwise the group is added. Refused for a back-end
        account, and for a staff account as a player (a staff account may be
        a parent: owner review 2026-12-19). Returns the user (sudo)."""
        Users = self.sudo().with_context(active_test=False, no_reset_password=True)
        email = (email or '').strip().lower()
        group = self._sc_family_group_for(kind)
        portal = self.env.ref('base.group_portal')
        user = partner.sudo().with_context(active_test=False).user_ids[:1]
        if not user and email:
            user = Users.search([('login', '=ilike', email)], limit=1)
            if user and user.partner_id != partner and kind == 'player':
                raise ValidationError(self.env._(
                    "This e-mail address is already used by another account."))
        if user:
            if not user.share:
                raise ValidationError(self.env._(
                    "This person has a back-office account: give access from the back office."))
            if kind == 'player' and self.env['ir.model.access']._sc_staff_groups(set(user._get_group_ids())):
                raise ValidationError(self.env._(
                    "This person already has a staff account in the app."))
            # Owner review 2026-12-19: a staff account (coach, therapist,
            # other staff) may also hold the parent role; it stays in the
            # staff app (« My family ») and keeps its staff access.
            vals = {'group_ids': [Command.link(group.id)]}
            if not user.active:
                vals['active'] = True
            if password:
                vals['password'] = password
            user.write(vals)
            return user
        if not email:
            raise ValidationError(self.env._("This person has no e-mail address."))
        # No 'name': it is the partner's (writing it on a player's partner is
        # refused, res_partner.py's guard).
        vals = {
            'login': email,
            'email': email,
            'partner_id': partner.id,
            'group_ids': [Command.set([portal.id, group.id])],
        }
        if password:
            vals['password'] = password
        return Users.create(vals)

    def _sc_family_signup_url(self):
        """A sign-up link (set a password, then the app's home)."""
        self.ensure_one()
        partner = self.sudo().partner_id
        partner.signup_prepare(signup_type='signup')
        return partner.with_context(signup_force_type_in_url='signup')._get_signup_url_for_action(
            url='/my/home')[partner.id]

    def _sc_family_revoke(self, kind, patient=None):
        """Remove the family role ``kind`` from this account. A parent
        keeps the role while still linked to another child (only the link
        to ``patient``'s contact is cut). An account left without any app
        role is archived."""
        self.ensure_one()
        user = self.sudo()
        if kind == 'parent':
            Contact = self.env['sports.patient.contact'].sudo()
            if patient:
                Contact.search([('patient_id', '=', patient.id),
                                ('partner_id', '=', user.partner_id.id)]).partner_id = False
            if Contact.search_count([('partner_id', '=', user.partner_id.id)]):
                return False
        group = self._sc_family_group_for(kind)
        user.write({'group_ids': [Command.unlink(group.id)]})
        access = self.env['ir.model.access']
        other = set(user._get_group_ids()) & access._sc_group_ids(FAMILY_GROUPS + STAFF_GROUP_XMLIDS)
        # A staff member through a staff row only (head coach, doctor…)
        # keeps the account too.
        staff_roles = set(user._sc_app_roles()) - {'player', 'parent', 'client'}
        if not other and not staff_roles:
            user.active = False
        return True


class SportsPatientFamily(models.AbstractModel):
    """Task 1231: the family invitations and claims (request-free)."""
    _name = 'sc.family.portal'
    _description = 'Sports clinic: player and parent accounts'

    @api.model
    def _sc_invite(self, patient, key, channel, by_user):
        """Invite the candidate ``key`` (``athlete`` / ``contact_<id>``) of
        ``patient`` (``_sc_family_candidates``) by ``channel`` (``email`` /
        ``copy``). Returns ``(user, signup url)``. Logged on the player's
        chatter (no e-mail address in the note)."""
        patient = patient.sudo()
        candidates = {row['key']: row for row in patient._sc_family_candidates()}
        row = candidates.get(key)
        if not row or not row['allowed']:
            raise ValidationError(self.env._("This person cannot get an account for this player."))
        if channel not in ('email', 'copy'):
            raise ValidationError(self.env._("Choose how to send the invitation."))
        email = row['email']
        if not email:
            raise ValidationError(self.env._("This person has no e-mail address."))
        if row['kind'] == 'player':
            partner = patient.partner_id
        else:
            contact = row['contact']
            partner = contact.partner_id or self._sc_parent_partner(contact)
            if contact.partner_id != partner:
                contact.partner_id = partner
        user = self.env['res.users']._sc_family_account(partner, row['kind'], email)
        url = user._sc_family_signup_url()
        if channel == 'email':
            self._sc_send_invite(user, url)
        patient.message_post(
            body=self.env._("Portal invitation (%(kind)s) for %(name)s by %(by)s (%(how)s).",
                            kind=self._sc_kind_label(row['kind']), name=row['name'],
                            by=by_user.name, how=self._sc_channel_label(channel)),
            message_type='comment', subtype_xmlid='mail.mt_note')
        _logger.info("family invitation: patient %s, user %s, %s", patient.id, user.id, channel)
        return user, url

    @api.model
    def _sc_kind_label(self, kind):
        return self.env._("player") if kind == 'player' else self.env._("parent")

    @api.model
    def _sc_channel_label(self, channel):
        return self.env._("e-mail") if channel == 'email' else self.env._("copied link")

    @api.model
    def _sc_parent_partner(self, contact):
        """The partner of a parent contact: the partner of the account
        already using its e-mail (a sibling's parent), else a new one."""
        email = (contact.email or '').strip().lower()
        Partner = self.env['res.partner'].sudo()
        if email:
            user = self.env['res.users'].sudo().with_context(active_test=False).search(
                [('login', '=ilike', email), ('share', '=', True)], limit=1)
            if user:
                return user.partner_id
            linked = self.env['sports.patient.contact'].sudo().search(
                [('partner_id', '!=', False), ('partner_id.email', '=ilike', email)], limit=1)
            if linked:
                return linked.partner_id
        return Partner.create({'name': contact.name or email, 'email': email or False,
                               'phone': contact.mobile or False})

    @api.model
    def _sc_send_invite(self, user, url):
        """A generic, bilingual e-mail: no clinical content, no image."""
        user = user.sudo()
        body = self.env['ir.qweb']._render('bemade_sports_clinic.family_invite_email', {
            'url': url, 'company': user.env.company, 'name': user.partner_id.name or '',
        })
        self.env['mail.mail'].sudo().create({
            'subject': 'Votre compte Le Fit Crew / Your Le Fit Crew account',
            'body_html': body,
            'email_to': user.partner_id.email or user.login,
            'email_from': user.env.company.email_formatted or self.env.user.email_formatted,
            'auto_delete': True,
        })

    @api.model
    def _sc_revoke(self, patient, user, by_user):
        """Revoke ``user``'s family access to ``patient``."""
        patient = patient.sudo()
        user = user.sudo()
        if user.partner_id == patient.partner_id:
            kind = 'player'
        elif user.partner_id in patient.contact_ids.partner_id:
            kind = 'parent'
        else:
            raise ValidationError(self.env._("This account is not linked to this player."))
        user._sc_family_revoke(kind, patient)
        patient.message_post(
            body=self.env._("Portal access (%(kind)s) of %(name)s revoked by %(by)s.",
                            kind=self._sc_kind_label(kind), name=user.partner_id.name or '',
                            by=by_user.name),
            message_type='comment', subtype_xmlid='mail.mt_note')
        return True

    # ------------------------------------------------------------------
    # Claim after a personal consent link (#1836 hook)
    # ------------------------------------------------------------------
    @api.model
    def _sc_claim_target(self, link):
        """``(kind, partner or contact)`` the claim of ``link`` creates an
        account for: the athlete (14 and over) or the parent contact the
        link was sent to (under 14)."""
        link = link.sudo()
        holder_type, _name = link._sc_claim_holder()
        if holder_type == 'athlete' and link.recipient_type == 'athlete':
            return 'player', link.patient_id
        if holder_type == 'parent_guardian' and link.contact_id:
            return 'parent', link.contact_id
        return False, False

    @api.model
    def _sc_claim_check_dob(self, token, dob):
        """The athlete's date of birth for the claim ``token``. Three
        misses spend the claim. Commits nothing itself; call it OUTSIDE a
        rolled-back savepoint so a miss is counted."""
        Link = self.env['sports.consent.link']
        link = Link._sc_claim_check(token).sudo()
        if not link:
            return False
        if dob and dob == link.patient_id.date_of_birth:
            return True
        failures = (link.claim_dob_failures or 0) + 1
        link.write({'claim_dob_failures': failures})
        if failures >= CLAIM_DOB_MAX_FAILURES:
            Link._sc_claim_consume(token)
        return False

    @api.model
    def _sc_claim(self, token, email, password):
        """Create the account bound to the claim ``token`` (its date of
        birth already checked: ``_sc_claim_check_dob``). Returns the user;
        raises UserError (link no longer valid) / ValidationError."""
        Link = self.env['sports.consent.link']
        link = Link._sc_claim_check(token)
        if not link:
            raise UserError(self.env._("This link is no longer valid."))
        link = link.sudo()
        kind, target = self._sc_claim_target(link)
        if not kind:
            raise UserError(self.env._("This link is no longer valid."))
        email = (email or '').strip().lower()
        if not email or '@' not in email:
            raise ValidationError(self.env._("Enter a valid e-mail address."))
        if not password or len(password) < 8:
            raise ValidationError(self.env._("The password must have at least 8 characters."))
        if kind == 'player':
            partner = target.partner_id
            if not partner.email:
                partner.email = email
        else:
            if not target.sc_parent_access:
                raise UserError(self.env._("This link is no longer valid."))
            if not target.email:
                target.email = email
            partner = target.partner_id or self._sc_parent_partner(target)
            target.partner_id = partner
        existing = self.env['res.users'].sudo().with_context(active_test=False).search(
            [('login', '=ilike', email)], limit=1)
        if existing and existing.partner_id != partner:
            raise ValidationError(self.env._(
                "An account already uses this e-mail address: sign in, or reset its password."))
        if partner.with_context(active_test=False).user_ids.filtered(lambda u: u.active and u.login_date):
            raise ValidationError(self.env._(
                "An account already exists for this person: sign in, or reset its password."))
        user = self.env['res.users']._sc_family_account(partner, kind, email, password=password)
        Link._sc_claim_consume(token)
        link.patient_id.message_post(
            body=self.env._("Portal account (%(kind)s) created by %(name)s after a consent link.",
                            kind=self._sc_kind_label(kind), name=partner.name or ''),
            message_type='comment', subtype_xmlid='mail.mt_note')
        return user


class IrModelAccess(models.Model):
    _inherit = 'ir.model.access'

    @api.model
    def _sc_group_ids(self, xmlids):
        ids = set()
        for xmlid in xmlids:
            gid = self.env['ir.model.data']._xmlid_to_res_id(xmlid, raise_if_not_found=False)
            if gid:
                ids.add(gid)
        return ids

    @api.model
    def _sc_staff_groups(self, group_ids):
        return group_ids & self._sc_group_ids(STAFF_GROUP_XMLIDS)

    @api.model
    def _sc_family_only_groups(self, group_ids):
        """Family group(s), and no staff / back-end group."""
        return bool(group_ids & self._sc_group_ids(FAMILY_GROUPS)) and not self._sc_staff_groups(group_ids)

    @tools.ormcache('self.env.uid', 'mode', cache='stable')
    def _get_allowed_models(self, mode='read'):
        allowed = super()._get_allowed_models(mode)
        if self._sc_family_only_groups(set(self.env.user._get_group_ids())):
            allowed = frozenset(m for m in allowed if not m.startswith(FAMILY_DENIED_PREFIXES))
        return allowed
