from odoo import fields, models


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    commission_target = fields.Monetary(
        string='Monthly Sales Target', currency_field='currency_id', tracking=True, groups='hr.group_hr_user',
        help='The commission is earned in the months where the confirmed orders of the salesperson, without taxes, '
             'are above this amount.')
    commission_percent = fields.Float(
        string='Commission', digits=(5, 2), tracking=True, groups='hr.group_hr_user',
        help='Percentage of the total sales of the month. Changing the target or the percentage applies to the '
             'current month, earlier months keep their own.')

    _commission_target_positive = models.Constraint(
        'CHECK(commission_target >= 0)', 'The monthly sales target cannot be negative.')
    _commission_percent_range = models.Constraint(
        'CHECK(commission_percent >= 0 AND commission_percent <= 100)',
        'The commission must be between 0 and 100%.')

    def write(self, vals):
        res = super().write(vals)
        if not {'commission_target', 'commission_percent', 'user_id'}.isdisjoint(vals):
            self._update_current_month_commission()
        return res

    def _update_current_month_commission(self):
        month = fields.Date.context_today(self).replace(day=1)
        for employee in self.sudo():
            commission = self.env['salesperson.commission'].sudo()._get_or_create(employee, month)
            commission.write({
                'user_id': (employee.user_id or commission.user_id).id,
                'target_amount': employee.commission_target,
                'commission_percent': employee.commission_percent,
            })
            commission._update_orders()
