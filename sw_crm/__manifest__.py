{
    'name': 'SW CRM',
    'version': '19.0.1.2.1',
    'category': 'Sales/CRM',
    'summary': 'China sourcing pipeline in CRM: product lines on leads, turned into RFQs and purchase orders',
    'author': 'Codetrade',
    'depends': ['sale_crm', 'purchase', 'sw_product_variant'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'views/crm_lead_views.xml',
        'views/purchase_order_views.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'sw_crm/static/src/lead_product_field/*',
        ],
    },
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
