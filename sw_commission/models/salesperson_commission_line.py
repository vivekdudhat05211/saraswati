from odoo import api, fields, models


class SalespersonCommissionLine(models.Model):
    _name = 'salesperson.commission.line'
    _description = 'Salesperson Commission Order'
    _order = 'commission_id, order_id'

    commission_id = fields.Many2one('salesperson.commission', string='Month', required=True, index=True, ondelete='cascade')
    order_id = fields.Many2one('sale.order', string='Order', required=True, index=True, ondelete='cascade')
    partner_id = fields.Many2one(related='order_id.partner_id')
    date_order = fields.Datetime(related='order_id.date_order')
    currency_id = fields.Many2one(related='commission_id.currency_id')
    payment_ids = fields.One2many('salesperson.commission.payment', 'line_id', string='Payslips')
    is_excluded = fields.Boolean(help='The order no longer counts for this salesperson and month.')

    sale_amount = fields.Monetary(string='Sales', compute='_compute_sale_amount', store=True,
                                  help='Total of the order without taxes.')
    collected_amount = fields.Monetary(string='Invoiced & Paid', compute='_compute_collected', store=True,
                                       help='Paid invoices without taxes, less the credit notes.')
    is_fully_paid = fields.Boolean(compute='_compute_collected', store=True)
    fully_paid_date = fields.Date(string='Paid On', compute='_compute_collected', store=True)
    commission_amount = fields.Monetary(string='Commission', compute='_compute_commission_amount', store=True)
    paid_amount = fields.Monetary(string='Added to Salary', compute='_compute_paid_amount', store=True)
    due_amount = fields.Monetary(string='Ready for Salary', compute='_compute_commission_amount', store=True)
    state = fields.Selection([
        ('target', 'Target not reached'),
        ('waiting', 'Waiting for payment'),
        ('ready', 'Ready for salary'),
        ('done', 'Added to salary'),
        ('deduct', 'To deduct'),
    ], string='Status', compute='_compute_commission_amount', store=True)

    _order_unique = models.Constraint(
        'UNIQUE(commission_id, order_id)', 'An order counts only once in the commission of a month.')

    @api.depends('order_id.amount_untaxed', 'order_id.currency_rate', 'is_excluded')
    def _compute_sale_amount(self):
        for line in self:
            order = line.order_id
            line.sale_amount = 0.0 if line.is_excluded else order.amount_untaxed / (order.currency_rate or 1.0)

    @api.depends('is_excluded', 'order_id.invoice_status', 'order_id.delivery_status',
                 'order_id.order_line.invoice_lines.balance', 'order_id.order_line.invoice_lines.parent_state',
                 'order_id.order_line.invoice_lines.move_id.payment_state')
    def _compute_collected(self):
        for line in self:
            invoice_lines = line.order_id.order_line.invoice_lines.filtered(
                lambda l: l.parent_state != 'cancel' and l.move_id.move_type in ('out_invoice', 'out_refund'))
            moves = invoice_lines.move_id
            paid_moves = moves.filtered(
                lambda m: m.state == 'posted' and m.payment_state in ('paid', 'in_payment', 'reversed'))
            # A credit note counts from the moment it is posted, the customer may be refunded later
            collected_moves = paid_moves | moves.filtered(
                lambda m: m.state == 'posted' and m.move_type == 'out_refund')
            line.collected_amount = 0.0 if line.is_excluded else -sum(
                invoice_lines.filtered(lambda l: l.move_id in collected_moves).mapped('balance'))
            line.is_fully_paid = bool(
                not line.is_excluded and moves and moves == paid_moves and line._is_fully_invoiced())
            line.fully_paid_date = line.is_fully_paid and line._get_last_payment_date(moves)

    def _is_fully_invoiced(self):
        """Nothing is left to invoice, also when the customer got less than ordered or returned goods and
        nothing more will be delivered."""
        self.ensure_one()
        order = self.order_id
        return order.invoice_status in ('invoiced', 'upselling') or (
            order.invoice_status == 'no' and order.delivery_status == 'full')

    def _get_last_payment_date(self, moves):
        receivable_lines = moves.line_ids.filtered(lambda l: l.account_id.account_type == 'asset_receivable')
        partials = receivable_lines.matched_debit_ids | receivable_lines.matched_credit_ids
        return max(moves.mapped('date') + partials.mapped('max_date'))

    @api.depends('payment_ids.amount')
    def _compute_paid_amount(self):
        for line in self:
            line.paid_amount = sum(line.payment_ids.mapped('amount'))

    @api.depends('sale_amount', 'collected_amount', 'is_fully_paid', 'paid_amount',
                 'commission_id.target_reached', 'commission_id.commission_percent')
    def _compute_commission_amount(self):
        for line in self:
            commission = line.commission_id
            currency = commission.company_id.currency_id
            percent = commission.commission_percent / 100.0 if commission.target_reached else 0.0
            earned = currency.round(max(line.collected_amount, 0.0) * percent)
            # Until the order is paid: what it will bring
            line.commission_amount = (
                earned if line.is_fully_paid or line.paid_amount else currency.round(line.sale_amount * percent))
            due = currency.round(earned - line.paid_amount)
            # An order that is not fully paid never adds commission, but what was paid too much is deducted
            line.due_amount = due if line.is_fully_paid else min(due, 0.0)
            if currency.is_zero(line.due_amount):
                if not currency.is_zero(line.paid_amount):
                    line.state = 'done'
                else:
                    line.state = 'waiting' if commission.target_reached else 'target'
            else:
                line.state = 'ready' if line.due_amount > 0 else 'deduct'
