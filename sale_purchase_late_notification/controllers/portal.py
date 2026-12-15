from odoo import http
from odoo.http import request

from odoo.addons.purchase.controllers.portal import CustomerPortal


class PurchasePortal(CustomerPortal):
    @http.route()
    def portal_my_purchase_order_update_dates(
        self, order_id=None, access_token=None, **kw
    ):
        """Let vendors who aren't logged in update the dates.

        The portal's date picker sends the access token in the query string, which a
        JSON route doesn't read as a parameter. Without it, the dates of a vendor with
        no portal login are silently dropped.
        """
        return super().portal_my_purchase_order_update_dates(
            order_id=order_id,
            access_token=access_token or request.httprequest.args.get("access_token"),
            **kw,
        )
