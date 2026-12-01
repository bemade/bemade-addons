from odoo import _, models
from odoo.exceptions import UserError

from odoo.addons.bemade_product_merge.models.product_merge_service import BLOCK

PRODUCT_MODELS = ("product.product", "product.template")


class DataMergeGroup(models.Model):
    _inherit = "data_merge.group"

    def merge_records(self, records=None):
        for group in self:
            if group.res_model_name in PRODUCT_MODELS:
                group._check_product_merge(records)
        return super().merge_records(records)

    def _check_product_merge(self, records=None):
        """Refuse merging away products that still have stock or open documents."""
        self.ensure_one()
        domain = [("group_id", "=", self.id)]
        if records:
            domain += [("id", "in", records)]
        to_merge = self.env["data_merge.record"].with_context(active_test=False).search(domain, order="id")
        if len(to_merge) <= 1:
            return
        master = to_merge.filtered("is_master") or to_merge[0]
        merged_away = self.env[self.res_model_name].with_context(active_test=False).browse(
            (to_merge - master).mapped("res_id")).exists()
        variants = merged_away if merged_away._name == "product.product" else merged_away.product_variant_ids
        service = self.env["product.merge.service"]
        problems = []
        for variant in variants:
            refs = [r for r in service._scan_references(variant) if r["category"] == BLOCK]
            if refs:
                problems.append((variant, refs))
        if not problems:
            return
        details = ""
        for variant, refs in problems:
            details += "%s\n%s\n" % (variant.display_name, service._blocking_message(refs, header=False))
        raise UserError(_(
            "Ces produits ont encore du stock ou des documents ouverts : Nettoyage des données les "
            "fusionnerait sans revaloriser le stock. Utilisez « Déplacer le stock vers un autre "
            "produit » (menu Action de la fiche produit) pour déplacer le stock au bon coût et "
            "fusionner le doublon.\n"
            "These products still have stock or open documents: Data Cleaning would merge them "
            "without revaluing the stock. Use « Move stock to another product » (Action menu of the "
            "product form) to move the stock at its cost and merge the duplicate.\n\n%s",
            details,
        ))
