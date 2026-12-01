import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    """Recompute supplier_codes: it now includes template-level vendor lines."""
    env = api.Environment(cr, SUPERUSER_ID, {"active_test": False})
    products = env["product.product"].search([])
    _logger.info("Recomputing supplier_codes on %s product variants", len(products))
    env.add_to_compute(products._fields["supplier_codes"], products)
    products.flush_model(["supplier_codes"])
