import io
import json
import logging
import re

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_round, format_amount

from odoo.addons.bemade_llm.exceptions import (
    LlmCloudRefused,
    LlmInvalidOutput,
    LlmNotConfigured,
    LlmTransportError,
    LlmTruncated,
)

from ..hooks import STREAM_CODE

_logger = logging.getLogger(__name__)

# What the system prompt asks for. Extra keys are allowed (the model sometimes
# adds a currency or notes); numbers must be numbers.
_LINE_ITEM_SCHEMA = {
    'type': 'object',
    'properties': {
        'po_line_index': {'type': 'integer'},
        'description': {'type': ['string', 'null']},
        'qty': {'type': ['number', 'null']},
        'unit_price': {'type': 'number'},
    },
    'required': ['po_line_index', 'unit_price'],
}
_LANDED_COST_SCHEMA = {
    'type': 'object',
    'properties': {
        'description': {'type': ['string', 'null']},
        'amount': {'type': ['number', 'null']},
    },
    'required': ['description'],
}
_TAX_SCHEMA = {
    'type': 'object',
    'properties': {
        'label': {'type': ['string', 'null']},
        'amount': {'type': ['number', 'null']},
    },
}
QUOTE_SCHEMA = {
    'type': 'object',
    'properties': {
        'line_items': {'type': 'array', 'items': _LINE_ITEM_SCHEMA},
        'landed_costs': {'type': 'array', 'items': _LANDED_COST_SCHEMA},
        # The AI's own reading, kept for the record. The total check uses
        # grand_total minus taxes instead (#1801).
        'untaxed_total': {'type': ['number', 'null']},
        'grand_total': {'type': ['number', 'null']},
        'taxes': {'type': ['array', 'null'], 'items': _TAX_SCHEMA},
    },
    'required': ['line_items'],
}

SYSTEM_PROMPT = (
    "You are a procurement assistant extracting pricing from vendor quotes.\n"
    "Quotes may be in French or English.\n\n"
    "CRITICAL PRICING RULE — always use the net unit price after any discount:\n"
    "  - If the quote has a discount column (Esc., Discount, Rabais, %) AND a net price "
    "column (Prix net, Net, Prix unitaire net), use the NET price, never the gross/list price.\n"
    "  - If there is no discount column, use the unit price as shown.\n"
    "  - Common French column names: Articles=SKU, Qté=qty, Prix=list price, "
    "Esc.=discount, Prix net=net unit price, Total=line total.\n"
    "  - Do NOT derive the net price yourself from list price and discount percentage; "
    "read it directly from the net price column.\n\n"
    "Return ONLY valid JSON matching this schema — no markdown, no explanation:\n"
    '{"line_items": [{"po_line_index": 0, "description": "...", "qty": 1.0, "unit_price": 0.0}], '
    '"landed_costs": [{"description": "...", "amount": 0.0}], '
    '"untaxed_total": 0.0, "grand_total": 0.0, "taxes": [{"label": "...", "amount": 0.0}]}\n\n'
    "line_items MUST include EVERY product line from the vendor quote — do not omit any.\n"
    "po_line_index is the 0-based index into the PO lines list provided. "
    "Match by SKU/article code first, then by description if no code match. "
    "Use -1 for any quote line that cannot be matched to a PO product — "
    "these are still required in the output so discrepancies can be flagged to the user.\n\n"
    "landed_costs: include shipping, freight, transport, handling, duties, fuel "
    "surcharges and similar fees — even if the amount is 0, and EVEN IF the fee appears "
    "as a regular line item in the quote body (e.g. a 'Surcharge de carburant' article "
    "line): a fee is a landed cost, not a product line_item, unless it matches an "
    "existing PO line in the list provided. Do NOT include taxes (TPS, TVQ, GST, QST, "
    "HST) as landed costs.\n\n"
    "untaxed_total: the quote's total before taxes, INCLUDING landed costs/fees "
    "(e.g. 'Sous-total' plus 'Transport'). Omit or use 0.0 if it cannot be determined.\n\n"
    "grand_total: the final total including taxes as printed; null if not printed.\n"
    "taxes: each tax line as printed (TPS/GST, TVQ/QST, HST…), amounts only; "
    "an empty list if the quote prints no taxes."
)


