"""Task 1806 — bodies fetched on open (the kit's « Lazy sheet bodies »,
``PortalKitApp._pk_sheet_body_response``): the heavy, rarely opened parts
of a page are no longer rendered with it.

* ``GET /my/player/<id>/medical/<family>/body`` (``family``: ``allergy`` /
  ``medical_alert``): the medical popup of a player CARD's pill (the page
  holds ONE shared sheet per family, sc_app_layout). Same access as the
  player page (``_check_access_to_patient``) and the page's sheets
  (``patient.medical_alerts``); a family the viewer gets no pill for (a coach
  and a grey level) answers 404.
* ``GET /my/injury/<id>/card/body``: the body of an injury card shown away
  from its player's page (the home's « Injuries to verify »), fetched on its
  first unfold. Same access as the card's page
  (``_check_access_to_injury``).

Both answer the body alone (no layout, ``Cache-Control: no-store``), 404 for
a record that does not exist, 403 for one outside the viewer's scope; a save
inside a body refreshes its fragments from the same URL.
"""
from odoo import http
from odoo.exceptions import AccessError, MissingError, UserError
from odoo.http import request

from ..models.patient_critical_item import LEVEL_FIELD
from .app_shell import AppShellPortal


class AppLazyBodiesPortal(AppShellPortal):

    def _sc_body_access(self, check, record_id):
        """``check(record_id)`` (the page's access helper), its refusals as
        the kit's body answers expect them (a UserError is a 403)."""
        try:
            return check(record_id)
        except MissingError:
            raise  # a UserError too: answered 404, not 403
        except UserError as exc:
            raise AccessError(str(exc)) from None

    @http.route('/my/player/<int:player_id>/medical/<string:family>/body', type='http', auth='user',
                methods=['GET'], website=True, multilang=False, sitemap=False)
    def sc_player_medical_body(self, player_id, family, **kw):
        def values():
            if family not in LEVEL_FIELD:
                raise MissingError(request.env._("Record not found."))
            env = request.env
            user = env.user
            if not env['portal.kit'].pk_can('patient.medical_alerts', user._sc_app_roles(),
                                            is_system=user.has_group('base.group_system')):
                raise AccessError(env._("You do not have access to this patient."))
            patient = self._sc_body_access(self._check_access_to_patient, player_id)
            tp = bool(self._is_treatment_professional())
            pill = next((p for p in patient._sc_medical_pills(tp=tp) if p['key'] == family), None)
            if not pill:
                raise MissingError(env._("Record not found."))
            # Not ``editable``: website's own render value overrides it.
            return {'patient': patient, 'pill': pill, 'scope': 'card', 'tp': tp, 'sc_med_editable': tp}
        return self._pk_sheet_body_response('bemade_sports_clinic.sc_medical_sheet_lazy_body', values)

    @http.route('/my/injury/<int:injury_id>/card/body', type='http', auth='user',
                methods=['GET'], website=True, multilang=False, sitemap=False)
    def sc_injury_card_body(self, injury_id, **kw):
        def values():
            injury = self._sc_body_access(self._check_access_to_injury, injury_id)
            is_tp = bool(self._is_treatment_professional())
            tp_view = self._sc_injury_tp_view(is_tp)
            # Review of #1806: a home card's body (?home=<widget scope>)
            # sends its upload / delete back home, the card open.
            scope = kw.get('home')
            list_url = self._sc_home_injury_list_url(scope)
            row = self._sc_injury_card_row(
                injury, '', is_tp, tp_view, documents=self._sc_injury_card_documents(injury),
                list_url=list_url,
                anchor_prefix=('%s-injury-' % scope) if list_url else 'injury-')
            return dict(self._sc_injury_card_options(), row=row, sc_is_tp_view=tp_view)
        return self._pk_sheet_body_response('bemade_sports_clinic.sc_injury_card_body', values)
