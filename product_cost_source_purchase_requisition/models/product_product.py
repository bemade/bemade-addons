# Copyright 2026 Bemade Inc.
# License LGPL-3 - See https://www.gnu.org/licenses/lgpl-3.0.html
from odoo import fields, models

from .product_supplierinfo import SKIP_AGREEMENT_PRICES


class ProductProduct(models.Model):
    _inherit = "product.product"

    def _cost_source_price_candidates(self, qty, date, currency, company):
        """Regular vendor prices from the engine, plus the best agreement in force.

        Odoo copies a blanket order's lines into undated vendor prices that
        outlive the agreement's end date. The engine's own lookups would read
        them as estimates, and after the end date as well, so they run without
        the copies; the agreement is then offered once, with its own dates.
        """
        candidates = super(
            ProductProduct, self.with_context(**{SKIP_AGREEMENT_PRICES: True})
        )._cost_source_price_candidates(qty, date, currency, company)
        agreement = self._cost_source_agreement_candidate(qty, date, currency, company)
        if agreement:
            candidates.append(agreement)
        return candidates

    def _cost_source_agreement_candidate(self, qty, date, currency, company):
        """The lowest agreement price in force for ``qty``, as a cost source."""
        self.ensure_one()
        product = self.with_company(company).with_context(
            **{SKIP_AGREEMENT_PRICES: False}
        )
        sellers = product.seller_ids._get_filtered_supplier(
            company, product, params=False
        ).filtered(
            lambda s: s.purchase_requisition_line_id
            and (not s.min_qty or s.min_qty <= qty)
            and s._cost_source_agreement_in_force(date)
        )
        best = None
        for seller in sellers:
            agreement = seller.purchase_requisition_id
            source = product._cost_source_from_seller(
                seller, qty, currency, company, date, in_force=True
            )
            source.priced_on = agreement.date_start or None
            source.in_force_until = agreement.date_end or None
            source.reference = agreement.name
            source.purchase_requisition_id = agreement.id
            if best is None or currency.compare_amounts(
                source.unit_price, best.unit_price
            ) < 0:
                best = source
        return best

    def _cost_source_vendor(self, qty, date, currency, company):
        """Lowest of the best agreement and the best regular price, both in force.

        The company buys at the best price open to it. The engine's own ranking
        prefers the most recent price, which would let a newer but dearer list
        price hide an agreement; so when an agreement is in force it is weighed
        on price against the engine's pick, and wins ties. A regular price not
        in force never beats an agreement that is.
        """
        self.ensure_one()
        candidates = self._cost_source_price_candidates(qty, date, currency, company)
        if not candidates:
            return None
        agreements = [
            c
            for c in candidates
            if getattr(c, "purchase_requisition_id", None) and c.in_force
        ]
        if not agreements:
            return sorted(candidates, key=self._cost_source_rank)[0]
        best_agreement = min(agreements, key=lambda c: c.unit_price)
        regular = [
            c for c in candidates if not getattr(c, "purchase_requisition_id", None)
        ]
        best_regular = sorted(regular, key=self._cost_source_rank)[0] if regular else None
        if (
            best_regular
            and best_regular.in_force
            and currency.compare_amounts(best_regular.unit_price, best_agreement.unit_price)
            < 0
        ):
            return best_regular
        return best_agreement

    def _cost_source_evidence(self, sources, date, qty):
        evidence = super()._cost_source_evidence(sources, date, qty)
        blended = len(sources) > 1
        for index, source in enumerate(sources):
            if not (getattr(source, "purchase_requisition_id", None) and source.in_force):
                continue
            share = ""
            if blended:
                share = self.env._(
                    " Covers %(qty)s of %(total)s.",
                    qty=self._cost_source_format_qty(source.qty),
                    total=self._cost_source_format_qty(qty),
                )
            if source.in_force_until:
                sentence = self.env._(
                    "Pricing is firm based on purchase agreement %(agreement)s, "
                    "valid until %(until)s.",
                    agreement=source.reference,
                    until=fields.Date.to_string(source.in_force_until),
                )
            else:
                sentence = self.env._(
                    "Pricing is firm based on purchase agreement %(agreement)s, "
                    "with no end date.",
                    agreement=source.reference,
                )
            evidence[index] = sentence + share
        return evidence
