from odoo import models

AGGREGATED_QTY_FIELDS = ('quantity', 'packaging_quantity', 'qty_ordered', 'packaging_qty_ordered')


class StockMoveLine(models.Model):
    _inherit = 'stock.move.line'

    def _get_aggregated_product_quantities(self, **kwargs):
        """Delivery slip of a done transfer: merge the variants of a split sale order line in one row."""
        result = super()._get_aggregated_product_quantities(**kwargs)
        moves = self.move_id | self.picking_id.move_ids
        names_by_sale_line = {line: line._get_variant_names() for line in moves.sale_line_id.filtered('variant_split')}
        if not names_by_sale_line:
            return result

        split_lines = {
            move.product_id: move.sale_line_id for move in moves if move.sale_line_id in names_by_sale_line}
        merged, rows = {}, {}
        for key, vals in result.items():
            product = vals['product']
            sale_line = split_lines.get(product)
            if not sale_line:
                merged[key] = vals
                continue

            name = names_by_sale_line[sale_line].get(product.id, product.display_name)
            label = sale_line._format_variant_qty(name, vals['quantity'])
            row = rows.get(sale_line)
            if row:
                row['description'] += '\n' + label
                for field in AGGREGATED_QTY_FIELDS:
                    row[field] += vals[field]
            else:
                title = sale_line.product_id.product_tmpl_id.display_name
                merged[key] = rows[sale_line] = {**vals, 'name': title, 'description': label}
        return merged
