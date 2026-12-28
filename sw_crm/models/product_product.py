from odoo import fields, models


class ProductProduct(models.Model):
    _inherit = 'product.product'

    def _get_lead_price(self, vendor, quantity, uom, currency, company):
        """Purchase price of the vendor, else the cost of the product, in the given currency and unit."""
        self.ensure_one()
        product = self.with_company(company)
        uom = uom or product.uom_id
        today = fields.Date.context_today(self)
        seller = vendor and product._select_seller(partner_id=vendor, quantity=quantity, date=today, uom_id=uom)
        if seller:
            price = seller.product_uom_id._compute_price(seller.price, uom)
            price_currency = seller.currency_id
        else:
            price = product.uom_id._compute_price(product.standard_price, uom)
            price_currency = product.cost_currency_id
        return price_currency._convert(price, currency, company, today, round=False)
