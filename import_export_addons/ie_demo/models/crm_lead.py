from odoo import api, fields, models


class CrmLead(models.Model):
    _inherit = 'crm.lead'

    purchase_order_ids = fields.One2many('purchase.order', 'opportunity_id', string='Purchase Orders')
    purchase_order_count = fields.Integer(compute='_compute_purchase_order_count')

    @api.depends('purchase_order_ids')
    def _compute_purchase_order_count(self):
        for lead in self:
            lead.purchase_order_count = len(lead.purchase_order_ids)

    def action_new_rfq(self):
        """New RFQ to the vendor of this sourcing opportunity (customer field = vendor)."""
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('purchase.purchase_rfq')
        action.update({'views': [(False, 'form')], 'view_mode': 'form', 'res_id': False,
                       'context': {'default_opportunity_id': self.id, 'default_partner_id': self.partner_id.id,
                                   'default_origin': self.name}})
        return action

    def action_view_purchase_orders(self):
        self.ensure_one()
        action = self.env['ir.actions.actions']._for_xml_id('purchase.purchase_form_action')
        action.update({'domain': [('opportunity_id', '=', self.id)],
                       'context': {'default_opportunity_id': self.id, 'default_partner_id': self.partner_id.id}})
        if len(self.purchase_order_ids) == 1:
            action.update({'views': [(False, 'form')], 'view_mode': 'form', 'res_id': self.purchase_order_ids.id})
        return action
