from odoo.fields import Command
from odoo.tests import tagged

from .common import TestVariantSplitCommon


@tagged('post_install', '-at_install')
class TestAccountMove(TestVariantSplitCommon):

    def _get_invoiced_quantities(self, invoice):
        return {line.product_id: line.quantity for line in invoice.invoice_line_ids}

    def test_ordered_quantities_are_invoiced_per_variant(self):
        order = self._create_order(self.shirt, [2.0, 3.0])
        order.action_confirm()

        invoice = order._create_invoices()

        self.assertEqual(
            self._get_invoiced_quantities(invoice), dict(zip(self.shirt.product_variant_ids[:2], (2.0, 3.0))))
        self.assertEqual(order.order_line.qty_invoiced, 5.0)

    def test_only_delivered_quantities_that_are_not_invoiced_yet_are_invoiced(self):
        order = self._create_order(self.kurti, [2.0, 3.0])
        order.action_confirm()
        small_red, small_blue = self.kurti.product_variant_ids[:2]

        self._deliver(order.picking_ids, {small_red: 2.0, small_blue: 1.0})
        first_invoice = order._create_invoices()
        self._deliver(order.picking_ids.filtered(lambda p: p.state != 'done'))
        second_invoice = order._create_invoices()

        self.assertEqual(self._get_invoiced_quantities(first_invoice), {small_red: 2.0, small_blue: 1.0})
        self.assertEqual(self._get_invoiced_quantities(second_invoice), {small_blue: 2.0})

    def test_split_line_is_shown_as_one_row(self):
        order = self._create_order(self.shirt, [2.0, 3.0], [
            Command.create({'product_id': self.cap.id, 'product_uom_qty': 4.0})])
        order.action_confirm()
        invoice = order._create_invoices()
        first, second, cap = invoice.invoice_line_ids

        self.assertEqual(invoice._get_move_lines_to_report(), first | cap)
        self.assertEqual((first | second | cap).mapped('variant_group_hidden'), [False, True, False])
        self.assertEqual((first.variant_group_size, first.variant_group_qty, first.variant_group_amount), (2, 5.0, 100.0))
        self.assertEqual(first.variant_group_title, 'Test Shirt')
        self.assertEqual(first.variant_group_label, 'S / Red × 2\nS / Blue × 3')
        self.assertEqual((cap.variant_group_size, cap.variant_group_qty, cap.variant_group_amount), (0, 4.0, 20.0))

    def test_invoice_prints_the_total_of_the_variants(self):
        order = self._create_order(self.shirt, [2.0, 3.0])
        order.action_confirm()
        invoice = order._create_invoices()

        html = self.env['ir.actions.report']._render_qweb_html('account.report_invoice', invoice.ids)[0].decode()

        self.assertIn('S / Blue × 3', html)
        self.assertIn('5.00', html)
        self.assertNotIn('Test Shirt (S, Blue)', html)
