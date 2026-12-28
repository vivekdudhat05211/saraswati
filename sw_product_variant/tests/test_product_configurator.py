from odoo.fields import Datetime
from odoo.tests import HttpCase, tagged

from .common import TestVariantSplitCommon


@tagged('post_install', '-at_install')
class TestProductConfigurator(TestVariantSplitCommon, HttpCase):

    def test_update_combinations_returns_the_same_values_as_the_standard_route(self):
        self.authenticate('admin', 'admin')
        params = {
            'product_template_id': self.shirt.id,
            'currency_id': self.env.company.currency_id.id,
            'so_date': Datetime.now().isoformat(),
        }
        combinations = [
            {'ptav_ids': product.product_template_attribute_value_ids.ids, 'quantity': qty}
            for qty, product in enumerate(self.shirt.product_variant_ids, start=1)
        ]

        result = self.make_jsonrpc_request(
            '/sw_product_variant/update_combinations', {'combinations': combinations, **params})

        self.assertEqual([values['id'] for values in result], self.shirt.product_variant_ids.ids)
        self.assertEqual(result, [
            self.make_jsonrpc_request('/sale/product_configurator/update_combination', {**combination, **params})
            for combination in combinations
        ])
