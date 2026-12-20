# Copyright 2026 Bemade Inc. (<https://www.bemade.org>)
# Author: Denis Durepos <denis@bemade.org>
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl-3.0.html).
"""Task 1795 — the Fit Crew client app (``SC_CLIENT_APP``,
``'fitcrew_client'``): the kit app of every portal user who holds no clinic
staff role.

Who
---
The role ``client`` (``SC_CLIENT_ROLE``) is the catch-all of the portal:
``res.users._sc_is_client`` gives it, from ``_pk_extra_roles``, to a share,
non-public user with none of the clinic's staff groups and no staff-row role.
Internal users never get it: a role-less internal user keeps the back end, and
« Pas d'accès » on the clinic's URLs. A user who is staff AND a client lands
in the staff app (``fitcrew``: its sequence is lower). There is no app
switcher.

Task 1231: the family roles ``player`` / ``parent`` (groups
``group_portal_player`` / ``group_portal_parent``, ``models/sc_family.py``)
are this app's. A family account is also a ``client`` (no staff role), so
it gets every client entry, plus the family ones (« Consentements »).

What
----
A small app with the Fit Crew brand (``sc_client_layout``, the same brand as
the staff app through ``sc_brand_layout``) and none of the clinic's staff
assumptions:

* « Accueil » (``/my/home``): the greeting, the next appointment, « Réserver »
  and the shortcuts (``controllers/app_client.py``, ``sc_client_home``);
* « Rendez-vous »: the client's own bookings (``bemade_sports_clinic_bookings``
  adds the entry and the page, it knows the appointment module);
* « Plus »: Mon compte, Sécurité, Paramètres, Installer l'application and Se
  déconnecter — the kit's pages.

The installable app is the SAME « Fit Crew » app as the staff one: same
manifest (``/my/app.webmanifest``), id and start URL (``/my/home``). The kit
answers ``/my/home`` with each person's own home.
"""
from odoo import api, models
from odoo.tools.translate import LazyTranslate

from odoo.addons.bemade_portal_kit.tools import pk_nav, pk_static_page

from .sc_app_nav import SC_APP, SC_CLIENT_APP, SC_CLIENT_ROLE
from .sc_app_roles import sc_chat_nav_enabled

_lt = LazyTranslate(__name__)

CLIENT = frozenset({SC_CLIENT_ROLE})
# Task 1231: the player and parent accounts.
FAMILY = frozenset({'player', 'parent'})
FAMILY_CONSENTS_URL = '/my/family/consents'
# Owner review 2026-12-19: « Ma famille » in the STAFF app, for a staff
# member who is also a parent (family roles only).
FAMILY_STAFF_HOME_URL = '/my/family'
RAIL_PLUS = ('rail', 'plus')
CLIENT_HOME_URL = '/my/home'
# Review round 2: sign out ends on the login page, in the app's look.
CLIENT_LOGOUT_URL = '/web/session/logout?redirect=/web/login'
# Placements (constants: babel's term extractor picks up stray string
# literals that follow an _lt() call in the same argument list).
TAB_RAIL = ('tab', 'rail')
PLUS_ONLY = ('plus',)
# Pages of the client app that are top level on purpose (logo, no back).
CLIENT_TOP_LEVEL = frozenset({'sc_client_home', 'pk_app_more', 'sc_family_consents'})


