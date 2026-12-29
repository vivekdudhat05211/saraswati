from collections import defaultdict

from odoo import api, fields, models, _
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # [{'product_id': int, 'name': 'M / Black', 'qty': 5.0}, ...]  - set by the multi-variant popup.
    # The quotation, the order and the printed documents keep ONE line for the product; stock moves and
    # invoice lines are created per variant, so stock, delivery and accounting work on the real variants.
    variant_split = fields.Json(string='Variant split', copy=False)
    variant_summary = fields.Char(string='Variants', compute='_compute_variant_summary')

    @api.depends('variant_split')
    def _compute_variant_summary(self):
        for line in self:
            line.variant_summary = line._get_variant_split_text(', ')

    @api.depends('variant_split')
    def _compute_name(self):
        super()._compute_name()
        for line in self.filtered(lambda l: l.variant_split and l.product_id):
            line.name = '%s\n%s' % (line.product_id.product_tmpl_id.display_name, line._get_variant_split_text('\n'))

    @api.onchange('product_id')
    def _onchange_product_id_clear_variant_split(self):
        # a split only makes sense for the variants it was entered for
        items = self.variant_split or []
        if items and self.product_id.id != items[0]['product_id']:
            self.variant_split = False

    #region Variant split

    @staticmethod
    def _format_variant_qty(name, qty):
        return '%s × %g' % (name, qty)

    def _get_variant_split_text(self, sep):
        self.ensure_one()
        return sep.join(self._format_variant_qty(item['name'], item['qty']) for item in self.variant_split or [])

    def _get_variant_names(self):
        """{product id: name of the variant in the split}"""
        self.ensure_one()
        return {item['product_id']: item['name'] for item in self.variant_split or []}

    def _get_variant_split_products(self):
        self.ensure_one()
        return self.env['product.product'].browse([item['product_id'] for item in self.variant_split or []])

    def _check_variant_split_qty(self):
        for line in self.filtered(lambda l: l.variant_split and not l.display_type):
            total = sum(item['qty'] for item in line.variant_split)
            if float_compare(total, line.product_uom_qty, precision_rounding=line.product_uom_id.rounding or 0.01):
                raise UserError(_(
                    'The quantity of "%(product)s" (%(qty)g) does not match its variant split (%(split)s). '
                    'Remove the line and add it again.',
                    product=line.product_id.display_name, qty=line.product_uom_qty, split=line._get_variant_split_text(', ')))

    #endregion

    #region Delivery: one stock move per variant

    def _create_procurements(self, product_qty, procurement_uom, values):
        """One procurement (-> one stock move) per variant of the split."""
        self.ensure_one()
        if not self.variant_split:
            return super()._create_procurements(product_qty, procurement_uom, values)

        order = self.order_id
        location = self._get_location_final()
        total = sum(item['qty'] for item in self.variant_split) or 1.0
        return [
            self.env['stock.rule'].Procurement(
                product, item['qty'] * product_qty / total, procurement_uom, location,
                product.display_name, order.name, order.company_id, values)
            for product, item in zip(self._get_variant_split_products(), self.variant_split)
        ]

    def _get_outgoing_incoming_moves(self, strict=True):
        """Same as sale_stock, but the moves of every variant of the split count for the line
        (delivered quantity, quantity already procured, returns)."""
        if not any(line.variant_split for line in self):
            return super()._get_outgoing_incoming_moves(strict=strict)

        self.ensure_one()
        outgoing = incoming = self.env['stock.move']
        moves_by_product = self.move_ids.grouped('product_id')
        for product in self._get_variant_split_products() | self.product_id:
            if product in moves_by_product:
                product_outgoing, product_incoming = self._filter_outgoing_incoming_moves(moves_by_product[product], strict)
                outgoing |= product_outgoing
                incoming |= product_incoming
        return outgoing, incoming

    def _filter_outgoing_incoming_moves(self, moves, strict):
        """Copy of the selection logic of sale_stock (`_get_outgoing_incoming_moves`), which only looks at
        the product of the line, for the moves of one variant. Keep it in line with the standard."""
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
                if not move.origin_returned_move_id or move.to_refund:
                    outgoing_ids.add(move.id)
            elif move.to_refund and (
                (strict and move._is_incoming() or move.location_id._is_outgoing()) or (
                    not strict and move.rule_id.id in triggering_rule_ids and
                    (move.location_final_id or move.location_dest_id).usage == 'internal')):
                incoming_ids.add(move.id)
        return self.env['stock.move'].browse(outgoing_ids), self.env['stock.move'].browse(incoming_ids)

    #endregion

    #region Invoicing: one invoice line per variant

    def _prepare_invoice_lines_vals_list(self, **optional_values):
        """Quotation / order = ONE line; invoice = one line per variant, all linked to that sale line,
        so sales analysis, taxes and stock valuation are booked on the real variants. A returned variant
        has a negative quantity: it is deducted from the invoice, or makes a credit note."""
        self.ensure_one()
        if not self.variant_split:
            return super()._prepare_invoice_lines_vals_list(**optional_values)

        qty_to_invoice = self._get_variant_qty_to_invoice()
        return [
            {
                **self._prepare_invoice_line(**optional_values),
                'product_id': product.id,
                'quantity': qty_to_invoice[product],
                'name': product.display_name,
            }
            for product in self._get_variant_split_products()
            if not float_is_zero(qty_to_invoice[product], precision_rounding=self.product_uom_id.rounding or 0.01)
        ]

    def _get_variant_qty_to_invoice(self):
        """{variant: ordered or delivered quantity (invoicing policy) that is not invoiced yet}"""
        self.ensure_one()
        if self.product_id.invoice_policy == 'delivery':
            outgoing, incoming = self._get_outgoing_incoming_moves()
            delivered, returned = outgoing._get_done_qty_by_product(), incoming._get_done_qty_by_product()
            base = {product: delivered[product] - returned[product] for product in self._get_variant_split_products()}
        else:
            base = {
                product: item['qty'] for product, item in zip(self._get_variant_split_products(), self.variant_split)}

        invoiced = defaultdict(float)
        for line in self.invoice_lines.filtered(lambda l: l.move_id.state != 'cancel'):
            invoiced[line.product_id] += line.quantity if line.move_id.move_type == 'out_invoice' else -line.quantity
        return {product: qty - invoiced[product] for product, qty in base.items()}

    #endregion
