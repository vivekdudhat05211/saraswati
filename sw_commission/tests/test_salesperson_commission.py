from datetime import date, datetime

from odoo.fields import Command
from odoo.tests import Form, new_test_user, tagged

from .common import TestCommissionCommon


@tagged('post_install', '-at_install')
class TestSalespersonCommission(TestCommissionCommon):

    def test_commission_is_on_the_total_sales_above_the_target(self):
        self._create_order(600)
        self._create_order(600)

        commission = self._get_commission()

        self.assertEqual((commission.sales_amount, commission.target_reached), (1200.0, True))
        self.assertEqual((commission.commission_amount, commission.waiting_amount), (24.0, 24.0))

    def test_commission_can_be_created_by_hand(self):
        self.employee.commission_percent = 0.0
        order = self._create_order(1200)
        self.employee.commission_percent = 2.0

        officer = new_test_user(
            self.env, 'commission_officer', groups='payroll.group_payroll_manager',
            company_id=self.company.id, company_ids=[Command.set(self.company.ids)])
        form = Form(self.env['salesperson.commission'].with_user(officer))
        form.employee_id = self.employee
        self.assertEqual((form.target_amount, form.commission_percent), (1000.0, 2.0))
        form.date_from = date(2026, 11, 18)
        commission = form.save()

        self.assertEqual((commission.user_id, commission.date_from), (self.salesperson, date(2026, 11, 1)))
        self.assertEqual(commission.sudo().line_ids.order_id, order)
        self.assertEqual(commission.commission_amount, 24.0)

    def test_no_commission_up_to_the_target(self):
        self._invoice_and_pay(self._create_order(1000))

        commission = self._get_commission()

        self.assertFalse(commission.target_reached)
        self.assertEqual((commission.commission_amount, commission.due_amount), (0.0, 0.0))
        self.assertEqual(commission.line_ids.state, 'target')

    def test_taxes_do_not_count(self):
        order = self._create_order(1000)
        order.order_line.tax_ids = [Command.set(self.tax_sale_a.ids)]

        self.assertGreater(order.amount_total, 1000)
        self.assertFalse(self._get_commission().target_reached)

    def test_only_fully_invoiced_and_paid_orders_are_ready(self):
        paid, partially_paid, to_invoice = (self._create_order(1000) for _i in range(3))
        self._invoice_and_pay(paid)
        self._pay(self._invoice(partially_paid), amount=400)

        states = {line.order_id: line.state for line in self._get_commission().line_ids}

        self.assertEqual(states, {paid: 'ready', partially_paid: 'waiting', to_invoice: 'waiting'})
        self.assertEqual(self._get_commission().due_amount, 20.0)

    def test_partially_invoiced_order_waits(self):
        self.shirt.invoice_policy = 'delivery'
        order = self._create_order(2000)
        order.order_line.qty_delivered = 4
        self._invoice_and_pay(order)
        line = self._get_commission().line_ids
        self.assertEqual((line.collected_amount, line.state), (800.0, 'waiting'))

        order.order_line.qty_delivered = 10
        self._invoice_and_pay(order)

        self.assertEqual((line.due_amount, line.state), (40.0, 'ready'))

    def test_draft_invoice_waits(self):
        order = self._create_order(2000)
        order._create_invoices()

        self.assertEqual(self._get_commission().line_ids.state, 'waiting')

    def test_order_of_another_month_or_salesperson_leaves_the_commission(self):
        moved, reassigned, cancelled, kept = (self._create_order(500) for _i in range(4))

        moved.date_order = datetime(2026, 12, 2, 6)
        reassigned.user_id = self.env.user
        cancelled._action_cancel()

        self.assertEqual(self._get_commission().line_ids.order_id, kept)
        self.assertEqual(self._get_commission(date(2026, 12, 1)).line_ids.order_id, moved)

    def test_month_follows_the_timezone_of_the_employee(self):
        # 30 November 20:00 UTC is already 1 December in India
        order = self._create_order(500, datetime(2026, 11, 30, 20))

        self.assertEqual(self._get_commission(date(2026, 12, 1)).line_ids.order_id, order)

    def test_new_target_does_not_change_earlier_months(self):
        self._create_order(1200)

        self.employee.write({'commission_target': 5000.0, 'commission_percent': 3.0})

        commission = self._get_commission()
        self.assertEqual((commission.target_amount, commission.commission_percent), (1000.0, 2.0))

    def test_new_target_includes_the_orders_of_the_current_month(self):
        self.employee.commission_percent = 0.0
        order = self._create_order(1200, datetime.now())
        self.assertFalse(order.commission_line_ids)

        self.employee.commission_percent = 5.0

        self.assertEqual(order.commission_line_ids.commission_amount, 60.0)

    def test_foreign_currency_order_counts_in_company_currency(self):
        currency = self.setup_other_currency('EUR', rates=[('2026-01-01', 2.0)])
        pricelist = self.env['product.pricelist'].create({'name': 'EUR', 'currency_id': currency.id})
        order = self._create_order(3000, pricelist_id=pricelist.id)
        self._invoice_and_pay(order)

        line = self._get_commission().line_ids

        self.assertEqual((line.sale_amount, line.collected_amount, line.due_amount), (1500.0, 1500.0, 30.0))

    def test_salesperson_sees_only_the_own_commission(self):
        self._create_order(1200)
        self.env['hr.employee'].create({
            'name': 'Other', 'user_id': self.env.ref('base.user_admin').id, 'company_id': self.company.id,
            'commission_percent': 1.0})
        self.env['salesperson.commission'].create({
            'employee_id': self.env['hr.employee'].search([('name', '=', 'Other')], limit=1).id,
            'date_from': date(2026, 11, 1)})

        commissions = self.env['salesperson.commission'].with_user(self.salesperson).search([])

        self.assertEqual(commissions.user_id, self.salesperson)
        self.assertEqual(commissions.filtered(lambda c: c.date_from == date(2026, 11, 1)).line_ids.mapped('sale_amount'), [1200.0])

    def test_salesperson_can_confirm_an_order(self):
        order = self.env['sale.order'].create({
            'partner_id': self.partner_a.id, 'user_id': self.salesperson.id, 'company_id': self.company.id,
            'order_line': [Command.create({'product_id': self.shirt.id, 'price_unit': 1500})]})

        order.with_user(self.salesperson).with_company(self.company).action_confirm()

        self.assertEqual(order.commission_line_ids.commission_amount, 30.0)
