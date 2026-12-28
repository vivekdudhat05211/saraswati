from odoo import api, models


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    @api.model
    def _get_configurator_display_price(self, product_or_template, *args, **kwargs):
        """The product popup of a lead shows purchase prices instead of sales prices."""
        if 'lead_vendor_id' not in kwargs:
            return super()._get_configurator_display_price(product_or_template, *args, **kwargs)
        product = product_or_template if product_or_template.is_product_variant else product_or_template.product_variant_id
        if not product:
            return 0.0, False
        vendor = self.env['res.partner'].browse(kwargs['lead_vendor_id'] or [])
        company = self.env.company
        return product._get_lead_price(
            vendor, kwargs.get('quantity') or 1.0, kwargs.get('uom'), kwargs.get('currency') or company.currency_id, company), False
