from odoo import api, fields, models, _
from odoo.exceptions import UserError


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    product_line_ids = fields.One2many('crm.lead.line', 'lead_id', string='Products', copy=True)
    purchase_order_ids = fields.One2many('purchase.order', 'opportunity_id', string='Purchase Orders')
    purchase_order_count = fields.Integer(compute='_compute_purchase_order_count')

    @api.depends('purchase_order_ids')
    def _compute_purchase_order_count(self):
        for lead in self:
            lead.purchase_order_count = len(lead.purchase_order_ids)

    def _merge_dependences(self, opportunities):
        super()._merge_dependences(opportunities)
        opportunities.product_line_ids.write({'lead_id': self.id})

    def action_new_rfq(self):
        """Create an RFQ with the products of this opportunity, for its customer (= the vendor of the RFQ).
        Without products, open an empty RFQ to fill in by hand."""
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('purchase.purchase_rfq')
        action.update({'views': [(False, 'form')], 'view_mode': 'form', 'res_id': False})
        if self.product_line_ids.product_id:
            action['res_id'] = self._create_rfq().id
        else:
            action['context'] = {'default_opportunity_id': self.id, 'default_partner_id': self.partner_id.id,
                                 'default_origin': self.name}
        return action

    def _create_rfq(self):
        self.ensure_one()
        if not self.partner_id:
            self._set_rfq_partner()
        company = self.company_id or self.env.company
        rfq = self.env['purchase.order'].with_company(company).create({
            'partner_id': self.partner_id.id,
            'company_id': company.id,
            'opportunity_id': self.id,
            'origin': self.name,
        })
        self._create_rfq_lines(rfq)
        return rfq

    def _create_rfq_lines(self, rfq):
        self.ensure_one()
        company = rfq.company_id
        lines = self.product_line_ids
        rfq_lines = self.env['purchase.order.line'].with_company(company).create([
            {'order_id': rfq.id, **line._prepare_purchase_order_line_values()} for line in lines])
        # creating a line prices it for the minimal quantity: price it again for the real one
        rfq_product_lines = rfq_lines.filtered('product_id')
        rfq_product_lines.write({'price_unit': 0.0, 'technical_price_unit': 0.0})
        rfq_product_lines._compute_price_unit_and_date_planned_and_name()

        today = fields.Date.context_today(self)
        for line, rfq_line in zip(lines, rfq_lines):
            if line.product_id and line._is_manual_price():
                rfq_line.price_unit = line.currency_id._convert(
                    line.price_unit, rfq.currency_id, company, today, round=False)

    def _set_rfq_partner(self):
        """The customer was only typed as text on the lead: find the contact, or create it."""
        partner = self._find_matching_partner()
        if not partner and not (self.partner_name or self.contact_name):
            raise UserError(_('Please set a customer on "%s" before creating the RFQ.', self.name))
        self._handle_partner_assignment(force_partner_id=partner.id, create_missing=True)

    def action_view_purchase_orders(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('purchase.purchase_form_action')
        action.update({'domain': [('opportunity_id', '=', self.id)],
                       'context': {'default_opportunity_id': self.id, 'default_partner_id': self.partner_id.id}})
        if len(self.purchase_order_ids) == 1:
            action.update({'views': [(False, 'form')], 'view_mode': 'form', 'res_id': self.purchase_order_ids.id})
        return action
