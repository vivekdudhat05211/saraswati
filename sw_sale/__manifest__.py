{
    'name': 'SW Sale',
    'version': '19.0.1.0.2',
    'category': 'Sales/Sales',
    'summary': 'Admin alerts when a sales order is confirmed, read-only deliveries for salespersons',
    'author': 'Saraswati',
    'depends': ['sale_management', 'sale_stock', 'base_automation'],
    'data': [
        'security/security.xml',
        'data/mail_template_data.xml',
        'data/base_automation_data.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