class SportsClinicClientApp(models.AbstractModel):
    _inherit = 'portal.kit'

    # -----------------------------------------------------------------------
    # The app and its role
    # -----------------------------------------------------------------------
    @api.model
    def _pk_apps(self):
        apps = dict(super()._pk_apps())
        app = dict(apps.get(SC_CLIENT_APP) or {})
        app.update({
            # After the staff app (10) and homeschool (20): a staff member who
            # is also a client gets the staff app.
            'sequence': 30,
            # The kit's pages (More, Settings, account, security, install)
            # are drawn on the client layout.
            'layout': 'bemade_sports_clinic.sc_client_layout',
            # /my/home (bemade_portal_kit_dashboard): the client home,
            # controllers/app_client.py.
            'home_render': '_sc_client_home_render',
            # Task 1796: the kit's chat (models/sc_app_chat.py).
            'chat': True,
            # The same installed app as the staff one (one icon): same id and
            # start URL; the manifest URL is the default one
            # (_pk_pwa_manifest_url below).
            'pwa': {
                'start_url': CLIENT_HOME_URL,
                'manifest_id': CLIENT_HOME_URL,
            },
        })
        apps[SC_CLIENT_APP] = app
        return apps

    @api.model
    def _pk_roles(self):
        roles = dict(super()._pk_roles())
        # Resolved from _pk_extra_roles (res.users._sc_is_client), not groups.
        roles[SC_CLIENT_ROLE] = {'groups': (), 'app': SC_CLIENT_APP}
        # Task 1231: the family roles (group-based, this app).
        roles['player'] = {'groups': ('bemade_sports_clinic.group_portal_player',), 'app': SC_CLIENT_APP}
        roles['parent'] = {'groups': ('bemade_sports_clinic.group_portal_parent',), 'app': SC_CLIENT_APP}
        return roles

    @api.model
    def _sc_is_client_app(self):
        """Is the current request served in the client app?"""
        return self._pk_current_app() == SC_CLIENT_APP

    # -----------------------------------------------------------------------
    # Navigation: « Accueil », « Rendez-vous » (the bookings addon), « Plus »
    # -----------------------------------------------------------------------
    @api.model
    def _pk_nav(self):
        return list(super()._pk_nav()) + [
            dict(entry, app=SC_CLIENT_APP) for entry in self._sc_client_nav()] + [
            # Owner review 2026-12-19: a staff member who is also a parent.
            pk_nav('family', _lt('My family'), 'players', FAMILY_STAFF_HOME_URL, FAMILY, 75, RAIL_PLUS,
                   app=SC_APP)]

    @api.model
    def _sc_client_nav(self):
        return [
            pk_nav('home', _lt('Home'), 'home', CLIENT_HOME_URL, CLIENT, 10, TAB_RAIL),
            # Task 1231: the player's / parent's consents.
            pk_nav('family_consents', _lt('Consents'), 'check', FAMILY_CONSENTS_URL, FAMILY, 15, TAB_RAIL),
            pk_nav('more', _lt('More'), 'more', '/my/app/more', CLIENT, 90, TAB_RAIL),
            # Task 1796 (owner UAT 2026-11-29): the kit chat's page, first of
            # « Plus », while the chat is on.
            pk_nav('conversations', _lt('Conversations'), 'pk_chat', '/my/app/conversations', CLIENT, 100,
                   PLUS_ONLY, requires=sc_chat_nav_enabled),
            # « Plus »: the kit's account pages, then install and sign out.
            pk_nav('account', _lt('My account'), 'account', '/my/account', CLIENT, 110, PLUS_ONLY,
                   subtitle=_lt('Your name, email and phone')),
            pk_nav('security', _lt('Security'), 'security', '/my/security', CLIENT, 120, PLUS_ONLY,
                   subtitle=_lt('Password and sign-in')),
            pk_nav('settings', _lt('Settings'), 'settings', '/my/app/settings', CLIENT, 130,
                   PLUS_ONLY, subtitle=_lt('Language and display')),
            pk_nav('install', _lt('Install the app'), 'install', '/my/app/install', CLIENT, 160,
                   PLUS_ONLY, subtitle=_lt('Add Le Fit Crew to your home screen')),
            pk_nav('logout', _lt('Sign out'), 'logout', CLIENT_LOGOUT_URL, CLIENT, 190, PLUS_ONLY),
        ]

    # -----------------------------------------------------------------------
    # Pages
    # -----------------------------------------------------------------------
    @api.model
    def _pk_pages(self):
        pages = [
            pk_static_page('sc_client_home', CLIENT_HOME_URL, _lt('Home'), app=SC_CLIENT_APP),
            # The dashboard's configure sheet has no widget to offer here; it
            # keeps a parent so its navigation resolves (nothing links to it).
            pk_static_page('pk_dash_configure', '/my/app/dashboard/configure',
                           _lt('Configure the dashboard'),
                           parent=lambda v: ('sc_client_home', {}), app=SC_CLIENT_APP),
            # Task 1231: the family pages.
            pk_static_page('sc_family_consents', FAMILY_CONSENTS_URL, _lt('Consents'), app=SC_CLIENT_APP),
            # Owner review 2026-12-19: the same pages in the staff app (a
            # staff member who is also a parent), under « Ma famille ».
            pk_static_page('sc_family_staff_home', FAMILY_STAFF_HOME_URL, _lt('My family'), app=SC_APP),
            pk_static_page('sc_family_consents', FAMILY_CONSENTS_URL, _lt('Consents'),
                           parent=lambda v: ('sc_family_staff_home', {}), app=SC_APP),
        ]
        return list(super()._pk_pages()) + pages

    # -----------------------------------------------------------------------
    # The installable app: the staff app's manifest (one app)
    # -----------------------------------------------------------------------
    @api.model
    def _pk_pwa_manifest_url(self, app=None):
        if self._pk_resolve_app(app) == SC_CLIENT_APP:
            return super()._pk_pwa_manifest_url(SC_APP)
        return super()._pk_pwa_manifest_url(app)