# Fee/charge markers (fr/en). LLM classification of fee lines that appear as
# quote line items is nondeterministic (observed live 2026-07-10) — anything
# unmatched that looks like a fee is promoted to landed costs deterministically.
FEE_KEYWORDS = (
    'transport', 'freight', 'fret', 'surcharge', 'carburant', 'fuel',
    'livraison', 'shipping', 'handling', 'manutention', 'frais', 'douane',
    'duty', 'duties',
)


def _looks_like_fee(description):
    d = (description or '').lower()
    return any(k in d for k in FEE_KEYWORDS)


def _extract_pdf_text(pdf_bytes):
    if not pdf_bytes:
        raise UserError(_(
            "The selected PDF attachment is empty or could not be read. "
            "Re-upload the file and try again."
        ))
    try:
        import pypdf
    except ImportError:
        raise UserError(_(
            "PDF text extraction requires the 'pypdf' library. "
            "Install it with: pip install pypdf"
        ))
    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    return '\n'.join(page.extract_text() or '' for page in reader.pages)


class PurchaseQuoteAnalysisWizard(models.TransientModel):
    _name = 'purchase.quote.analysis.wizard'
    _description = 'AI Vendor Quote Analysis'

    purchase_order_id = fields.Many2one('purchase.order', required=True, readonly=True)
    input_mode = fields.Selection([
        ('file', 'PDF Attachment'),
        ('text', 'Paste Text'),
    ], default='file', required=True, string='Input Method')
    quote_attachment_id = fields.Many2one(
        'ir.attachment',
        string='Quote PDF',
        domain="[('res_model', '=', 'purchase.order'), ('res_id', '=', purchase_order_id),"
               " '|', ('mimetype', '=', 'application/pdf'), ('name', 'ilike', '.pdf')]",
    )
    quote_text = fields.Text(string='Quote Text')
    state = fields.Selection([
        ('input', 'Select Quote'),
        ('review_prices', 'Review Prices'),
        ('review_landed', 'Review & Finalise'),
    ], default='input', required=True)

    price_line_ids = fields.One2many(
        'purchase.quote.price.line', 'wizard_id', string='Quoted Prices',
    )
    landed_cost_ids = fields.One2many(
        'purchase.quote.landed.cost', 'wizard_id', string='Landed Costs',
    )
    discrepancy_ids = fields.One2many(
        'purchase.quote.discrepancy', 'wizard_id', string='Discrepancies',
    )
    quote_untaxed_total = fields.Float(
        string='Quote Untaxed Total', digits='Product Price', readonly=True,
        help="Untaxed total of the vendor quote: its printed grand total minus"
             " its printed taxes, or else the sum of its lines and fees. Used"
             " for the post-apply sanity check.",
    )
    quote_total_source = fields.Selection([
        ('taxes', 'Quote total minus taxes'),
        ('lines', 'Sum of quote lines and fees'),
    ], string='Quote Total Method', readonly=True,
        help="How the quote's untaxed total was obtained.",
    )
    has_landed_costs = fields.Boolean(compute='_compute_has_landed_costs')
    has_discrepancies = fields.Boolean(compute='_compute_has_discrepancies')

    @api.depends('landed_cost_ids')
    def _compute_has_landed_costs(self):
        for wiz in self:
            wiz.has_landed_costs = bool(wiz.landed_cost_ids)

    @api.depends('discrepancy_ids')
    def _compute_has_discrepancies(self):
        for wiz in self:
            wiz.has_discrepancies = bool(wiz.discrepancy_ids)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        po_id = self.env.context.get('default_purchase_order_id')
        if po_id:
            attachments = self.env['ir.attachment'].search([
                ('res_model', '=', 'purchase.order'),
                ('res_id', '=', po_id),
                '|',
                ('mimetype', '=', 'application/pdf'),
                ('name', 'ilike', '.pdf'),
            ])
            if len(attachments) == 1:
                res['quote_attachment_id'] = attachments.id
        return res

    def _price_precision(self):
        return self.env['decimal.precision'].precision_get('Product Price')

    def _not_configured_error(self):
        return UserError(_(
            "The AI quote analysis is not configured or is turned off. "
            "An administrator can set it up under Settings › Technical › LLM: "
            "the stream \"Vendor quote analysis\" and its provider, with the API key."
        ))

    def _call_llm(self, quote_text):
        """Send the quote to the ``purchase_quote_analysis`` LLM stream.

        :return: the answer, a dict validated against ``QUOTE_SCHEMA``
        :raise UserError: a plain message, never the provider's raw answer
        """
        stream = self.env['bemade.llm.stream'].sudo().get(STREAM_CODE, raise_if_not_found=False)
        if not stream:
            raise self._not_configured_error()
        provider = stream.provider_id
        if stream._is_ready() and not provider.is_local and not provider._get_api_key():
            raise self._not_configured_error()
        try:
            return stream.complete(SYSTEM_PROMPT, quote_text, QUOTE_SCHEMA)
        except (LlmNotConfigured, LlmCloudRefused) as error:
            raise self._not_configured_error() from error
        except LlmTruncated as error:
            raise UserError(_(
                "The AI answer was cut off: the quote is too long for one analysis. "
                "Paste only the priced lines with \"Paste Text\", or ask an administrator "
                "to raise the stream's max tokens."
            )) from error
        except LlmInvalidOutput as error:
            _logger.warning("Quote analysis: unusable LLM answer (%s)", type(error).__name__)
            raise UserError(_(
                "The AI answer could not be read as a quote analysis. Try again; "
                "if it keeps failing, use \"Paste Text\" with only the priced lines."
            )) from error
        except LlmTransportError as error:
            raise UserError(_(
                "The AI service could not be reached or returned an error. "
                "Try again in a moment. (%(detail)s)",
                detail=error.args[0] if error.args else type(error).__name__,
            )) from error

    def _call_deepseek(self, quote_text):
        """Deprecated alias of ``_call_llm``, kept for one release.

        ``action_analyse`` still goes through this name so that existing
        overrides and test patches (``patch.object(..., '_call_deepseek')``,
        returning a JSON string) keep working. Override ``_call_llm`` instead.
        """
        return self._call_llm(quote_text)

    def action_analyse(self):
        self.ensure_one()
        po = self.purchase_order_id
        # Fee/service lines (transport, surcharges — incl. manually added ones)
        # don't participate in product matching: they'd only come back as bogus
        # "missing from quote" discrepancies on re-analysis. Charges are
        # reconciled through the landed-costs step instead.
        po_lines = po.order_line.filtered(
            lambda l: not l.display_type and l.product_id
            and l.product_id.type != 'service'
        )

        if not po_lines:
            raise UserError(_("The RFQ has no product lines to match against."))

        po_summary = '\n'.join(
            f"  Line {i}: {l.product_id.display_name} — qty {l.product_qty} {l.product_uom_id.name}"
            for i, l in enumerate(po_lines)
        )
        intro = (
            f"RFQ lines to match (0-based index):\n{po_summary}\n\n"
            "Extract the pricing from the vendor quote that follows."
        )

        if self.input_mode == 'file':
            if not self.quote_attachment_id:
                raise UserError(_("Please select a PDF attachment."))
            pdf_text = _extract_pdf_text(self.quote_attachment_id.sudo().raw)
            if not pdf_text.strip():
                raise UserError(_(
                    "Could not extract text from the selected PDF. "
                    "Try using 'Paste Text' instead."
                ))
            user_content = f"{intro}\n\n{pdf_text}"
        else:
            if not self.quote_text:
                raise UserError(_("Please paste the quote text."))
            user_content = f"{intro}\n\n{self.quote_text}"

        data = self._call_deepseek(user_content)
        if isinstance(data, str):
            # legacy override/patch of _call_deepseek returning the raw JSON text
            try:
                data = json.loads(data)
            except ValueError:
                data = None
        if not isinstance(data, dict):
            raise UserError(_(
                "The AI answer could not be read as a quote analysis. Try again; "
                "if it keeps failing, use \"Paste Text\" with only the priced lines."
            ))

        po_lines_list = list(po_lines)
        line_items = data.get('line_items', [])
        landed_costs = list(data.get('landed_costs', []))

        # Deterministic fee promotion: an unmatched line item that reads like a
        # fee (T3-00 Surcharge de carburant…) is a landed cost, wherever the
        # model chose to put it. Promote instead of flagging "extra in quote".
        promoted, kept_items = [], []
        for item in line_items:
            if item.get('po_line_index', -1) == -1 and _looks_like_fee(item.get('description')):
                qty = float(item.get('qty') or 1.0) or 1.0
                amount = qty * float(item.get('unit_price', 0.0))
                if not any(
                    (lc.get('description') or '').strip().lower()
                    == (item.get('description') or '').strip().lower()
                    for lc in landed_costs
                ):
                    promoted.append({
                        'description': item.get('description', ''),
                        'amount': amount,
                    })
            else:
                kept_items.append(item)
        line_items = kept_items
        landed_costs.extend(promoted)

        price_vals = []
        matched_indices = set()
        for item in line_items:
            idx = item.get('po_line_index', -1)
            po_line = po_lines_list[idx] if 0 <= idx < len(po_lines_list) else False
            if po_line:
                matched_indices.add(idx)
            price_vals.append((0, 0, {
                'po_line_id': po_line.id if po_line else False,
                'description': item.get('description', ''),
                'quoted_qty': float(item.get('qty', 0.0)),
                'quoted_unit_price': float(item.get('unit_price', 0.0)),
                'apply': bool(po_line),
            }))

        # Pre-fill each charge's fee product from the PO's existing fee lines
        # (re-analysis case): saves the lookup and prevents accidentally
        # mapping the same charge to a different product, which would create
        # a duplicate line (owner feedback 2026-07-10).
        fee_po_lines = po.order_line.filtered(
            lambda l: not l.display_type and l.product_id
            and l.product_id.type == 'service'
        )
        landed_vals = []
        for lc in landed_costs:
            description = lc.get('description', '')
            tokens = {t for t in re.findall(r'\w{4,}', description.lower())}
            product_id = False
            if tokens:
                for line in fee_po_lines:
                    if tokens & set(re.findall(r'\w{4,}', (line.name or '').lower())):
                        product_id = line.product_id.id
                        break
            landed_vals.append((0, 0, {
                'description': description,
                'amount': float(lc.get('amount', 0.0)),
                'product_id': product_id,
                'apply': True,
            }))

        discrepancy_vals = []
        # Products on RFQ that the quote didn't mention
        for i, pol in enumerate(po_lines_list):
            if i not in matched_indices:
                discrepancy_vals.append((0, 0, {
                    'discrepancy_type': 'missing',
                    'po_line_id': pol.id,
                    'description': pol.product_id.display_name,
                    'rfq_qty': pol.product_qty,
                    'quoted_qty': 0.0,
                }))
        # Items in the quote that don't match any RFQ line
        for item in line_items:
            if item.get('po_line_index', -1) == -1:
                discrepancy_vals.append((0, 0, {
                    'discrepancy_type': 'extra',
                    'po_line_id': False,
                    'description': item.get('description', ''),
                    'rfq_qty': 0.0,
                    'quoted_qty': float(item.get('qty', 0.0)),
                }))
        # Matched lines where the quoted qty differs from the RFQ qty
        for item in line_items:
            idx = item.get('po_line_index', -1)
            if 0 <= idx < len(po_lines_list):
                pol = po_lines_list[idx]
                quoted_qty = float(item.get('qty', 0.0))
                if round(quoted_qty, 4) != round(pol.product_qty, 4):
                    discrepancy_vals.append((0, 0, {
                        'discrepancy_type': 'qty_mismatch',
                        'po_line_id': pol.id,
                        'description': item.get('description', ''),
                        'rfq_qty': pol.product_qty,
                        'quoted_qty': quoted_qty,
                    }))

        quote_total, total_source = self._quote_untaxed_total(
            dict(data, line_items=line_items, landed_costs=landed_costs),
        )
        self.write({
            'price_line_ids': price_vals,
            'landed_cost_ids': landed_vals,
            'discrepancy_ids': discrepancy_vals,
            'quote_untaxed_total': quote_total,
            'quote_total_source': total_source,
            'state': 'review_prices',
        })
        return self._reopen()

    def _quote_untaxed_total(self, data):
        """The quote's untaxed total, computed rather than read (#1801).

        Asked for the untaxed total directly, the AI confuses a printed
        sub-total that already holds some fees with the total before taxes.
        Québec quotes print their grand total and taxes explicitly, so:

        - grand total and at least one tax amount: grand total minus the
          taxes, source ``taxes``;
        - otherwise: qty × net unit price over every extracted quote line,
          matched or not, plus every landed cost, source ``lines``.

        :param data: the AI answer, with ``line_items`` and ``landed_costs``
            as they stand after fee promotion
        :return: ``(total, source)``
        """
        rounding = self.purchase_order_id.currency_id.rounding or 0.01
        grand_total = data.get('grand_total')
        tax_amounts = [
            tax['amount'] for tax in (data.get('taxes') or [])
            if isinstance(tax, dict) and isinstance(tax.get('amount'), (int, float))
        ]
        if isinstance(grand_total, (int, float)) and grand_total and tax_amounts:
            total = float_round(grand_total - sum(tax_amounts), precision_rounding=rounding)
            return total, 'taxes'
        precision = self._price_precision()
        lines_total = sum(
            float(item.get('qty') or 0.0)
            * float_round(float(item.get('unit_price') or 0.0), precision_digits=precision)
            for item in data.get('line_items') or []
        )
        fees_total = sum(float(lc.get('amount') or 0.0) for lc in data.get('landed_costs') or [])
        return float_round(lines_total + fees_total, precision_rounding=rounding), 'lines'

    def action_apply_prices(self):
        """Write quoted prices to PO lines and update product supplier info."""
        self.ensure_one()
        po = self.purchase_order_id
        vendor = po.partner_id
        precision = self._price_precision()

        for pline in self.price_line_ids.filtered(lambda l: l.apply and l.po_line_id):
            po_line = pline.po_line_id
            quoted_price = float_round(pline.quoted_unit_price, precision_digits=precision)
            po_line.price_unit = quoted_price

            tmpl = po_line.product_id.product_tmpl_id
            seller = tmpl.seller_ids.filtered(lambda s: s.partner_id == vendor)[:1]
            if seller:
                seller.price = quoted_price
            else:
                self.env['product.supplierinfo'].create({
                    'partner_id': vendor.id,
                    'product_tmpl_id': tmpl.id,
                    # 19.0: product.supplierinfo.product_uom_id is now required.
                    'product_uom_id': tmpl.uom_id.id,
                    'price': quoted_price,
                    'min_qty': 0.0,
                })

        po.message_post(body=_(
            "Quote analysed by %(user)s. RFQ prices and vendor pricelists updated.",
            user=self.env.user.name,
        ))

        if self.landed_cost_ids or self.discrepancy_ids:
            self.write({'state': 'review_landed'})
            return self._reopen()

        self._post_total_sanity_check()
        return {'type': 'ir.actions.act_window_close'}

    def action_apply_landed_costs(self):
        """Add or update the selected landed cost lines on the purchase order.

        Idempotent: an existing PO line for the same service product — whether
        from a previous analysis or added manually — is updated in place, never
        duplicated.
        """
        self.ensure_one()
        po = self.purchase_order_id
        precision = self._price_precision()

        to_apply = self.landed_cost_ids.filtered('apply')
        unmapped = to_apply.filtered(lambda l: not l.product_id)
        if unmapped:
            raise UserError(_(
                "No product selected for the following charges: %(lines)s.\n"
                "Pick a service product for each, or untick 'Apply' to ignore them.",
                lines=', '.join(unmapped.mapped('description')),
            ))

        fee_lines_by_lc = {}
        claimed_line_ids = set()
        for lc in to_apply:
            amount = float_round(lc.amount, precision_digits=precision)
            po_line = self._find_fee_line(lc, to_apply, claimed_line_ids)
            if po_line:
                claimed_line_ids.add(po_line.id)
                po_line.write({'price_unit': amount, 'product_qty': 1})
            else:
                taxes = lc.product_id.supplier_taxes_id.filtered(
                    lambda t: t.company_id == po.company_id
                )
                po_line = self.env['purchase.order.line'].create({
                    'order_id': po.id,
                    'product_id': lc.product_id.id,
                    'name': lc.description or lc.product_id.name,
                    'product_qty': 1,
                    'product_uom_id': lc.product_id.uom_id.id,
                    'price_unit': amount,
                    'date_planned': fields.Datetime.now(),
                    'tax_ids': [fields.Command.set(taxes.ids)],
                })
                claimed_line_ids.add(po_line.id)
            fee_lines_by_lc[lc] = po_line

        ignored = self.landed_cost_ids.filtered(lambda l: not l.apply)
        if fee_lines_by_lc or ignored:
            parts = []
            if fee_lines_by_lc:
                parts.append(_(
                    "Landed costs applied to this RFQ from the vendor quote: %(lines)s.",
                    lines=', '.join(lc.description for lc in fee_lines_by_lc),
                ))
            if ignored:
                parts.append(_(
                    "Ignored (not applied): %(lines)s.",
                    lines=', '.join(ignored.mapped('description')),
                ))
            po.message_post(body=' '.join(parts))

        self._post_apply_landed_costs(fee_lines_by_lc)
        self._post_total_sanity_check()
        return {'type': 'ir.actions.act_window_close'}

    def _find_fee_line(self, lc, all_applied, claimed_line_ids):
        """Pick the PO line a landed cost updates — claim-once and
        description-aware, so two charges mapped to the same fee product can
        never clobber each other (observed live 2026-07-10: 'Surcharge' and
        'Transport' both on the Transport product overwrote the 16.25 line)."""
        po = self.purchase_order_id
        candidates = po.order_line.filtered(
            lambda l: l.product_id == lc.product_id and not l.display_type
            and l.id not in claimed_line_ids
        )
        if not candidates:
            return candidates
        # Prefer a candidate whose name shares a significant word with the
        # charge description (matches manually added lines like
        # 'Transport Supplément carburant' to 'T3-00 Surcharge de carburant').
        tokens = {t for t in re.findall(r'\w{4,}', (lc.description or '').lower())}
        if tokens:
            scored = sorted(
                candidates,
                key=lambda l: len(tokens & set(re.findall(r'\w{4,}', (l.name or '').lower()))),
                reverse=True,
            )
            if tokens & set(re.findall(r'\w{4,}', (scored[0].name or '').lower())):
                return scored[0]
        # No description signal: only safe to reuse a line when this product is
        # claimed by a single charge — otherwise create a fresh line.
        siblings = all_applied.filtered(lambda x: x.product_id == lc.product_id)
        if len(siblings) == 1:
            return candidates[0]
        return candidates.browse()

    def _post_apply_landed_costs(self, fee_lines_by_lc):
        """Extension hook, called after landed-cost lines are written to the
        purchase order.

        :param fee_lines_by_lc: dict mapping each applied
            ``purchase.quote.landed.cost`` wizard line to the
            ``purchase.order.line`` created or updated for it.
        """
        return True

    def _post_total_sanity_check(self):
        """Compare the quote's extracted untaxed total to the PO's and post
        the verdict — catches lines the extraction missed."""
        self.ensure_one()
        if not self.quote_untaxed_total:
            return
        po = self.purchase_order_id
        if self.quote_total_source == 'taxes':
            method = _("quote total minus taxes")
        else:
            method = _(
                "sum of the quote lines and fees: the quote does not show "
                "its taxes or its total"
            )
        po_total = format_amount(self.env, po.amount_untaxed, po.currency_id)
        quote_total = format_amount(self.env, self.quote_untaxed_total, po.currency_id)
        if float_compare(
            po.amount_untaxed, self.quote_untaxed_total,
            precision_rounding=po.currency_id.rounding,
        ) == 0:
            po.message_post(body=_(
                "✅ RFQ untaxed total (%(po_total)s) matches the vendor quote "
                "(%(method)s).",
                po_total=po_total,
                method=method,
            ))
        else:
            po.message_post(body=_(
                "⚠️ RFQ untaxed total (%(po_total)s) differs from the vendor "
                "quote (%(quote_total)s, %(method)s): review for missed or "
                "extra lines.",
                po_total=po_total,
                quote_total=quote_total,
                method=method,
            ))

    def action_skip_landed_costs(self):
        self._post_total_sanity_check()
        return {'type': 'ir.actions.act_window_close'}

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window',
            'name': _("Analyse Vendor Quote"),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'target': 'new',
        }


