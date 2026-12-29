from odoo import fields, models


class SalespersonCommissionPayment(models.Model):
    _name = 'salesperson.commission.payment'
    _description = 'Salesperson Commission on Payslip'
    _order = 'payslip_id, line_id'

    # The commission line cannot be deleted once it was paid
    line_id = fields.Many2one('salesperson.commission.line', required=True, index=True, ondelete='restrict')
    payslip_id = fields.Many2one('hr.payslip', required=True, index=True, ondelete='cascade')
    month_name = fields.Char(related='line_id.commission_id.month_name')
    order_id = fields.Many2one(related='line_id.order_id')
    partner_id = fields.Many2one(related='line_id.partner_id')
    collected_amount = fields.Monetary(related='line_id.collected_amount')
    currency_id = fields.Many2one(related='line_id.currency_id')
    amount = fields.Monetary(string='Commission', required=True)
