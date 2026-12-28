from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import TestVariantSplitCommon


@tagged('post_install', '-at_install')
class TestSaleOrderLine(TestVariantSplitCommon):

    def test_description_lists_the_variants(self):
        line = self._create_order(self.shirt, [2.0, 0.0, 1.5]).order_line

        self.assertEqual(line.name, 'Test Shirt\nS / Red × 2\nM / Red × 1.5')
        self.assertEqual(line.variant_summary, 'S / Red × 2, M / Red × 1.5')

    def test_split_is_cleared_when_the_product_changes(self):
        line = self._create_order(self.shirt, [2.0, 3.0]).order_line
        edited_line = line.new({'product_id': self.cap.id, 'variant_split': line.variant_split})

        edited_line._onchange_product_id_clear_variant_split()

        self.assertFalse(edited_line.variant_split)

    def test_confirm_is_blocked_when_the_quantity_does_not_match_the_split(self):
        order = self._create_order(self.shirt, [2.0, 3.0])
        order.order_line.product_uom_qty = 9.0

        with self.assertRaises(UserError):
            order.action_confirm()

    def test_confirm_creates_one_move_per_variant(self):
        order = self._create_order(self.shirt, [2.0, 3.0, 0.0, 5.0])
        order.action_confirm()

        self.assertEqual(len(order.order_line), 1)
        self.assertEqual(
            {move.product_id: move.product_uom_qty for move in order.picking_ids.move_ids},
            dict(zip(self.shirt.product_variant_ids[:2] | self.shirt.product_variant_ids[3], (2.0, 3.0, 5.0))))

    def test_delivered_quantity_counts_every_variant(self):
        order = self._create_order(self.shirt, [2.0, 3.0])
        order.action_confirm()
        small_red, small_blue = self.shirt.product_variant_ids[:2]

        self._deliver(order.picking_ids, {small_red: 2.0, small_blue: 1.0})

        self.assertEqual(order.order_line.qty_delivered, 3.0)

    def test_increasing_the_quantity_after_confirm_only_procures_the_difference(self):
        order = self._create_order(self.shirt, [2.0, 2.0])
        order.action_confirm()

        order.order_line.product_uom_qty = 6.0

        self.assertEqual(sum(order.picking_ids.move_ids.mapped('product_uom_qty')), 6.0)
