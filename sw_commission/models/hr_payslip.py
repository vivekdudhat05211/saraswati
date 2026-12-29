from odoo import api, fields, models
from odoo.fields import Command

COMMISSION_CODE = 'COMMISSION'


class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    commission_payment_ids = fields.One2many('salesperson.commission.payment', 'payslip_id',
                                             string='Sales Commission', readonly=True)
    is_commission_rule_missing = fields.Boolean(compute='_compute_is_commission_rule_missing')

    @api.depends('employee_id', 'struct_id', 'contract_id', 'date_from', 'date_to', 'state')
    def _compute_is_commission_rule_missing(self):
        for payslip in self:
            payslip.is_commission_rule_missing = bool(
                payslip.state in ('draft', 'verify') and not payslip.credit_note and payslip.struct_id
                and not payslip._get_commission_rule_input() and payslip._get_due_commission_lines())

    #region Payslip actions

    def compute_sheet(self):
        self.filtered(lambda p: not p.credit_note)._update_commission()
        return super().compute_sheet()

    def action_payslip_cancel(self):
        res = super().action_payslip_cancel()
        self.commission_payment_ids.sudo().unlink()
        return res

    def refund_sheet(self):
        """The commission of a refunded payslip can be added to the next one again."""
        res = super().refund_sheet()
        self.env['salesperson.commission.payment'].sudo().create([
            {'payslip_id': payslip.refunded_id.id, 'line_id': payment.line_id.id, 'amount': -payment.amount}
            for payslip in self for payment in payslip.commission_payment_ids
        ])
        return res

    def unlink(self):
        # Not left to the database, the paid amounts have to be computed again
        self.commission_payment_ids.sudo().unlink()
        return super().unlink()

    #endregion

    #region Commission

    def _get_commission_rule_input(self):
        self.ensure_one()
        return self._get_salary_rules().input_ids.filtered(lambda i: i.code == COMMISSION_CODE)[:1]

    def _get_due_commission_lines(self):
        """Commission to add for orders fully paid before the end of the payslip, of this month or an earlier
        one, and commission to take back."""
        self.ensure_one()
        return self.env['salesperson.commission.line'].sudo().search([
            ('commission_id.employee_id', '=', self.employee_id.id),
            ('commission_id.date_from', '<=', self.date_to),
            '|', ('due_amount', '<', 0),
            '&', ('due_amount', '>', 0), ('fully_paid_date', '<=', self.date_to),
        ])

    def _update_commission(self):
        """Fill the commission input of the payslip with what is due, and remember for which orders."""
        Commission = self.env['salesperson.commission'].sudo()
        for payslip in self:
            payslip.commission_payment_ids.sudo().unlink()
            rule_input = payslip._get_commission_rule_input()
            if not rule_input:
                continue
            Commission._get_or_create(payslip.employee_id.sudo(), payslip.date_to.replace(day=1))._update_orders()
            payments = self.env['salesperson.commission.payment'].sudo().create([
                {'payslip_id': payslip.id, 'line_id': line.id, 'amount': line.due_amount}
                for line in payslip._get_due_commission_lines()
            ])
            payslip._set_commission_input(rule_input, sum(payments.mapped('amount')))

    def _set_commission_input(self, rule_input, amount):
        self.ensure_one()
        inputs = self.input_line_ids.filtered(lambda i: i.code == COMMISSION_CODE)
        if inputs:
            inputs[1:].unlink()
            inputs[:1].amount = amount
        else:
            contract = self.contract_id or self._get_employee_contracts()[:1]
            self.input_line_ids = [Command.create({
                'name': rule_input.name,
                'code': rule_input.code,
                'contract_id': contract.id,
                'amount': amount,
            })]

    #endregion
