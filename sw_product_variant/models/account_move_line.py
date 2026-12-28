from odoo import api, fields, models


class AccountMoveLine(models.Model):
    """Printed documents show a split sale order line as ONE row (like the sale order),
    while the invoice lines / stock moves stay per variant for accounting and the warehouse."""
    _inherit = 'account.move.line'

    # display helpers for the invoice form: a split sale line shows as ONE row (like on the sale order)
    variant_group_size = fields.Integer(compute='_compute_variant_group')
    variant_group_hidden = fields.Boolean(compute='_compute_variant_group')
    variant_group_qty = fields.Float(compute='_compute_variant_group')
    variant_group_amount = fields.Monetary(compute='_compute_variant_group', currency_field='currency_id')
    variant_group_title = fields.Char(compute='_compute_variant_group')
    variant_group_label = fields.Text(compute='_compute_variant_group')

    @api.depends('quantity', 'price_subtotal', 'product_id', 'sale_line_ids', 'sale_line_ids.variant_split',
                 'move_id.invoice_line_ids')
    def _compute_variant_group(self):
        groups = self._get_variant_groups()
        values_by_group = {group: group._get_variant_group_values() for group in set(groups.values())}
        for line, group in groups.items():
            line.update({'variant_group_hidden': line != group[:1], **values_by_group[group]})

    def _get_variant_groups(self):
        """{line: invoice lines that come from the same split sale order line (itself included)}"""
        groups = {line: line for line in self}
        for move in self.move_id:
            product_lines = move.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
            for sale_line, group in product_lines.grouped(lambda l: l.sale_line_ids[:1]).items():
                if sale_line.variant_split:
                    group = group.sorted(lambda l: (l.sequence, l.id))
                    groups.update((line, group) for line in group if line in groups)
        return groups

    def _get_variant_group_values(self):
        """Values shown on the row of the group formed by these lines."""
        values = {
            'variant_group_size': 0,
            'variant_group_qty': sum(self.mapped('quantity')),
            'variant_group_amount': sum(self.mapped('price_subtotal')),
            'variant_group_title': False,
            'variant_group_label': False,
        }
        if len(self) > 1:
            sale_line = self[0].sale_line_ids[:1]
            names = sale_line._get_variant_names()
            values.update({
                'variant_group_size': len(self),
                'variant_group_title': sale_line.product_id.product_tmpl_id.display_name,
                'variant_group_label': '\n'.join(
                    sale_line._format_variant_qty(names.get(line.product_id.id, line.product_id.display_name), line.quantity)
                    for line in self),
            })
        return values

    def _get_variant_report_name(self):
        self.ensure_one()
        sale_line = self.sale_line_ids[:1]
        return sale_line.name if sale_line.variant_split else self.name

    def _get_variant_report_amount(self, field_name):
        self.ensure_one()
        return sum(self._get_variant_groups()[self].mapped(field_name))
