from markupsafe import Markup

from odoo import fields, models


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    opportunity_id = fields.Many2one('crm.lead', string='Sourcing Opportunity', index='btree_not_null',
                                     domain="[('type', '=', 'opportunity')]", copy=False, tracking=True)

    def button_confirm(self):
        res = super().button_confirm()
        for po in self.filtered('opportunity_id'):
            lead = po.opportunity_id.sudo()
            if lead.probability < 100:
                lead.action_set_won()
            lead.message_post(body=Markup("Purchase order <b>%s</b> confirmed with %s.") % (po.name, po.partner_id.name))
        return res
