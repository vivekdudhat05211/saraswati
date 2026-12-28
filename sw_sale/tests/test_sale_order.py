from unittest.mock import patch

from odoo.fields import Command
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestSaleOrder(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.product = cls.env['product.product'].create({'name': 'Test Product', 'list_price': 10.0})
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.env['res.partner'].create({'name': 'Test Customer'}).id,
            'order_line': [
                Command.create({'display_type': 'line_section', 'name': 'Section'}),
                Command.create({'product_id': cls.product.id, 'product_uom_qty': 3.0}),
            ],
        })

    def test_every_admin_gets_a_popup_when_an_order_is_confirmed(self):
        sent = []

        def _sendone(bus, target, notification_type, message):
            if notification_type == 'simple_notification':
                sent.append((target, message))

        with patch.object(self.env.registry['bus.bus'], '_sendone', _sendone):
            self.order.action_confirm()

        self.assertEqual([target for target, _message in sent], list(self.env.ref('base.group_system').user_ids.partner_id))
        self.assertIn('%s · Test Customer · 3 pcs' % self.order.name, sent[0][1]['message'])

    def test_admin_gets_a_todo_when_an_order_is_confirmed(self):
        self.order.action_confirm()

        self.assertIn('Release delivery for this order', self.order.activity_ids.mapped('summary'))
