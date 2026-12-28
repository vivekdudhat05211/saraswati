from odoo.fields import Command
from odoo.tests import tagged

from .common import TestVariantSplitCommon


@tagged('post_install', '-at_install')
class TestStockPicking(TestVariantSplitCommon):

    def setUp(self):
        super().setUp()
        order = self._create_order(self.shirt, [2.0, 3.0], [
            Command.create({'product_id': self.cap.id, 'product_uom_qty': 4.0})])
        order.action_confirm()
        self.picking = order.picking_ids

    def _render_delivery_slip(self):
        return self.env['ir.actions.report']._render_qweb_html('stock.report_deliveryslip', self.picking.ids)[0].decode()

    def test_delivery_slip_has_one_row_per_split_line(self):
        moves = self.picking._get_variant_report_moves()

        self.assertEqual(moves.product_id, self.shirt.product_variant_ids[0] | self.cap)
        self.assertEqual([move._get_variant_report_qty('product_uom_qty') for move in moves], [5.0, 4.0])
        self.assertIn('S / Blue × 3', self._render_delivery_slip())

    def test_delivery_slip_of_a_done_transfer_merges_the_variants(self):
        self._deliver(self.picking)

        rows = self.picking.move_line_ids._get_aggregated_product_quantities().values()

        quantities = {row['name']: row['quantity'] for row in rows}
        self.assertEqual(quantities, {'Test Shirt': 5.0, 'Test Cap': 4.0})
        self.assertIn('S / Blue × 3', self._render_delivery_slip())
