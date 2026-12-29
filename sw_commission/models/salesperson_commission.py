from datetime import datetime, time

from dateutil.relativedelta import relativedelta
from pytz import UTC, timezone

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date


class SalespersonCommission(models.Model):
    _name = 'salesperson.commission'
    _description = 'Salesperson Commission'
    _order = 'date_from desc, employee_id'
    _check_company_auto = True

    employee_id = fields.Many2one('hr.employee', string='Employee', required=True, index=True, ondelete='restrict',
                                  domain="[('user_id', '!=', False)]")
    company_id = fields.Many2one(related='employee_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    date_from = fields.Date(string='First Day of the Month', required=True,
                            default=lambda self: fields.Date.context_today(self).replace(day=1))
    month_name = fields.Char(string='Month', compute='_compute_month_name')

    # Copied from the employee when the month starts, so a later change does not touch earlier months
    user_id = fields.Many2one('res.users', string='Salesperson', compute='_compute_user_id', store=True, index=True)
    target_amount = fields.Monetary(string='Target', compute='_compute_target_amount', store=True, readonly=False)
    commission_percent = fields.Float(string='Commission %', digits=(5, 2), compute='_compute_commission_percent',
                                      store=True, readonly=False)

    line_ids = fields.One2many('salesperson.commission.line', 'commission_id', string='Orders')
    sales_amount = fields.Monetary(string='Total Sales', compute='_compute_sales_amount', store=True)
    target_reached = fields.Boolean(compute='_compute_sales_amount', store=True)
    commission_amount = fields.Monetary(string='Commission', compute='_compute_commission_amount', store=True)
    waiting_amount = fields.Monetary(string='Waiting for Payment', compute='_compute_commission_amount', store=True)
    due_amount = fields.Monetary(string='Ready for Salary', compute='_compute_commission_amount', store=True)
    paid_amount = fields.Monetary(string='Added to Salary', compute='_compute_commission_amount', store=True)

    _employee_month_unique = models.Constraint(
        'UNIQUE(employee_id, date_from)', 'This salesperson already has a commission for this month.')

    #region Compute

    @api.depends('date_from')
    def _compute_month_name(self):
        for commission in self:
            commission.month_name = format_date(self.env, commission.date_from, date_format='MMMM yyyy')

    @api.depends('user_id', 'month_name')
    def _compute_display_name(self):
        for commission in self:
            commission.display_name = '%s - %s' % (commission.user_id.name or '', commission.month_name)

    # One method per field: Odoo skips the whole method when one of its fields is given on creation

    @api.depends('employee_id')
    def _compute_user_id(self):
        for commission in self:
            commission.user_id = commission.employee_id.user_id

    @api.depends('employee_id')
    def _compute_target_amount(self):
        for commission in self:
            commission.target_amount = commission.employee_id.commission_target

    @api.depends('employee_id')
    def _compute_commission_percent(self):
        for commission in self:
            commission.commission_percent = commission.employee_id.commission_percent

    @api.depends('line_ids.sale_amount', 'target_amount')
    def _compute_sales_amount(self):
        for commission in self:
            # No employee, so no company yet, on a new commission
            currency = commission.currency_id or self.env.company.currency_id
            commission.sales_amount = sum(commission.line_ids.mapped('sale_amount'))
            commission.target_reached = currency.compare_amounts(commission.sales_amount, commission.target_amount) > 0

    @api.depends('line_ids.commission_amount', 'line_ids.due_amount', 'line_ids.paid_amount', 'line_ids.state')
    def _compute_commission_amount(self):
        for commission in self:
            lines = commission.line_ids
            commission.commission_amount = sum(lines.mapped('commission_amount'))
            commission.due_amount = sum(lines.mapped('due_amount'))
            commission.paid_amount = sum(lines.mapped('paid_amount'))
            commission.waiting_amount = sum(
                lines.filtered(lambda l: l.state == 'waiting').mapped('commission_amount'))

    #endregion

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('date_from'):
                vals['date_from'] = fields.Date.to_date(vals['date_from']).replace(day=1)
        commissions = super().create(vals_list)
        commissions._update_orders()
        return commissions

    @api.ondelete(at_uninstall=False)
    def _unlink_except_paid(self):
        if self.line_ids.payment_ids:
            raise UserError(self.env._('You cannot delete a commission that was added to a payslip.'))

    def action_update_orders(self):
        self._update_orders()

    #region Orders of the month

    @api.model
    def _get_local_date(self, employee, date_time):
        return UTC.localize(date_time).astimezone(timezone(employee.tz or 'UTC')).date()

    @api.model
    def _get_or_create(self, employee, month):
        """Commission of the employee for the month; none is created for an employee without a percentage."""
        commission = self.search([('employee_id', '=', employee.id), ('date_from', '=', month)])
        if not commission and employee.user_id and employee.commission_percent:
            commission = self.create({'employee_id': employee.id, 'date_from': month})
        return commission

    def _get_orders(self):
        """Orders the salesperson confirmed during the month, in the timezone of the employee."""
        self.ensure_one()
        if not self.user_id:
            return self.env['sale.order']
        tz = timezone(self.employee_id.tz or 'UTC')
        start, end = (
            tz.localize(datetime.combine(day, time.min)).astimezone(UTC).replace(tzinfo=None)
            for day in (self.date_from, self.date_from + relativedelta(months=1)))
        return self.env['sale.order'].search([
            ('state', '=', 'sale'),
            ('user_id', '=', self.user_id.id),
            ('company_id', '=', self.company_id.id),
            ('date_order', '>=', start),
            ('date_order', '<', end),
        ])

    def _update_orders(self):
        """One line per order of the month. The line of an order that left the month (cancelled, other
        salesperson) is kept without sales when its commission was already paid, so it gets deducted."""
        for commission in self.sudo():
            orders = commission._get_orders()
            left = commission.line_ids.filtered(lambda l: l.order_id not in orders)
            paid = left.filtered('payment_ids')
            (left - paid).unlink()
            paid.is_excluded = True
            lines = commission.line_ids - paid
            lines.is_excluded = False
            commission.line_ids.create([
                {'commission_id': commission.id, 'order_id': order.id} for order in orders - lines.order_id])

    #endregion
