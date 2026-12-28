from odoo.fields import Command
from odoo.tests.common import TransactionCase


class TestVariantSplitCommon(TransactionCase):
    """Shared fixtures: a product with four variants (S / M x Red / Blue) and sale orders with one split line."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.customer = cls.env['res.partner'].create({'name': 'Test Customer'})
        cls.attributes = cls.env['product.attribute'].create([
            {'name': name, 'value_ids': [Command.create({'name': value}) for value in values]}
            for name, values in (('Test Size', ('S', 'M')), ('Test Colour', ('Red', 'Blue')))
        ])
        cls.shirt = cls._create_product_template('Test Shirt', 'order')
        cls.kurti = cls._create_product_template('Test Kurti', 'delivery')
        cls.cap = cls.env['product.product'].create({
            'name': 'Test Cap', 'invoice_policy': 'order', 'list_price': 5.0, 'taxes_id': [Command.clear()]})

    @classmethod
    def _create_product_template(cls, name, invoice_policy):
        return cls.env['product.template'].create({
            'name': name,
            'is_storable': True,
            'invoice_policy': invoice_policy,
            'list_price': 20.0,
            'taxes_id': [Command.clear()],
            'attribute_line_ids': [
                Command.create({'attribute_id': attribute.id, 'value_ids': [Command.set(attribute.value_ids.ids)]})
                for attribute in cls.attributes
            ],
        })

    def _get_split(self, template, quantities):
        return [
            {
                'product_id': product.id,
                'name': ' / '.join(product.product_template_attribute_value_ids.mapped('name')),
                'qty': qty,
            }
            for product, qty in zip(template.product_variant_ids, quantities) if qty
        ]

    def _create_order(self, template, quantities, extra_lines=()):
        split = self._get_split(template, quantities)
        return self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [
                Command.create({
                    'product_id': split[0]['product_id'],
                    'product_uom_qty': sum(quantities),
                    'variant_split': split,
                }),
                *extra_lines,
            ],
        })

    def _deliver(self, picking, quantities=None):
        """Validate a transfer, with the given quantity per variant (default: everything)."""
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty if quantities is None else quantities.get(move.product_id, 0.0)
            move.picked = True
        picking.with_context(skip_backorder=True).button_validate()