class PurchaseQuotePriceLine(models.TransientModel):
    _name = 'purchase.quote.price.line'
    _description = 'AI-Extracted Quote Price Line'

    wizard_id = fields.Many2one('purchase.quote.analysis.wizard', required=True)
    po_line_id = fields.Many2one('purchase.order.line', string='RFQ Line')
    product_id = fields.Many2one(related='po_line_id.product_id', string='Product', readonly=True)
    description = fields.Char(string='Quote Description', readonly=True)
    quoted_qty = fields.Float(string='Qty', digits='Product Unit of Measure', readonly=True)
    quoted_unit_price = fields.Float(string='Unit Price', digits='Product Price')
    apply = fields.Boolean(string='Apply', default=True)


class PurchaseQuoteLandedCost(models.TransientModel):
    _name = 'purchase.quote.landed.cost'
    _description = 'AI-Detected Landed Cost Line'

    wizard_id = fields.Many2one('purchase.quote.analysis.wizard', required=True)
    description = fields.Char(string='Description from Quote', readonly=True)
    amount = fields.Float(string='Amount', digits='Product Price')
    product_id = fields.Many2one(
        'product.product',
        string='Fee Product',
        domain=[('type', 'in', ['service', 'consu'])],
        help="Service product used for this charge's line on the purchase order.",
    )
    apply = fields.Boolean(string='Apply', default=True)


class PurchaseQuoteDiscrepancy(models.TransientModel):
    _name = 'purchase.quote.discrepancy'
    _description = 'Quote vs RFQ Discrepancy'

    wizard_id = fields.Many2one('purchase.quote.analysis.wizard', required=True)
    discrepancy_type = fields.Selection([
        ('missing', 'Missing from Quote'),
        ('extra', 'Extra in Quote'),
        ('qty_mismatch', 'Quantity Mismatch'),
    ], string='Issue', readonly=True)
    po_line_id = fields.Many2one('purchase.order.line', string='RFQ Line', readonly=True)
    description = fields.Char(string='Description', readonly=True)
    rfq_qty = fields.Float(string='RFQ Qty', digits='Product Unit of Measure', readonly=True)
    quoted_qty = fields.Float(string='Quoted Qty', digits='Product Unit of Measure', readonly=True)
