from datetime import date

from odoo.exceptions import UserError
from odoo.fields import Command
from odoo.tests import tagged

from .common import TestCommissionCommon


@tagged('post_install', '-at_install')
class TestPayslipCommission(TestCommissionCommon):

    def test_commission_is_added_to_the_salary(self):
        self._invoice_and_pay(self._create_order(2000))

        payslip = self._create_payslip()

        self.assertEqual(self._get_total(payslip, 'COMMISSION'), 40.0)
        self.assertEqual(self._get_total(payslip, 'NET'), 30040.0)
        self.assertEqual(self._get_commission().line_ids.state, 'done')

    def test_order_paid_later_goes_to_the_next_salary(self):
        first, second = self._create_order(4000), self._create_order(2000)
        self._invoice_and_pay(first)
        self._invoice_and_pay(second, date(2026, 12, 10))

        november, december = self._create_payslip(11), self._create_payslip(12)

        self.assertEqual(november.commission_payment_ids.order_id, first)
        self.assertEqual(self._get_total(november, 'COMMISSION'), 80.0)
        self.assertEqual(december.commission_payment_ids.order_id, second)
        self.assertEqual(self._get_total(december, 'COMMISSION'), 40.0)

    def test_commission_is_paid_only_once(self):
        self._invoice_and_pay(self._create_order(2000))
        payslip = self._create_payslip()

        payslip.compute_sheet()
        payslip.action_payslip_done()
        other = self._create_payslip()

        self.assertEqual(self._get_total(payslip, 'COMMISSION'), 40.0)
        self.assertEqual(self._get_total(other, 'COMMISSION'), 0.0)

    def test_commission_is_added_in_a_batch(self):
        self._invoice_and_pay(self._create_order(2000))
        batch = self.env['hr.payslip.run'].create({
            'name': 'November', 'date_start': date(2026, 11, 1), 'date_end': date(2026, 11, 30)})

        self.env['hr.payslip.employees'].with_context(active_id=batch.id).create({
            'employee_ids': [Command.set(self.employee.ids)]}).compute_sheet()

        self.assertEqual(self._get_total(batch.slip_ids, 'COMMISSION'), 40.0)

    def test_deleted_cancelled_and_refunded_payslips_release_the_commission(self):
        self._invoice_and_pay(self._create_order(2000))
        line = self._get_commission().line_ids

        self._create_payslip(compute=True).action_payslip_cancel()
        self.assertEqual(line.due_amount, 40.0)

        payslip = self._create_payslip()
        payslip.state = 'draft'
        payslip.unlink()
        self.assertEqual(line.due_amount, 40.0)

        payslip = self._create_payslip()
        payslip.action_payslip_done()
        self.assertEqual(line.due_amount, 0.0)
        payslip.refund_sheet()
        self.assertEqual(self._get_total(payslip.refunded_id, 'COMMISSION'), 40.0)
        self.assertEqual(line.due_amount, 40.0)
        self.assertEqual(self._get_total(self._create_payslip(), 'COMMISSION'), 40.0)

    def test_returned_goods_are_deducted_from_the_next_salary(self):
        invoice = self._invoice_and_pay(self._create_order(2000))
        self._create_payslip().action_payslip_done()

        self._credit(invoice, 3)
        self.assertEqual(self._get_commission().line_ids.state, 'deduct')
        december = self._create_payslip(12)

        self.assertEqual(self._get_total(december, 'COMMISSION'), -12.0)
        self.assertEqual(self._get_total(december, 'NET'), 29988.0)
        commission = self._get_commission()
        self.assertEqual((commission.commission_amount, commission.paid_amount, commission.due_amount), (28.0, 28.0, 0.0))

    def test_returned_goods_do_not_undo_the_target(self):
        invoice = self._invoice_and_pay(self._create_order(1100))
        self._create_payslip().action_payslip_done()

        self._credit(invoice, 5)

        self.assertTrue(self._get_commission().target_reached)
        self.assertEqual(self._get_commission().due_amount, -11.0)

    def test_unpaid_invoice_takes_the_commission_back(self):
        invoice = self._invoice_and_pay(self._create_order(2000))
        self._create_payslip().action_payslip_done()

        invoice.line_ids.remove_move_reconcile()  # e.g. a cheque that bounced

        self.assertEqual(self._get_commission().due_amount, -40.0)

    def test_employee_who_loses_the_user_keeps_the_commission(self):
        self._invoice_and_pay(self._create_order(2000))
        self._create_payslip().action_payslip_done()

        self.employee.user_id = False
        self._get_commission()._update_orders()

        self.assertEqual(self._get_commission().due_amount, 0.0)

    def test_structure_without_commission_rule_keeps_the_commission_due(self):
        self._invoice_and_pay(self._create_order(2000))
        self.structure.rule_ids -= self.env.ref('sw_commission.salary_rule_commission')

        payslip = self._create_payslip()

        self.assertTrue(payslip.is_commission_rule_missing)
        self.assertEqual(self._get_commission().due_amount, 40.0)

    def test_paid_commission_of_a_cancelled_order_is_deducted(self):
        order = self._create_order(2000)
        invoice = self._invoice_and_pay(order)
        self._create_payslip().action_payslip_done()

        refund = self._credit(invoice, 10)
        self.assertTrue(refund)
        order._action_cancel()

        self.assertEqual(self._get_commission().line_ids.sale_amount, 0.0)
        self.assertEqual(self._get_commission().due_amount, -40.0)

    def test_month_with_paid_commission_cannot_be_deleted(self):
        self._invoice_and_pay(self._create_order(2000))
        self._create_payslip()

        with self.assertRaises(UserError):
            self._get_commission().unlink()
