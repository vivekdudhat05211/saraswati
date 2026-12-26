from odoo import models


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def action_confirm(self):
        self.order_line._ie_check_split_qty()
        res = super().action_confirm()
        self._ie_notify_admins()
        return res

    def _ie_notify_admins(self):
        """Pop-up (toast) for every administrator when an order is confirmed."""
        admins = self.env.ref('base.group_system').sudo().user_ids.partner_id
        for order in self.sudo():
            pieces = sum(order.order_line.filtered(lambda l: not l.display_type).mapped('product_uom_qty'))
            message = "%s · %s · %s pcs · %s" % (
                order.name, order.partner_id.display_name, int(pieces),
                order.currency_id.format(order.amount_total))
            for partner in admins:
                self.env['bus.bus']._sendone(partner, 'simple_notification', {
                    'type': 'success',
                    'title': "Sale order confirmed",
                    'message': message,
                    'sticky': True,
                })
