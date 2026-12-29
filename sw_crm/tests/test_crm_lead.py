from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged

from .common import TestCrmLeadCommon


@tagged('post_install', '-at_install')
class TestCrmLead(TestCrmLeadCommon):

    def _create_rfq(self, lead):
        return self.env['purchase.order'].browse(lead.action_new_rfq()['res_id'])

    def test_new_rfq_is_in_the_currency_of_the_vendor(self):
        currency = self.env['res.currency'].create({
            'name': 'TST', 'symbol': 'T', 'rate_ids': [Command.create({'name': '2020-01-01', 'rate': 0.5})]})
        self.vendor.property_purchase_currency_id = currency
        lead = self._create_lead([
            {'product_id': self.socks.id}, {'product_id': self.socks.id, 'price_unit': 10.0}])

        rfq = self._create_rfq(lead)

        self.assertEqual(rfq.currency_id, currency)
        self.assertEqual(rfq.order_line.mapped('price_unit'), [1.5, 5.0])

    def test_new_rfq_has_the_customer_and_the_products(self):
        lead = self._create_lead([
            {'display_type': 'line_section', 'name': 'Summer'},
            {'product_id': self.jeans.id, 'product_qty': 60.0},
            {'product_id': self.socks.id, 'product_qty': 4.0, 'price_unit': 2.5, 'name': 'Special socks'},
        ])

        rfq = self._create_rfq(lead)

        self.assertEqual((rfq.partner_id, rfq.opportunity_id, rfq.origin), (self.vendor, lead, 'Test Lead'))
        self.assertRecordValues(rfq.order_line, [
            {'display_type': 'line_section', 'name': 'Summer', 'product_id': False, 'product_qty': 0.0, 'price_unit': 0.0},
            {'display_type': False, 'name': 'Test Jeans', 'product_id': self.jeans.id, 'product_qty': 60.0, 'price_unit': 12.0},
            {'display_type': False, 'name': 'Special socks', 'product_id': self.socks.id, 'product_qty': 4.0, 'price_unit': 2.5},
        ])

    def test_new_rfq_without_products_opens_an_empty_rfq(self):
        action = self._create_lead().action_new_rfq()

        self.assertFalse(action['res_id'])
        self.assertEqual(action['context']['default_partner_id'], self.vendor.id)

    def test_new_rfq_creates_the_customer_typed_on_the_lead(self):
        lead = self._create_lead([{'product_id': self.socks.id}], partner_id=False, partner_name='Test Typed Company')

        rfq = self._create_rfq(lead)

        self.assertEqual(rfq.partner_id.name, 'Test Typed Company')
        self.assertEqual(lead.partner_id, rfq.partner_id)

    def test_new_rfq_needs_a_customer(self):
        lead = self._create_lead([{'product_id': self.socks.id}], partner_id=False)

        with self.assertRaises(UserError):
            lead.action_new_rfq()

    def test_confirming_the_purchase_order_wins_the_lead(self):
        lead = self._create_lead([{'product_id': self.socks.id}])

        self._create_rfq(lead).button_confirm()

        self.assertEqual(lead.probability, 100)
        self.assertEqual(lead.purchase_order_count, 1)

    def test_confirming_the_purchase_order_posts_a_formatted_message(self):
        self.vendor.name = 'Test <i>Vendor</i>'
        lead = self._create_lead([{'product_id': self.socks.id}])
        rfq = self._create_rfq(lead)

        rfq.button_confirm()

        self.assertIn(
            'Purchase order <b>%s</b> confirmed with Test &lt;i&gt;Vendor&lt;/i&gt;.' % rfq.name,
            ''.join(lead.message_ids.mapped('body')))

    def test_merging_leads_keeps_all_the_products(self):
        leads = self._create_lead([{'product_id': self.jeans.id}]) | self._create_lead([{'product_id': self.socks.id}])

        self.assertEqual(leads.merge_opportunity().product_line_ids.product_id, self.jeans | self.socks)
