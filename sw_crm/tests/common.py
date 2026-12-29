from odoo.fields import Command
from odoo.tests.common import TransactionCase


class TestCrmLeadCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor = cls.env['res.partner'].create({
            'name': 'Test Vendor', 'property_purchase_currency_id': cls.env.company.currency_id.id})
        cls.jeans, cls.socks = cls.env['product.product'].create([
            {
                'name': 'Test Jeans',
                'standard_price': 20.0,
                'supplier_taxes_id': [Command.clear()],
                'seller_ids': [
                    Command.create({'partner_id': cls.vendor.id, 'price': 15.0, 'min_qty': 0}),
                    Command.create({'partner_id': cls.vendor.id, 'price': 12.0, 'min_qty': 50}),
                ],
            },
            {'name': 'Test Socks', 'standard_price': 3.0, 'supplier_taxes_id': [Command.clear()]},
        ])

    def _create_lead(self, lines=(), **values):
        return self.env['crm.lead'].create({
            'name': 'Test Lead',
            'type': 'opportunity',
            'partner_id': self.vendor.id,
            'product_line_ids': [Command.create(line) for line in lines],
            **values,
        })
