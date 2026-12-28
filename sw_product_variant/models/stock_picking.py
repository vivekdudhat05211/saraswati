from odoo import models


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _get_variant_report_moves(self):
        """Moves for the delivery slip: one per split sale order line."""
        self.ensure_one()
        moves = self.move_ids.filtered('product_uom_qty')
        first_moves = {
            sale_line: group.sorted('id')[:1]
            for sale_line, group in moves.grouped('sale_line_id').items()
            if sale_line.variant_split
        }
        return moves.filtered(lambda move: move == first_moves.get(move.sale_line_id, move))
