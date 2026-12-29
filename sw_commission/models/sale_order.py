from odoo import fields, models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    commission_line_ids = fields.One2many('salesperson.commission.line', 'order_id', string='Commission Lines')

    def write(self, vals):
        res = super().write(vals)
        if not {'state', 'user_id', 'date_order'}.isdisjoint(vals):
            self._update_salesperson_commission()
        return res

    def _update_salesperson_commission(self):
        """Put the confirmed orders in the commission of their salesperson and month, and take them out of
        the one they were in before."""
        Commission = self.env['salesperson.commission'].sudo()
        orders = self.sudo()
        commissions = orders.commission_line_ids.commission_id
        for order in orders.filtered(lambda o: o.state == 'sale' and o.user_id):
            employee = self.env['hr.employee'].sudo().search([
                ('user_id', '=', order.user_id.id), ('company_id', '=', order.company_id.id)], limit=1)
            if employee:
                month = Commission._get_local_date(employee, order.date_order).replace(day=1)
                commissions |= Commission._get_or_create(employee, month)
        commissions._update_orders()
