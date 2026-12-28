{
    'name': 'SW Product Variant',
    'version': '19.0.1.1.3',
    'category': 'Sales/Sales',
    'summary': 'Multi-variant popup and variant split on sale orders, grouped invoices / delivery slips, variant gallery',
    'author': 'Codetrade',
    'depends': ['sale_stock'],
    'data': [
        'views/product_template_views.xml',
        'views/sale_order_views.xml',
        'views/account_move_views.xml',
        'views/report_templates.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sw_product_variant/static/src/multi_variant/*',
            'sw_product_variant/static/src/invoice_group/*',
            'sw_product_variant/static/src/variant_gallery/*',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
