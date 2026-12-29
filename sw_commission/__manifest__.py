{
    'name': 'SW Commission',
    'version': '19.0.1.0.1',
    'category': 'Human Resources/Payroll',
    'summary': 'Monthly sales target and commission per salesperson, added to the payslip once the orders are paid',
    'author': 'Saraswati',
    'depends': ['sale_stock', 'payroll'],
    'data': [
        'security/ir.model.access.csv',
        'security/security.xml',
        'data/hr_payroll_data.xml',
        'views/salesperson_commission_views.xml',
        'views/hr_employee_views.xml',
        'views/hr_payslip_views.xml',
    ],
    'license': 'LGPL-3',
    'installable': True,
    'application': False,
}
