import re
from collections import defaultdict

from markupsafe import Markup, escape

from odoo import Command, _, api, models
from odoo.exceptions import UserError
from odoo.fields import Domain

PRODUCT_MODELS = ("product.product", "product.template")

# Categories of a live reference to a product being merged away.
HISTORY = "history"  # left on the source (done documents, accounting, reports)
REPOINT = "repoint"  # moved to the target (or deleted when the target has one)
BLOCK = "block"  # open document: the user must finish it first
UNCLASSIFIED = "unclassified"  # unknown reference: blocks the merge


class ProductMergeService(models.AbstractModel):
    """Stock move and merge logic shared by the wizard and the Data Cleaning guard."""

    _name = "product.merge.service"
    _description = "Product Stock Move and Merge Service"

    # ------------------------------------------------------------------
    # Reference policy
    # ------------------------------------------------------------------

    @api.model
    def _product_reference_policy(self):
        """How each model referencing a product is handled by a merge.

        Values are a category (``history``, ``repoint``, ``block``) or the name of
        a method ``(records, field, ctx) -> {record: category}`` deciding per
        record. Models missing from this table are *unclassified*: a live
        reference from them blocks the merge. SQL views (``_auto = False``) are
        history. Models that may not be installed are harmless here.
        """
        return {
            # The product's own structure.
            "product.product": "_policy_product_product",
            "product.template": "_policy_product_template",
            "product.template.attribute.line": HISTORY,
            "product.template.attribute.value": HISTORY,
            "product.template.attribute.exclusion": HISTORY,
            "product.attribute": HISTORY,
            "product.image": HISTORY,
            "product.public.category": HISTORY,
            # Accounting and valuation history.
            "account.move.line": HISTORY,
            "account.analytic.line": HISTORY,
            "product.value": HISTORY,
            "stock.lot": HISTORY,
            "hr.expense": HISTORY,
            "pos.order.line": HISTORY,
            "pos.prep.line": HISTORY,
            "website.track": HISTORY,
            "mrp.eco.bom.change": HISTORY,
            # Stock.
            "stock.quant": "_policy_stock_quant",
            "stock.move": "_policy_open_state",
            "stock.move.line": "_policy_open_state",
            "stock.scrap": "_policy_open_state",
            "stock.warehouse.orderpoint": "_policy_repoint",
            "stock.putaway.rule": "_policy_repoint",
            "stock.storage.category.capacity": "_policy_repoint",
            "stock.route": REPOINT,
            # Sales and purchases.
            "sale.order.line": "_policy_sale_line",
            "purchase.order.line": "_policy_purchase_line",
            "sale.order.template.line": REPOINT,
            "sale.blanket.order.line": "_policy_repoint_open",
            "purchase.requisition.line": "_policy_repoint_open",
            "product.supplierinfo": "_policy_supplierinfo",
            "product.customer.code": "_policy_repoint",
            "product.pricelist.item": REPOINT,
            "product.combo.item": REPOINT,
            "product.tag": REPOINT,
            "product.uom": "_policy_repoint",
            "product.alt.code": REPOINT,
            "account.analytic.distribution.model": REPOINT,
            "price.notice.mailing": REPOINT,
            "price.notice.mailing.line": REPOINT,
            # Manufacturing, quality, repairs, approvals, helpdesk.
            "mrp.bom": REPOINT,
            "mrp.bom.line": "_policy_bom_line",
            "mrp.bom.byproduct": REPOINT,
            "mrp.production.schedule": "_policy_repoint",
            "mrp.workcenter.capacity": "_policy_repoint",
            "mrp.production": "_policy_open_state",
            "mrp.unbuild": "_policy_open_state",
            "repair.order": "_policy_open_state",
            "quality.point": REPOINT,
            "quality.check": "_policy_quality_check",
            "approval.product.line": "_policy_approval_line",
            "helpdesk.ticket": "_policy_helpdesk_ticket",
            # Installed equipment at a customer: the owner decides.
            "fsm.equipment": BLOCK,
        }

    @api.model
    def _product_reference_dedupe_keys(self):
        """Fields identifying a rule: when the target already has a record with
        the same values, the source's record is deleted instead of moved."""
        return {
            "stock.warehouse.orderpoint": ["location_id", "company_id"],
            "stock.putaway.rule": ["location_in_id", "company_id"],
            "stock.storage.category.capacity": ["storage_category_id"],
            "product.customer.code": ["partner_id", "company_id"],
            "product.uom": ["uom_id"],
            "mrp.production.schedule": ["warehouse_id"],
            "mrp.workcenter.capacity": ["workcenter_id"],
        }

    # ------------------------------------------------------------------
    # Scan
    # ------------------------------------------------------------------

    @api.model
    def _product_reference_fields(self):
        """Stored many2one/many2many fields to a product on regular models."""
        result = []
        for model_name, model in self.env.registry.models.items():
            if model._abstract or model._transient:
                continue
            for field in model._fields.values():
                if field.type not in ("many2one", "many2many") or field.comodel_name not in PRODUCT_MODELS:
                    continue
                if not field.store or field.related:
                    continue
                if field.compute and field.readonly:
                    continue  # follows its dependencies
                result.append(field)
        return result

    @api.model
    def _merged_away(self, source):
        """Records disappearing with ``source``: the variant, and its template
        when it is the template's only variant."""
        source = source.with_context(active_test=False)
        template = source.product_tmpl_id
        others = template.with_context(active_test=True).product_variant_ids - source
        if others:
            return source, self.env["product.template"]
        return source, template

    @api.model
    def _scan_references(self, source, target=None, stock_will_move=False):
        """Every live reference to ``source``, classified.

        :param stock_will_move: the unreserved internal stock is about to be
            moved by the merge, so it doesn't block.

        :return: list of dicts {model, field, records, category}
        """
        variants, templates = self._merged_away(source)
        policy = self._product_reference_policy()
        ctx = {"source": variants, "source_tmpl": templates, "target": target,
               "stock_will_move": stock_will_move}
        result = []
        for field in self._product_reference_fields():
            ids = variants.ids if field.comodel_name == "product.product" else templates.ids
            if not ids:
                continue
            Model = self.env[field.model_name].sudo().with_context(active_test=False)
            if field.model_name == "product.product" and field.name == "product_tmpl_id":
                records = Model.search([(field.name, "in", ids), ("id", "not in", variants.ids)])
            else:
                records = Model.search([(field.name, "in", ids)])
            if field.model_name in PRODUCT_MODELS:
                records -= variants if field.model_name == "product.product" else templates
            if not records:
                continue
            by_category = self._classify(records, field, policy, ctx)
            for category, recs in by_category.items():
                result.append({
                    "model": field.model_name,
                    "field": field.name,
                    "records": recs,
                    "category": category,
                })
        return result

    @api.model
    def _classify(self, records, field, policy, ctx):
        Model = records.browse()
        if not Model._auto:
            return {HISTORY: records}
        rule = policy.get(records._name)
        if rule is None:
            return {UNCLASSIFIED: records}
        if rule in (HISTORY, REPOINT, BLOCK):
            per_record = {rec: rule for rec in records}
        else:
            per_record = getattr(self, rule)(records, field, ctx)
        # An archived record can't bring the source back: history.
        if "active" in records._fields:
            for rec in records:
                if not rec.active and per_record[rec] == REPOINT:
                    per_record[rec] = HISTORY
        grouped = defaultdict(lambda: records.browse())
        for rec, category in per_record.items():
            grouped[category] |= rec
        return dict(grouped)

    # Per-record policies ---------------------------------------------

    def _policy_product_product(self, records, field, ctx):
        # Other variants of a template being archived can't exist; any other
        # product.product reference (e.g. accessories) is repointed.
        return {rec: REPOINT for rec in records}

    def _policy_product_template(self, records, field, ctx):
        return {rec: REPOINT for rec in records}

    def _policy_stock_quant(self, records, field, ctx):
        res = {}
        for quant in records:
            internal = quant.location_id.usage in ("internal", "transit")
            uom = quant.product_uom_id
            if not uom.is_zero(quant.reserved_quantity):
                open_qty = True
            elif ctx.get("stock_will_move") and uom.compare(quant.quantity, 0) > 0:
                open_qty = False
            else:
                open_qty = not uom.is_zero(quant.quantity)
            res[quant] = BLOCK if internal and open_qty else HISTORY
        return res

    def _policy_open_state(self, records, field, ctx):
        closed = {"done", "cancel"}
        return {rec: HISTORY if rec.state in closed else BLOCK for rec in records}

    def _policy_repoint(self, records, field, ctx):
        return {rec: REPOINT for rec in records}

    def _policy_repoint_open(self, records, field, ctx):
        res = {}
        for rec in records:
            state = rec.state if "state" in rec._fields else False
            if not state:
                parent = rec.order_id if "order_id" in rec._fields else rec.requisition_id
                state = parent.state
            res[rec] = HISTORY if state in ("done", "cancel", "expired") else REPOINT
        return res

    def _policy_sale_line(self, records, field, ctx):
        res = {}
        for line in records:
            if line.state in ("draft", "sent"):
                res[line] = REPOINT
            elif line.state == "sale" and not line.display_type and line.product_uom_id.compare(
                    line.qty_delivered, line.product_uom_qty) < 0 and line.product_id.type == "consu" \
                    and line.product_id.is_storable:
                res[line] = BLOCK
            else:
                res[line] = HISTORY
        return res

    def _policy_purchase_line(self, records, field, ctx):
        res = {}
        for line in records:
            if line.state in ("draft", "sent", "to approve"):
                res[line] = REPOINT
            elif line.state == "purchase" and not line.display_type and line.product_uom_id.compare(
                    line.qty_received, line.product_qty) < 0:
                res[line] = BLOCK
            else:
                res[line] = HISTORY
        return res

    def _policy_supplierinfo(self, records, field, ctx):
        # Copied to the target by the merge; the source's own lines stay with it.
        return {rec: HISTORY for rec in records}

    def _policy_bom_line(self, records, field, ctx):
        res = {}
        target = ctx.get("target")
        for line in records:
            bom = line.bom_id
            if target and (bom.product_id == target or (
                    not bom.product_id and bom.product_tmpl_id == target.product_tmpl_id)):
                res[line] = BLOCK  # would make the target a component of itself
            else:
                res[line] = REPOINT
        return res

    def _policy_quality_check(self, records, field, ctx):
        return {rec: BLOCK if rec.quality_state == "none" else HISTORY for rec in records}

    def _policy_approval_line(self, records, field, ctx):
        return {
            rec: BLOCK if rec.approval_request_id.request_status in ("new", "pending") else HISTORY
            for rec in records
        }

    def _policy_helpdesk_ticket(self, records, field, ctx):
        return {rec: HISTORY if rec.stage_id.fold else BLOCK for rec in records}

    # ------------------------------------------------------------------
    # Non-field references (reported only)
    # ------------------------------------------------------------------

    @api.model
    def _scan_other_references(self, source):
        """Default values, server actions, automation rules and filters naming
        the source. Reported, never changed."""
        variants, templates = self._merged_away(source)
        found = []
        IrDefault = self.env["ir.default"].sudo()
        for default in IrDefault.search([("field_id.relation", "in", PRODUCT_MODELS)]):
            ids = variants.ids if default.field_id.relation == "product.product" else templates.ids
            if default.json_value and default.json_value.strip() in {str(i) for i in ids}:
                found.append(_("Default value of %(model)s.%(field)s",
                               model=default.field_id.model, field=default.field_id.name))
        ids = variants.ids + templates.ids
        if not ids:
            return found
        pattern = r"\m(%s)\M" % "|".join(str(i) for i in ids)
        checks = [
            ("ir.actions.server", ["code"]),
            ("ir.filters", ["domain"]),
            ("base.automation", ["filter_domain", "filter_pre_domain"]),
        ]
        regex = re.compile(r"product.*\b(%s)\b" % "|".join(str(i) for i in ids), re.S)
        for model_name, field_names in checks:
            if model_name not in self.env:
                continue
            Model = self.env[model_name].sudo().with_context(active_test=False)
            for fname in field_names:
                if fname not in Model._fields or not Model._fields[fname].store:
                    continue
                Model.flush_model([fname])
                self.env.cr.execute(
                    f'SELECT id FROM "{Model._table}" WHERE "{fname}"::text ~ %s',  # noqa: S608
                    [pattern],
                )
                for rec in Model.browse([r[0] for r in self.env.cr.fetchall()]):
                    if regex.search(str(rec[fname])):
                        found.append(_("%(model)s: %(name)s", model=Model._description,
                                       name=rec.display_name))
        return found

    # ------------------------------------------------------------------
    # Move stock
    # ------------------------------------------------------------------

    @api.model
    def _convert_quantity(self, source, target, qty, factor):
        if source.uom_id._has_common_reference(target.uom_id):
            return source.uom_id._compute_quantity(qty, target.uom_id, round=False)
        return qty * factor

    @api.model
    def _move_stock(self, source, target, lines, factor=1.0):
        """Move quantities from ``source`` quants to ``target`` at the source's cost.

        :param lines: list of (quant, quantity in the source's unit)
        :return: list of dicts describing what was moved (for the notes)
        """
        Move = self.env["stock.move"].with_context(inventory_mode=False)
        moved = []
        for quant, qty in lines:
            if source.uom_id.is_zero(qty):
                continue
            company = quant.company_id or self.env.company
            inventory_location = (
                source.with_company(company).property_stock_inventory
                or target.with_company(company).property_stock_inventory
            )
            out_vals = quant.with_context(
                inventory_name=_("Stock moved to %s", target.display_name),
            )._get_inventory_move_values(
                qty, quant.location_id, inventory_location, package_id=quant.package_id,
            )
            out_move = Move.with_company(company).create(out_vals)
            out_move.with_context(ignore_dest_packages=True)._action_done()
            out_value = out_move.value
            target_qty = self._convert_quantity(source, target, qty, factor)
            in_vals = dict(out_vals)
            in_vals.update({
                "product_id": target.id,
                "product_uom": target.uom_id.id,
                "product_uom_qty": target_qty,
                "location_id": inventory_location.id,
                "location_dest_id": quant.location_id.id,
                "inventory_name": _("Stock moved from %s", source.display_name),
                "move_line_ids": [Command.create({
                    "product_id": target.id,
                    "product_uom_id": target.uom_id.id,
                    "quantity": target_qty,
                    "location_id": inventory_location.id,
                    "location_dest_id": quant.location_id.id,
                    "company_id": company.id,
                    "result_package_id": quant.package_id.id,
                    "owner_id": quant.owner_id.id,
                })],
            })
            in_move = Move.with_company(company).create(in_vals)
            if target.with_company(company).cost_method != "standard" and out_move.is_out:
                # The target receives the value that left the source.
                self.env["product.value"].sudo().create({
                    "move_id": in_move.id,
                    "value": out_value,
                    "company_id": company.id,
                    "description": _("Moved from %(product)s at its cost", product=source.display_name),
                })
            in_move.with_context(ignore_dest_packages=True)._action_done()
            moved.append({
                "location": quant.location_id,
                "qty": qty,
                "target_qty": target_qty,
                "value": out_value,
                "target_value": in_move.value,
                "company": company,
            })
        return moved

    # ------------------------------------------------------------------
    # Merge
    # ------------------------------------------------------------------

    @api.model
    def _merge(self, source, target, factor=1.0):
        """Repoint every repoint-class reference of ``source`` to ``target`` and
        archive it. The stock must already be moved; refuses on any blocking
        reference. Returns a summary list of strings for the notes."""
        source = source.with_context(active_test=False)
        scan = self._scan_references(source, target)
        blocking = [r for r in scan if r["category"] in (BLOCK, UNCLASSIFIED)]
        if blocking:
            raise UserError(self._blocking_message(blocking))
        summary = []
        variants, templates = self._merged_away(source)
        summary += self._merge_alt_codes(source, target)
        summary += self._merge_supplierinfo(source, target)
        dedupe = self._product_reference_dedupe_keys()
        # Alternate numbers first: a quotation line keeps its part number when
        # its product changes only if the number already belongs to the target.
        scan.sort(key=lambda r: r["model"] != "product.alt.code")
        for ref in scan:
            if ref["category"] != REPOINT:
                continue
            records = ref["records"].exists()
            if not records:
                continue
            field = records._fields[ref["field"]]
            new = target if field.comodel_name == "product.product" else target.product_tmpl_id
            old = variants if field.comodel_name == "product.product" else templates
            handler = getattr(self, "_repoint_%s" % records._name.replace(".", "_"), None)
            if handler:
                handler(records, field, old, new, factor)
            elif field.type == "many2many":
                for rec in records:
                    commands = [Command.unlink(o.id) for o in old]
                    if rec != new:
                        commands.append(Command.link(new.id))
                    rec[field.name] = commands
            elif records._name in dedupe:
                self._repoint_or_delete(records, field, new, dedupe[records._name])
            else:
                records.write({field.name: new.id})
            summary.append("%s (%s): %s" % (records._description, field.name, len(records)))
        # Archive.
        variants.write({"active": False})
        if templates:
            templates.write({"active": False})
        remaining = [
            r for r in self._scan_references(source, target) if r["category"] != HISTORY
        ]
        if remaining:
            raise UserError(_(
                "The merge left live references to the source product; nothing was changed.\n"
                "La fusion a laissé des références actives au produit source; rien n'a été modifié.\n\n%s",
                self._blocking_message(remaining, header=False),
            ))
        return summary

    def _repoint_or_delete(self, records, field, new, keys):
        Model = records.browse()
        for rec in records:
            domain = Domain(field.name, "=", new.id)
            for key in keys:
                if key in rec._fields:
                    value = rec[key]
                    domain &= Domain(key, "=", value.id if hasattr(value, "id") else value)
            if Model.with_context(active_test=False).search_count(domain, limit=1):
                rec.unlink()
            else:
                rec.write({field.name: new.id})

    def _line_conversion(self, line_uom, qty, price, source, target, factor):
        """Quantity, unit and price for a line moved from source to target."""
        if line_uom._has_common_reference(target.uom_id):
            return qty, line_uom, price
        source_qty = line_uom._compute_quantity(qty, source.uom_id, round=False)
        source_price = line_uom._compute_price(price, source.uom_id)
        return source_qty * factor, target.uom_id, source_price / factor if factor else source_price

    def _repoint_sale_order_line(self, records, field, old, new, factor):
        source = old[:1]
        for line in records:
            qty, uom, price = self._line_conversion(
                line.product_uom_id, line.product_uom_qty, line.price_unit, source, new, factor)
            line.write({
                "product_id": new.id,
                "product_uom_id": uom.id,
                "product_uom_qty": qty,
                "price_unit": price,
                "name": line.name,
                "discount": line.discount,
                "tax_ids": [Command.set(line.tax_ids.ids)],
            })

    def _repoint_purchase_order_line(self, records, field, old, new, factor):
        source = old[:1]
        for line in records:
            qty, uom, price = self._line_conversion(
                line.product_uom_id, line.product_qty, line.price_unit, source, new, factor)
            line.write({
                "product_id": new.id,
                "product_uom_id": uom.id,
                "product_qty": qty,
                "price_unit": price,
                "name": line.name,
                "discount": line.discount,
                "tax_ids": [Command.set(line.tax_ids.ids)],
            })

    def _repoint_product_pricelist_item(self, records, field, old, new, factor):
        for item in records:
            vals = {field.name: new.id}
            if field.name == "product_id":
                vals["product_tmpl_id"] = new.product_tmpl_id.id
            item.write(vals)

    def _repoint_mrp_bom(self, records, field, old, new, factor):
        for bom in records:
            if field.name == "product_id":
                bom.write({"product_id": new.id, "product_tmpl_id": new.product_tmpl_id.id})
            else:
                bom.write({"product_tmpl_id": new.id})

    def _merge_alt_codes(self, source, target):
        """The source's internal reference becomes an alternate part number of the target."""
        AltCode = self.env["product.alt.code"].sudo()
        code = source.default_code
        if not code or code.lower() == (target.default_code or "").lower():
            return []
        existing = AltCode.search([("code", "=ilike", code)])
        if existing:
            return []
        AltCode.create({
            "product_id": target.id,
            "code": code,
            "label": _("Merged product"),
            "description": source.name,
        })
        return [_("Alternate part number %s", code)]

    def _merge_supplierinfo(self, source, target):
        """Copy the source's vendor prices from vendors the target doesn't have."""
        Supplierinfo = self.env["product.supplierinfo"].sudo().with_context(active_test=False)
        variants, templates = self._merged_away(source)
        lines = Supplierinfo.search([
            "|", ("product_id", "in", variants.ids),
            "&", ("product_tmpl_id", "=", source.product_tmpl_id.id), ("product_id", "=", False),
        ])
        if not templates:
            lines = lines.filtered("product_id")
        target_vendors = Supplierinfo.search([
            ("product_tmpl_id", "=", target.product_tmpl_id.id),
            "|", ("product_id", "=", False), ("product_id", "=", target.id),
        ]).partner_id
        copied = 0
        for line in lines:
            if line.partner_id in target_vendors:
                continue
            line.copy({
                "product_tmpl_id": target.product_tmpl_id.id,
                "product_id": target.id if line.product_id else False,
            })
            copied += 1
        return [_("Vendor prices copied: %s", copied)] if copied else []

    # ------------------------------------------------------------------
    # Messages
    # ------------------------------------------------------------------

    @api.model
    def _reference_lines(self, refs, limit=20):
        lines = []
        for ref in refs:
            records = ref["records"]
            names = []
            for rec in records[:limit]:
                name = rec.display_name
                parent = next((rec[f] for f in ("order_id", "picking_id", "production_id", "bom_id",
                                                "requisition_id", "approval_request_id")
                               if f in rec._fields and rec[f]), False)
                if parent:
                    name = "%s / %s" % (parent.display_name, name)
                if "state" in rec._fields and rec.state:
                    name = "%s (%s)" % (name, dict(rec._fields["state"]._description_selection(
                        self.env)).get(rec.state, rec.state))
                names.append(name)
            more = len(records) - limit
            lines.append({
                "model": ref["model"],
                "label": "%s — %s.%s" % (records._description, ref["model"], ref["field"]),
                "category": ref["category"],
                "names": names + ([_("… and %s more", more)] if more > 0 else []),
            })
        return lines

    @api.model
    def _blocking_message(self, refs, header=True):
        text = ""
        if header:
            text = _(
                "Ce produit ne peut pas être fusionné tant que ces documents sont ouverts ou que ces "
                "références ne sont pas traitées.\n"
                "This product can't be merged while these documents are open or these references "
                "are not handled.\n\n"
            )
        for line in self._reference_lines(refs):
            text += "• %s: %s\n" % (line["label"], ", ".join(line["names"]))
        return text

    @api.model
    def _references_html(self, refs):
        if not refs:
            return False
        html = Markup("<ul>")
        for line in self._reference_lines(refs):
            tag = Markup(" <em>(%s)</em>") % _("unknown reference") if line["category"] == UNCLASSIFIED else ""
            html += Markup("<li><strong>%s</strong>%s: %s</li>") % (
                line["label"], tag, ", ".join(line["names"]))
        return html + Markup("</ul>")

    @api.model
    def _post_note(self, source, target, moved, merge_summary=None):
        user = self.env.user.name
        rows_fr = Markup("").join(
            Markup("<li>%s : %s → %s, valeur %s</li>") % (
                m["location"].display_name, m["qty"], m["target_qty"],
                m["company"].currency_id.format(m["value"]))
            for m in moved
        )
        rows_en = Markup("").join(
            Markup("<li>%s: %s → %s, value %s</li>") % (
                m["location"].display_name, m["qty"], m["target_qty"],
                m["company"].currency_id.format(m["value"]))
            for m in moved
        )
        for product, other, fr_dir, en_dir in (
            (source, target, "vers", "to"),
            (target, source, "depuis", "from"),
        ):
            body = Markup("<p><strong>Stock déplacé %s %s</strong> par %s</p><ul>%s</ul>") % (
                fr_dir, other.display_name, user, rows_fr or Markup("<li>aucun stock</li>"))
            if merge_summary is not None:
                body += Markup("<p>%s a été fusionné dans %s.</p>") % (
                    source.display_name, target.display_name)
            body += Markup("<hr/><p><strong>Stock moved %s %s</strong> by %s</p><ul>%s</ul>") % (
                en_dir, other.display_name, user, rows_en or Markup("<li>no stock</li>"))
            if merge_summary is not None:
                body += Markup("<p>%s was merged into %s.</p>") % (
                    source.display_name, target.display_name)
                if merge_summary:
                    body += Markup("<ul>%s</ul>") % Markup("").join(
                        Markup("<li>%s</li>") % escape(s) for s in merge_summary)
            product.product_tmpl_id.sudo().message_post(
                body=body, subtype_xmlid="mail.mt_note", message_type="comment")
