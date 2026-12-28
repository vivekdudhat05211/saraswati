from odoo.tests import tagged

from .common import TestCrmLeadCommon


@tagged('post_install', '-at_install')
class TestCrmLeadLine(TestCrmLeadCommon):

    def test_price_is_the_vendor_price_for_the_quantity(self):
        line = self._create_lead([{'product_id': self.jeans.id, 'product_qty': 5.0}]).product_line_ids
        self.assertEqual((line.price_unit, line.price_subtotal), (15.0, 75.0))

        line.product_qty = 50.0

        self.assertEqual((line.price_unit, line.price_subtotal), (12.0, 600.0))

    def test_price_is_the_cost_without_a_vendor_price(self):
        line = self._create_lead([{'product_id': self.socks.id}]).product_line_ids

        self.assertEqual(line.price_unit, 3.0)

    def test_price_typed_by_the_user_is_kept(self):
        line = self._create_lead([{'product_id': self.jeans.id, 'price_unit': 9.5}]).product_line_ids

        line.product_qty = 50.0

        self.assertEqual(line.price_unit, 9.5)

    def test_popup_shows_purchase_prices(self):
        currency = self.env.company.currency_id
        ProductTemplate = self.env['product.template']

        price, _rule = ProductTemplate._get_configurator_display_price(
            self.jeans, quantity=50.0, currency=currency, lead_vendor_id=self.vendor.id)

        self.assertEqual(price, 12.0)
