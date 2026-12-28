from odoo import api, fields, models
from odoo.tools import float_compare


class CrmLeadLine(models.Model):
    _name = 'crm.lead.line'
    _description = 'Lead Product Line'
    _order = 'lead_id, sequence, id'

    lead_id = fields.Many2one('crm.lead', string='Lead', required=True, index=True, ondelete='cascade')
    sequence = fields.Integer(default=10)
    display_type = fields.Selection([
        ('line_section', 'Section'),
        ('line_subsection', 'Subsection'),
        ('line_note', 'Note'),
    ], default=False)
    product_id = fields.Many2one('product.product', string='Product', domain=[('purchase_ok', '=', True)],
                                 index='btree_not_null', ondelete='restrict')
    # what the user picks: the popup then sets the variant(s), as on sale order lines
    product_template_id = fields.Many2one(
        'product.template', string='Product Template', compute='_compute_product_template_id', readonly=False,
        search='_search_product_template_id', domain=[('purchase_ok', '=', True), ('type', '!=', 'combo')])
    is_configurable_product = fields.Boolean(related='product_template_id.has_configurable_attributes')
    product_template_attribute_value_ids = fields.Many2many(related='product_id.product_template_attribute_value_ids')
    name = fields.Text(string='Description', compute='_compute_name', store=True, readonly=False, precompute=True)
    product_qty = fields.Float(string='Quantity', digits='Product Unit', default=1.0)
    allowed_uom_ids = fields.Many2many('uom.uom', compute='_compute_allowed_uom_ids')
    product_uom_id = fields.Many2one('uom.uom', string='Unit', domain="[('id', 'in', allowed_uom_ids)]", ondelete='restrict',
                                     compute='_compute_product_uom_id', store=True, readonly=False, precompute=True)
    currency_id = fields.Many2one(related='lead_id.company_currency')
    price_unit = fields.Float(string='Unit Price', min_display_digits='Product Price',
                              compute='_compute_price_unit', store=True, readonly=False)
    # last price proposed by the system: a different unit price was typed by the user
    technical_price_unit = fields.Float()
    price_subtotal = fields.Monetary(string='Amount', compute='_compute_price_subtotal', store=True)

    _product_required = models.Constraint(
        'CHECK(display_type IS NOT NULL OR product_id IS NOT NULL)',
        'A product is required on every product line.',
    )

    @api.depends('product_id')
    def _compute_product_template_id(self):
        for line in self:
            line.product_template_id = line.product_id.product_tmpl_id

    def _search_product_template_id(self, operator, value):
        return [('product_id.product_tmpl_id', operator, value)]

    @api.depends('product_id')
    def _compute_name(self):
        for line in self:
            if line.product_id:
                line.name = line._get_default_name()

    @api.depends('product_id')
    def _compute_allowed_uom_ids(self):
        for line in self:
            line.allowed_uom_ids = line.product_id.uom_id | line.product_id.uom_ids | line.product_id.seller_ids.product_uom_id

    @api.depends('product_id')
    def _compute_product_uom_id(self):
        for line in self:
            line.product_uom_id = line.product_id.uom_id

    @api.depends('product_id', 'product_qty', 'product_uom_id', 'lead_id.partner_id', 'lead_id.company_id')
    def _compute_price_unit(self):
        for line in self:
            if not line.product_id:
                line.price_unit = line.technical_price_unit = 0.0
            elif not line._is_manual_price():
                line.price_unit = line.technical_price_unit = line._get_default_price()

    @api.depends('product_qty', 'price_unit', 'currency_id')
    def _compute_price_subtotal(self):
        for line in self:
            line.price_subtotal = 0.0 if line.display_type else line.product_qty * line.price_unit

    @api.onchange('product_id')
    def _onchange_product_id(self):
        # a price typed for another product makes no sense anymore
        self.price_unit = self.technical_price_unit = 0.0
        self._compute_price_unit()

    def _is_manual_price(self):
        self.ensure_one()
        return float_compare(self.price_unit, self.technical_price_unit, precision_digits=6) != 0

    def _get_default_name(self):
        self.ensure_one()
        product = self.product_id
        return '\n'.join(filter(None, [product.display_name, product.description_purchase]))

    def _get_default_price(self):
        """Price of the vendor (the customer of the lead), else the cost of the product, in the lead currency."""
        self.ensure_one()
        company = self.lead_id.company_id or self.env.company
        return self.product_id._get_lead_price(
            self.lead_id.partner_id, self.product_qty, self.product_uom_id, self.currency_id or company.currency_id, company)

    def _prepare_purchase_order_line_values(self):
        self.ensure_one()
        values = {'sequence': self.sequence}
        if self.display_type:
            return {**values, 'display_type': self.display_type, 'name': self.name, 'product_qty': 0.0}
        values.update({
            'product_id': self.product_id.id,
            'product_qty': self.product_qty,
            'product_uom_id': self.product_uom_id.id,
        })
        if self.name and self.name != self._get_default_name():
            values['name'] = self.name
        return values
