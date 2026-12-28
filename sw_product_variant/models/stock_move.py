from collections import defaultdict

from odoo import models


class StockMove(models.Model):
    _inherit = 'stock.move'

    def _get_variant_moves(self):
        """Moves of the transfer that come from the same split sale order line (itself included)."""
        self.ensure_one()
        sale_line = self.sale_line_id
        if not sale_line.variant_split:
            return self
        return self.picking_id.move_ids.filtered(lambda m: m.sale_line_id == sale_line and m.product_uom_qty)

    def _get_variant_report_qty(self, field_name):
        self.ensure_one()
        return sum(self._get_variant_moves().mapped(field_name))

    def _get_done_qty_by_product(self):
        quantities = defaultdict(float)
        for move in self.filtered(lambda m: m.state == 'done'):
            quantities[move.product_id] += move.quantity
        return quantities
