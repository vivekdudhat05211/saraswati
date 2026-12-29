from datetime import date, datetime

from odoo.fields import Command
from odoo.tests import new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon


class TestCommissionCommon(AccountTestInvoicingCommon):
    """Target 1000, commission 2%. The orders are confirmed in November 2026."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(su=True)
        cls.company = cls.company_data['company']
        cls.salesperson = new_test_user(
            cls.env, 'commission_salesperson', groups='sales_team.group_sale_salesman',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.structure = cls.env.ref('sw_commission.salary_structure_commission')
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Test Salesperson',
            'user_id': cls.salesperson.id,
            'company_id': cls.company.id,
            'tz': 'Asia/Kolkata',
            'commission_target': 1000.0,
            'commission_percent': 2.0,
        })
        cls.employee.version_id.write({
            'date_version': date(2026, 1, 1),
            'contract_date_start': date(2026, 1, 1),
            'wage': 30000.0,
            'struct_id': cls.structure.id,
        })
        cls.shirt = cls.env['product.product'].create({
            'name': 'Test Shirt', 'type': 'service', 'invoice_policy': 'order', 'taxes_id': [Command.clear()]})

    def _create_order(self, amount, date_order=datetime(2026, 11, 10, 6), **values):
        order = self.env['sale.order'].create({
            'partner_id': self.partner_a.id,
            'user_id': self.salesperson.id,
            'company_id': self.company.id,
            'order_line': [Command.create({'product_id': self.shirt.id, 'product_uom_qty': 10, 'price_unit': amount / 10})],
            **values,
        })
        order.action_confirm()
        order.date_order = date_order
        return order

    def _invoice(self, order, invoice_date=date(2026, 11, 12)):
        invoice = order._create_invoices()
        invoice.invoice_date = invoice_date
        invoice.action_post()
        return invoice

    def _pay(self, invoice, payment_date=date(2026, 11, 20), **values):
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=invoice.ids,
        ).create({'payment_date': payment_date, **values})._create_payments()

    def _invoice_and_pay(self, order, payment_date=date(2026, 11, 20)):
        invoice = self._invoice(order)
        self._pay(invoice, payment_date)
        return invoice

    def _credit(self, invoice, qty):
        refund = invoice._reverse_moves([{'invoice_date': date(2026, 12, 5), 'date': date(2026, 12, 5)}])
        refund.invoice_line_ids.quantity = qty
        refund.action_post()
        return refund

    def _get_commission(self, month=date(2026, 11, 1)):
        return self.env['salesperson.commission'].search([
            ('employee_id', '=', self.employee.id), ('date_from', '=', month)])

    def _create_payslip(self, month=11, compute=True):
        payslip = self.env['hr.payslip'].create({
            'employee_id': self.employee.id,
            'company_id': self.company.id,
            'date_from': date(2026, month, 1),
            'date_to': date(2026, month, 30 if month == 11 else 31),
        })
        payslip.onchange_employee()
        if compute:
            payslip.compute_sheet()
        return payslip

    def _get_total(self, payslip, code):
        return sum(payslip.line_ids.filtered(lambda l: l.code == code).mapped('total'))
