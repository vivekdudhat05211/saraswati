from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import float_compare


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # [{'product_id': int, 'name': 'M / Black', 'qty': 5.0}, ...]  - set by the multi-variant popup.
    # The quotation keeps ONE line for the product; the split is shown to the salesperson and the
    # customer, and the line is split into one line per variant when the order is confirmed so that
    # stock, delivery and invoicing keep working per variant.
    ie_variant_split = fields.Json(string='Variant split', copy=False)
    ie_variant_summary = fields.Char(string='Variants', compute='_compute_ie_variant_summary')

    @api.depends('ie_variant_split')
    def _compute_ie_variant_summary(self):
        for line in self:
            line.ie_variant_summary = line._ie_split_text(', ')

    def _ie_split_text(self, sep):
        self.ensure_one()
        return sep.join(
            '%s × %g' % (item['name'], item['qty']) for item in (self.ie_variant_split or []))

    @api.depends('ie_variant_split')
    def _compute_name(self):
        super()._compute_name()
        for line in self.filtered(lambda l: l.ie_variant_split and l.product_id):
            line.name = '%s\n%s' % (line.product_id.product_tmpl_id.display_name, line._ie_split_text('\n'))

    @api.onchange('product_id')
    def _onchange_product_id_clear_variant_split(self):
        # a split only makes sense for the variants it was entered for
        items = self.ie_variant_split or []
        if items and self.product_id.id != items[0]['product_id']:
            self.ie_variant_split = False

    # ---- keep ONE line from quotation to invoice; only the delivery is split per variant ----

    def _ie_split_product_ids(self):
        self.ensure_one()
        return [item['product_id'] for item in (self.ie_variant_split or [])]

    def _ie_check_split_qty(self):
        for line in self.filtered(lambda l: l.ie_variant_split and not l.display_type):
            total = sum(item['qty'] for item in line.ie_variant_split)
            if float_compare(total, line.product_uom_qty, precision_rounding=line.product_uom_id.rounding or 0.01):
                raise UserError(_(
                    'The quantity of "%(product)s" (%(qty)g) does not match its variant split (%(split)s). '
                    'Remove the line and add it again.',
                    product=line.product_id.display_name, qty=line.product_uom_qty, split=line._ie_split_text(', ')))

    def _create_procurements(self, product_qty, procurement_uom, values):
        """Delivery: one procurement (-> one stock move) per variant of the split."""
        self.ensure_one()
        if not self.ie_variant_split:
            return super()._create_procurements(product_qty, procurement_uom, values)
        total = sum(item['qty'] for item in self.ie_variant_split) or 1.0
        procurements = []
        for item in self.ie_variant_split:
            product = self.env['product.product'].browse(item['product_id'])
            procurements.append(self.env['stock.rule'].Procurement(
                product, item['qty'] * product_qty / total, procurement_uom, self._get_location_final(),
                product.display_name, self.order_id.name, self.order_id.company_id, values))
        return procurements

    def _get_outgoing_incoming_moves(self, strict=True):
        """Same as sale_stock, but the moves of every variant of the split count for the line
        (delivered quantity, quantity already procured, returns)."""
        split_lines = self.filtered('ie_variant_split')
        if not split_lines:
            return super()._get_outgoing_incoming_moves(strict=strict)
        self.ensure_one()
        outgoing, incoming = self.env['stock.move'], self.env['stock.move']
        products = self.env['product.product'].browse(self._ie_split_product_ids()) | self.product_id
        for product in products:
            # standard selection logic, applied to the moves of one variant at a time
            out, inc = self._ie_standard_moves(self.move_ids.filtered(lambda m, p=product: m.product_id == p), strict)
            outgoing |= out
            incoming |= inc
        return outgoing, incoming

    def _ie_standard_moves(self, moves, strict):
        """Standard sale_stock selection logic applied to a given set of moves."""
        outgoing_ids, incoming_ids = set(), set()
        moves = moves.filtered(lambda r: r.state != 'cancel' and r.location_dest_usage != 'inventory')
        triggering_rule_ids = []
        if moves and not strict:
            seen_wh_ids = set()
            for move in moves.sorted('id'):
                if move.warehouse_id.id not in seen_wh_ids and move.rule_id:
                    triggering_rule_ids.append(move.rule_id.id)
                    seen_wh_ids.add(move.warehouse_id.id)
        if self.env.context.get('accrual_entry_date'):
            accrual_date = fields.Date.from_string(self.env.context['accrual_entry_date'])
            moves = moves.filtered(lambda r: fields.Date.context_today(r, r.date) <= accrual_date)
        for move in moves:
            if not move._is_dropshipped_returned() and (
                (strict and move.location_dest_id._is_outgoing()) or (
                    not strict and move.rule_id.id in triggering_rule_ids and
                    (move.location_final_id or move.location_dest_id)._is_outgoing())):
                if not move.origin_returned_move_id or (move.origin_returned_move_id and move.to_refund):
                    outgoing_ids.add(move.id)
            elif move.to_refund and (
                (strict and move._is_incoming() or move.location_id._is_outgoing()) or (
                    not strict and move.rule_id.id in triggering_rule_ids and
                    (move.location_final_id or move.location_dest_id).usage == 'internal')):
                incoming_ids.add(move.id)
        return self.env['stock.move'].browse(outgoing_ids), self.env['stock.move'].browse(incoming_ids)

    def _prepare_invoice_lines_vals_list(self, **optional_values):
        """Quotation / order = ONE line; invoice = one line per variant, all linked to that sale line,
        so sales analysis, taxes and stock valuation are booked on the real variants."""
        self.ensure_one()
        if not self.ie_variant_split:
            return super()._prepare_invoice_lines_vals_list(**optional_values)
        vals_list = []
        by_delivery = self.product_id.invoice_policy == 'delivery'
        outgoing, incoming = self._get_outgoing_incoming_moves()
        for item in self.ie_variant_split:
            product = self.env['product.product'].browse(item['product_id'])
            if by_delivery:
                done = sum(m.quantity for m in outgoing if m.product_id == product and m.state == 'done')
                back = sum(m.quantity for m in incoming if m.product_id == product and m.state == 'done')
                base = done - back
            else:
                base = item['qty']
            invoiced = sum(
                l.quantity if l.move_id.move_type == 'out_invoice' else -l.quantity
                for l in self.invoice_lines
                if l.product_id == product and l.move_id.state != 'cancel')
            qty = base - invoiced
            if qty <= 0:
                continue
            vals = self._prepare_invoice_line(**optional_values)
            vals.update(product_id=product.id, quantity=qty, name=product.display_name)
            vals_list.append(vals)
        return vals_list
