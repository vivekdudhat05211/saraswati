{
    'name': 'Backend Theme',
    'version': '19.0.0.0.0',
    'category': 'Themes/Backend',
    'summary': 'Clean backend theme with a full-screen app drawer and a matching login page',
    'description': """
Clean theme for the Odoo web client, in the default Odoo Enterprise colours.

* Full-screen app drawer with app search and keyboard navigation
* Matching login, sign-up and password reset pages
* Forms, lists, kanban and dark mode styled to match
""",
    'author': 'Saraswati',
    'license': 'OPL-1',
    'price': 25.0,
    'currency': 'USD',
    'depends': ['web'],
    'data': [
        'views/login_templates.xml',
    ],
    'assets': {
        'web._assets_primary_variables': [
            # first file of the bundle, whatever the order of the installed modules: before Odoo's primary variables
            # (all !default) and before web_enterprise's, which computes its button colours from them
            ('prepend', 'backend_theme/static/src/scss/primary_variables.scss'),
        ],
        'web.assets_backend': [
            'backend_theme/static/src/scss/fonts.scss',
            'backend_theme/static/src/scss/backend.scss',
            'backend_theme/static/src/js/app_drawer.js',
        ],
        'web.assets_web_dark': [
            # dark mode: lighter links and actions, right after Odoo's primary variables
            ('after', 'web/static/src/scss/primary_variables.scss',
             'backend_theme/static/src/scss/primary_variables.dark.scss'),
            'backend_theme/static/src/scss/backend.dark.scss',
        ],
        'web.assets_backend_lazy_dark': [
            # pivot and graph styles are compiled in a lazy bundle, with its own dark mode copy
            ('after', 'web/static/src/scss/primary_variables.scss',
             'backend_theme/static/src/scss/primary_variables.dark.scss'),
        ],
        'web.assets_frontend': [
            'backend_theme/static/src/scss/fonts.scss',
            'backend_theme/static/src/scss/login.scss',
        ],
    },
    'application': False,
    'installable': True,
}
