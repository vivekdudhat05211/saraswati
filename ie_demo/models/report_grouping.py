"""Printed documents show a split sale order line as ONE row (like the sale order),
while the invoice lines / stock moves stay per variant for accounting and the warehouse."""
from odoo import api, fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    def _get_move_lines_to_report(self):
        lines = super()._get_move_lines_to_report()
        return lines.filtered(lambda l: l._ie_is_group_head())


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    # display helpers for the invoice form: a split sale line shows as ONE row (like on the sale order)
    ie_group_size = fields.Integer(compute='_compute_ie_group')
    ie_hide_row = fields.Boolean(compute='_compute_ie_group')
    ie_group_qty = fields.Float(compute='_compute_ie_group')
    ie_group_amount = fields.Monetary(compute='_compute_ie_group', currency_field='currency_id')
    ie_group_title = fields.Char(compute='_compute_ie_group')
    ie_group_label = fields.Text(compute='_compute_ie_group')

    @api.depends('quantity', 'price_subtotal', 'product_id', 'sale_line_ids', 'sale_line_ids.ie_variant_split',
                 'move_id.invoice_line_ids')
    def _compute_ie_group(self):
        for line in self:
            sale_line = line.sale_line_ids[:1]
            group = line._ie_split_group() if (sale_line.ie_variant_split and line.display_type == 'product') else line
            grouped = len(group) > 1
            line.ie_group_size = len(group) if grouped else 0
            line.ie_hide_row = grouped and line != group[:1]
            line.ie_group_qty = sum(group.mapped('quantity')) if grouped else line.quantity
            line.ie_group_amount = sum(group.mapped('price_subtotal')) if grouped else line.price_subtotal
            line.ie_group_title = sale_line.product_id.product_tmpl_id.display_name if grouped else False
            names = {i['product_id']: i['name'] for i in (sale_line.ie_variant_split or [])}
            line.ie_group_label = '\n'.join(
                '%s × %g' % (names.get(l.product_id.id, l.product_id.display_name), l.quantity) for l in group
            ) if grouped else False

    def _ie_split_group(self):
        """Invoice lines that come from the same split sale order line (self included)."""
        self.ensure_one()
        sale_line = self.sale_line_ids[:1]
        if self.display_type != 'product' or not sale_line.ie_variant_split:
            return self
        return self.move_id.invoice_line_ids.filtered(
            lambda l: l.display_type == 'product' and l.sale_line_ids[:1] == sale_line).sorted(lambda l: (l.sequence, l.id))

    def _ie_is_group_head(self):
        self.ensure_one()
        return self == self._ie_split_group()[:1]

    def _ie_report_name(self):
        self.ensure_one()
        group = self._ie_split_group()
        if len(group) > 1 or self.sale_line_ids[:1].ie_variant_split:
            return self.sale_line_ids[:1].name
        return self.name

    def _ie_report_qty(self):
        self.ensure_one()
        return sum(self._ie_split_group().mapped('quantity'))

    def _ie_report_amount(self, field_name):
        self.ensure_one()
        return sum(self._ie_split_group().mapped(field_name))


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _ie_report_moves(self):
        """Moves for the delivery slip: one per split sale order line."""
        self.ensure_one()
        moves = self.move_ids.filtered(lambda m: m.product_uom_qty)
        return moves.filtered(lambda m: m._ie_is_group_head())


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _ie_split_moves(self):
        self.ensure_one()
        line = self.sale_line_id
        if not line.ie_variant_split:
            return self
        return self.picking_id.move_ids.filtered(
            lambda m: m.sale_line_id == line and m.product_uom_qty).sorted('id')

    def _ie_is_group_head(self):
        self.ensure_one()
        return self == self._ie_split_moves()[:1]

    def _ie_report_name(self):
        self.ensure_one()
        group = self._ie_split_moves()
        if self.sale_line_id.ie_variant_split:
            return self.sale_line_id.name
        return self.product_id.display_name

    def _ie_report_qty(self, field_name):
        self.ensure_one()
        return sum(self._ie_split_moves().mapped(field_name))


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    def _get_aggregated_product_quantities(self, **kwargs):
        result = super()._get_aggregated_product_quantities(**kwargs)
        sale_lines = {}
        for move in (self.move_id | self.picking_id.move_ids):
            if move.sale_line_id.ie_variant_split:
                sale_lines[move.product_id.id] = move.sale_line_id
        if not sale_lines:
            return result
        merged, heads, parts = {}, {}, {}
        for key, vals in result.items():
            sale_line = sale_lines.get(vals['product'].id)
            if not sale_line:
                merged[key] = vals
                continue
            names = {i['product_id']: i['name'] for i in sale_line.ie_variant_split}
            parts.setdefault(sale_line.id, []).append(
                '%s × %g' % (names.get(vals['product'].id, vals['product'].display_name), vals['quantity']))
            if sale_line.id not in heads:
                head = dict(vals)
                head['name'] = sale_line.product_id.product_tmpl_id.display_name
                heads[sale_line.id] = head
                merged[key] = head
            else:
                head = heads[sale_line.id]
                for field in ('quantity', 'packaging_quantity', 'qty_ordered', 'packaging_qty_ordered'):
                    head[field] += vals[field]
        for sale_line_id, head in heads.items():
            head['description'] = '\n'.join(parts[sale_line_id])
        return merged
