from odoo.http import route

from odoo.addons.sale.controllers.product_configurator import SaleProductConfiguratorController


class VariantConfiguratorController(SaleProductConfiguratorController):

    @route(
        route='/sw_product_variant/update_combinations',
        type='jsonrpc',
        auth='user',
        methods=['POST'],
        readonly=True,
    )
    def update_combinations(self, combinations, **kwargs):
        """Same as the standard `update_combination`, for several variants of a product in one request.

        :param list(dict) combinations: `ptav_ids` and `quantity` of every variant.
        :param dict kwargs: The other parameters of `update_combination`, common to all the variants.
        """
        return [
            self.sale_product_configurator_update_combination(
                ptav_ids=combination['ptav_ids'], quantity=combination['quantity'], **kwargs)
            for combination in combinations
        ]
