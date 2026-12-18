# Copyright 2026 Bemade Inc.
# License LGPL-3.0 or later (http://www.gnu.org/licenses/lgpl).

UOM_XMLIDS = {
    "mm": "uom.product_uom_millimeter",
    "in": "uom.product_uom_inch",
    "ft": "uom.product_uom_foot",
    "m3": "uom.product_uom_cubic_meter",
    "ft3": "uom.product_uom_cubic_foot",
    "kg": "uom.product_uom_kgm",
    "lb": "uom.product_uom_lb",
}


def set_units(case, length="mm", volume="m3", weight="kg"):
    """Make product.template's system unit getters return the given units.

    Patching the getters, rather than setting config parameters, keeps the
    tests right whatever installed module overrides those getters.
    """
    template_cls = type(case.env["product.template"])
    for kind, unit in (("length", length), ("volume", volume), ("weight", weight)):
        uom = case.env.ref(UOM_XMLIDS[unit])
        case.patch(
            template_cls,
            f"_get_{kind}_uom_id_from_ir_config_parameter",
            lambda self, uom=uom: uom.with_env(self.env),
        )
