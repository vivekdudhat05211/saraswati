import logging
import os
from datetime import date

from odoo import Command, fields

_logger = logging.getLogger(__name__)

PASSWORD = 'demo'
ADMIN_PASSWORD = 'admin'


def post_init(env):
    env = env(context=dict(env.context, tracking_disable=False, mail_create_nolog=True))
    if os.environ.get('IE_DEMO_PROFILE') == 'clothing':   # clothing-only database (see rebuild_clothing.sh)
        from . import clothing
        for step in (_company_and_currency, _users, _automation, clothing.load):
            step(env)
    else:
        for step in (_company_and_currency, _users, _automation, _masters, _clothing, _crm, _purchases, _sales):
            step(env)
    env['mail.mail'].search([('subject', 'ilike', 'Security Update')]).unlink()  # noise from setting demo passwords
    _logger.info("ie_demo: demo data loaded")


# --------------------------------------------------------------------- setup
def _company_and_currency(env):
    inr = env.ref('base.INR')
    for xmlid in ('base.INR', 'base.CNY', 'base.USD'):
        env.ref(xmlid).active = True
    company = env.company
    cname = 'Gujarat Garments Import Co.' if os.environ.get('IE_DEMO_PROFILE') == 'clothing' else 'Dragon Import Traders'
    company.write({
        'name': cname,
        'currency_id': inr.id,
        'country_id': env.ref('base.in').id,
        'email': 'accounts@dragon-import.example.com',
    })
    company.partner_id.write({'name': cname, 'country_id': env.ref('base.in').id})
    # Odoo loads a chart of accounts at the very end of the installation and the one it picked
    # is the generic (USD) chart, which would reset the company currency. Make it the India chart.
    env.registry._auto_install_template = lambda e: e['account.chart.template'].try_loading('in', e.company)
    if os.environ.get('IE_DEMO_PROFILE') == 'clothing':   # load India chart/GST now so products can carry taxes
        env['account.chart.template'].try_loading('in', company)
        company.currency_id = inr
    # rates: units of foreign currency per 1 INR
    Rate = env['res.currency.rate']
    today = fields.Date.today()
    for xmlid, inr_per_unit in (('base.CNY', 11.50), ('base.USD', 84.00)):
        cur = env.ref(xmlid)
        Rate.search([('currency_id', '=', cur.id), ('company_id', '=', company.id)]).unlink()
        Rate.create({'currency_id': cur.id, 'company_id': company.id,
                     'name': today, 'inverse_company_rate': inr_per_unit})
    # pricelists were created in the old company currency
    env['product.pricelist'].search([]).write({'currency_id': inr.id})


def _user(env, name, login, groups, password=PASSWORD):
    user = env['res.users'].search([('login', '=', login)])
    vals = {'name': name, 'login': login, 'email': login, 'password': password,
            'group_ids': [Command.link(env.ref(g).id) for g in groups]}
    if user:
        user.write(vals)
        return user
    return env['res.users'].with_context(no_reset_password=True).create(vals)


def _users(env):
    admin = env.ref('base.user_admin')
    admin.write({
        'name': 'Admin (Owner)', 'email': 'owner@dragon-import.example.com',
        'password': ADMIN_PASSWORD, 'notification_type': 'inbox',
        'group_ids': [Command.link(env.ref(g).id) for g in (
            'sales_team.group_sale_manager', 'stock.group_stock_manager',
            'purchase.group_purchase_manager')],
    })
    admin.partner_id.write({'name': 'Admin (Owner)', 'email': 'owner@dragon-import.example.com'})
    _user(env, 'Purchase Manager', 'purchase@demo.com',
          ['purchase.group_purchase_user', 'stock.group_stock_user'])
    _user(env, 'Godown Staff', 'godown@demo.com', ['stock.group_stock_user'])
    for name, login in (('Ramesh Patel', 'ramesh@demo.com'), ('Suresh Shah', 'suresh@demo.com')):
        u = _user(env, name, login, ['sales_team.group_sale_salesman'])
        u.notification_type = 'inbox'


# ---------------------------------------------------------------- automation
def _automation(env):
    """Admin gets an inbox notification + e-mail + to-do when a sales order is confirmed."""
    admin = env.ref('base.user_admin')
    so_model = env['ir.model']._get('sale.order')
    state_sel = env['ir.model.fields.selection'].search([
        ('field_id.model', '=', 'sale.order'), ('field_id.name', '=', 'state'), ('value', '=', 'sale')])
    assert state_sel, "sale.order state=sale selection not found"

    body = """
<p><strong><t t-out="object.user_id.name or object.create_uid.name"/></strong> has confirmed a sales order.
Please release the delivery.</p>
<table style="border-collapse:collapse">
  <tr><td style="padding:2px 12px 2px 0"><b>Order</b></td><td t-out="object.name"/></tr>
  <tr><td style="padding:2px 12px 2px 0"><b>Customer</b></td><td t-out="object.partner_id.name"/></tr>
  <tr><td style="padding:2px 12px 2px 0"><b>Amount</b></td><td t-out="format_amount(object.amount_total, object.currency_id)"/></tr>
  <tr><td style="padding:2px 12px 2px 0"><b>Salesperson</b></td><td t-out="object.user_id.name"/></tr>
  <tr><td style="padding:2px 12px 2px 0;vertical-align:top"><b>Products</b></td>
      <td><t t-foreach="object.order_line" t-as="l"><t t-out="l.product_uom_qty" t-options='{"widget":"integer"}'/> x <t t-out="l.product_id.display_name"/><br/></t></td></tr>
</table>"""
    template = env['mail.template'].create({
        'name': 'Admin alert: Sales Order confirmed',
        'model_id': so_model.id,
        'subject': 'Order {{ object.name }} confirmed by {{ object.user_id.name }} - {{ object.partner_id.name }}',
        'email_to': admin.email,
        'use_default_to': False,
        'body_html': body,
        'auto_delete': False,
    })
    activity_type = env.ref('mail.mail_activity_data_todo')
    Action = env['ir.actions.server']
    notify = Action.create({
        'name': 'Notify Admin (inbox)', 'model_id': so_model.id, 'state': 'mail_post',
        'mail_post_method': 'note', 'template_id': template.id,
        'partner_ids': [Command.set(admin.partner_id.ids)],
    })
    email = Action.create({
        'name': 'Email Admin', 'model_id': so_model.id, 'state': 'mail_post',
        'mail_post_method': 'email', 'template_id': template.id,
    })
    todo = Action.create({
        'name': 'To-do for Admin: release delivery', 'model_id': so_model.id, 'state': 'next_activity',
        'activity_type_id': activity_type.id,
        'activity_summary': 'Release delivery for this order',
        'activity_note': 'Salesperson confirmed this order. Open the Delivery and release the products.',
        'activity_date_deadline_range': 0, 'activity_date_deadline_range_type': 'days',
        'activity_user_type': 'specific', 'activity_user_id': admin.id,
    })
    env['base.automation'].create({
        'name': 'Admin alert when Sales Order is confirmed',
        'model_id': so_model.id,
        'trigger': 'on_state_set',
        'trg_selection_field_id': state_sel.id,
        'action_server_ids': [Command.set([notify.id, email.id, todo.id])],
    })
    # demo mail server -> local catcher (see run_demo.sh)
    env['ir.mail_server'].create({
        'name': 'Local mail catcher (demo)', 'smtp_host': '127.0.0.1', 'smtp_port': 1025,
        'smtp_encryption': 'none', 'from_filter': False, 'sequence': 1,
    })
    env['ir.config_parameter'].set_param('mail.default.from', 'owner@dragon-import.example.com')


# ------------------------------------------------------------------- masters
def _masters(env):
    Partner = env['res.partner']
    cn, usd = env.ref('base.CNY'), env.ref('base.USD')
    tag_e = env['product.tag'].create({'name': 'Electronics'})
    tag_f = env['product.tag'].create({'name': 'Fast-moving'})
    wh = env['stock.warehouse'].search([('company_id', '=', env.company.id)], limit=1)
    Location = env['stock.location']
    # outside the warehouse tree -> never counted as sellable stock
    Location.create({'name': 'Defective', 'usage': 'internal'})

    v1 = Partner.create({'name': 'Guangzhou Trading Co.', 'is_company': True, 'country_id': env.ref('base.cn').id,
                         'city': 'Guangzhou', 'email': 'sales@gz-trading.example.com',
                         'property_purchase_currency_id': cn.id})
    v2 = Partner.create({'name': 'Shenzhen Tech Supply Ltd', 'is_company': True, 'country_id': env.ref('base.cn').id,
                         'city': 'Shenzhen', 'email': 'export@sz-tech.example.com',
                         'property_purchase_currency_id': usd.id})
    ramesh = env['res.users'].search([('login', '=', 'ramesh@demo.com')])
    suresh = env['res.users'].search([('login', '=', 'suresh@demo.com')])
    gj = env.ref('base.state_in_gj')
    for name, city, user in (('Shree Ram Electronics', 'Surat', ramesh), ('Om Mobile Hub', 'Ahmedabad', suresh),
                             ('Krishna Traders', 'Rajkot', suresh), ('Patel Gadgets', 'Vadodara', ramesh)):
        Partner.create({'name': name, 'is_company': True, 'city': city, 'state_id': gj.id,
                        'country_id': env.ref('base.in').id, 'user_id': user.id,
                        'phone': '+91 98250 %05d' % (abs(hash(name)) % 100000)})
    # name, vendor, price in vendor currency, cost INR, sale INR, tags
    products = [
        ('Bluetooth Speaker', v1, 40, 460, 750, tag_e + tag_f),
        ('Wireless Earbuds', v1, 28, 322, 599, tag_e + tag_f),
        ('Power Bank 10000mAh', v1, 55, 632, 999, tag_e),
        ('Smart Watch', v2, 22, 1848, 2499, tag_e),
        ('LED Smart Bulb', v2, 1.8, 151, 249, tag_f),
    ]
    for name, vendor, vprice, cost, sale, tags in products:
        env['product.template'].create({
            'name': name, 'type': 'consu', 'is_storable': True, 'list_price': sale,
            'standard_price': cost, 'product_tag_ids': [Command.set(tags.ids)],
            'purchase_ok': True, 'sale_ok': True,
            'seller_ids': [Command.create({'partner_id': vendor.id, 'price': vprice,
                                           'currency_id': vendor.property_purchase_currency_id.id,
                                           'min_qty': 1, 'delay': 30})],
        })


def _clothing(env):
    """Clothing range: products with Size / Colour variants + a China garments vendor."""
    cn = env.ref('base.CNY')
    vendor = env['res.partner'].create({
        'name': 'Guangzhou Garments Co.', 'is_company': True, 'country_id': env.ref('base.cn').id,
        'city': 'Guangzhou', 'email': 'orders@gz-garments.example.com', 'property_purchase_currency_id': cn.id})
    ramesh = env['res.users'].search([('login', '=', 'ramesh@demo.com')])
    suresh = env['res.users'].search([('login', '=', 'suresh@demo.com')])
    for name, city, user in (('Surat Fashion Hub', 'Surat', ramesh), ('Rajkot Ready-Mades', 'Rajkot', suresh)):
        env['res.partner'].create({'name': name, 'is_company': True, 'city': city, 'state_id': env.ref('base.state_in_gj').id,
                                   'country_id': env.ref('base.in').id, 'user_id': user.id})
    tag = {n: env['product.tag'].create({'name': n}) for n in ('Clothing', 'Seasonal')}
    fast = env['product.tag'].search([('name', '=', 'Fast-moving')])
    Attr, Val = env['product.attribute'], env['product.attribute.value']
    size = Attr.create({'name': 'Size', 'create_variant': 'always'})
    colour = Attr.create({'name': 'Colour', 'create_variant': 'always'})
    sv = {n: Val.create({'name': n, 'attribute_id': size.id}) for n in ('S', 'M', 'L', 'XL', '30', '32', '34', '36')}
    cv = {n: Val.create({'name': n, 'attribute_id': colour.id}) for n in ('Black', 'White')}
    # name, vendor price (CNY), cost INR, sale INR, sizes, colours, tags
    items = [
        ('Cotton T-Shirt', 38, 437, 699, ('S', 'M', 'L', 'XL'), ('Black', 'White'), tag['Clothing'] + fast),
        ('Denim Jeans', 85, 978, 1499, ('30', '32', '34', '36'), (), tag['Clothing'] + fast),
        ('Cotton Kurti', 52, 598, 899, ('M', 'L', 'XL'), (), tag['Clothing']),
        ('Winter Jacket', 140, 1610, 2499, ('M', 'L', 'XL'), (), tag['Clothing'] + tag['Seasonal']),
    ]
    for name, vprice, cost, sale, sizes, colours, tags in items:
        lines = [Command.create({'attribute_id': size.id, 'value_ids': [Command.set([sv[x].id for x in sizes])]})]
        if colours:
            lines.append(Command.create({'attribute_id': colour.id, 'value_ids': [Command.set([cv[x].id for x in colours])]}))
        env['product.template'].create({
            'name': name, 'type': 'consu', 'is_storable': True, 'list_price': sale, 'standard_price': cost,
            'product_tag_ids': [Command.set(tags.ids)], 'attribute_line_ids': lines,
            'seller_ids': [Command.create({'partner_id': vendor.id, 'price': vprice, 'currency_id': cn.id,
                                           'min_qty': 1, 'delay': 25})],
        })


def _variant(env, name, *values):
    """Variant of a template by its attribute value names, e.g. ('Cotton T-Shirt', 'L', 'Black')."""
    for v in env['product.product'].search([('product_tmpl_id.name', '=', name)]):
        if {x.name for x in v.product_template_variant_value_ids} == set(values):
            return v
    raise ValueError((name, values))


def _crm(env):
    """CRM = China sourcing pipeline owned by the Purchase Manager (vendor opportunities -> RFQ/PO)."""
    pm = env['res.users'].search([('login', '=', 'purchase@demo.com')])
    team = env.ref('ie_demo.team_sourcing')
    team.write({'member_ids': [Command.link(pm.id)]}) if 'member_ids' in team._fields else None
    Stage, Tag, Partner = env['crm.stage'], env['crm.tag'], env['res.partner']
    names = {'New': 'Enquiry', 'Qualified': 'Quote / Samples', 'Proposition': 'Negotiation (RFQ)', 'Won': 'PO Placed'}
    for s in Stage.search([]):
        if s.name in names:
            s.name = names[s.name]
    st = {s.name: s for s in Stage.search([])}
    tags = {n: Tag.create({'name': n}) for n in ('Electronics', 'Fast-moving', 'Seasonal', 'New Vendor', 'Clothing')}
    v1 = Partner.search([('name', '=', 'Guangzhou Trading Co.')])
    v2 = Partner.search([('name', '=', 'Shenzhen Tech Supply Ltd')])
    vg = Partner.search([('name', '=', 'Guangzhou Garments Co.')])
    v3 = Partner.create({'name': 'Yiwu Festival Lights Co.', 'is_company': True, 'city': 'Yiwu',
                         'country_id': env.ref('base.cn').id, 'email': 'info@yiwu-lights.example.com',
                         'property_purchase_currency_id': env.ref('base.CNY').id})
    # name, vendor, stage, expected revenue (INR), tags, priority
    rows = [
        ('Guangzhou - speakers, earbuds, power banks', v1, 'Enquiry', 0, (), '0'),
        ('Guangzhou - speakers, earbuds, power banks (Apr batch)', v1, 'Negotiation (RFQ)', 0, ('Electronics', 'Fast-moving'), '2'),
        ('Shenzhen - smart watches & LED bulbs', v2, 'Negotiation (RFQ)', 0, ('Electronics',), '2'),
        ('Guangzhou - earbuds restock', v1, 'Negotiation (RFQ)', 0, ('Electronics', 'Fast-moving'), '2'),
        ('Shenzhen - smart watch reorder', v2, 'Negotiation (RFQ)', 0, ('Electronics',), '1'),
        ('Yiwu - Diwali festival lights (new vendor)', v3, 'Quote / Samples', 0, ('Seasonal', 'New Vendor'), '3'),
        ('Shenzhen - smart watch Gen2 samples', v2, 'Enquiry', 0, ('Electronics', 'New Vendor'), '1'),
        ('Garments - T-shirts, jeans & kurtis', vg, 'Enquiry', 0, ('Clothing', 'Fast-moving'), '2'),
        ('Garments - winter jackets', vg, 'Negotiation (RFQ)', 0, ('Clothing', 'Seasonal'), '2'),
        ('Garments - Diwali kurti collection', vg, 'Quote / Samples', 0, ('Clothing', 'Seasonal', 'New Vendor'), '3'),
    ]
    for name, vendor, stage, rev, tg, prio in rows:
        env['crm.lead'].create({
            'name': name, 'type': 'opportunity', 'user_id': pm.id, 'team_id': team.id, 'partner_id': vendor.id,
            'stage_id': st[stage].id, 'priority': prio, 'tag_ids': [Command.set([tags[t].id for t in tg])],
        })


def _product(env, name):
    return env['product.product'].search([('name', '=', name)], limit=1)


def _receive(picking, qty_by_product=None, backorder=True):
    """Validate a picking; qty_by_product limits received quantity (rest -> backorder)."""
    for move in picking.move_ids:
        qty = move.product_uom_qty
        if qty_by_product and move.product_id.name in qty_by_product:
            qty = qty_by_product[move.product_id.name]
        move.quantity = qty
        move.picked = True
    ctx = {'skip_backorder': True, 'skip_sms': True, 'mail_notrack': True}
    if not backorder:
        ctx['picking_ids_not_to_backorder'] = picking.ids
    picking.with_context(**ctx).button_validate()


# ----------------------------------------------------------------- purchases
def _purchases(env):
    PO = env['purchase.order']
    v1 = env['res.partner'].search([('name', '=', 'Guangzhou Trading Co.')])
    v2 = env['res.partner'].search([('name', '=', 'Shenzhen Tech Supply Ltd')])

    def opp(name):
        return env['crm.lead'].search([('name', '=', name)], limit=1).id

    def make(vendor, lines, opportunity=None):
        po = PO.create({
            'opportunity_id': opp(opportunity) if opportunity else False,
            'partner_id': vendor.id, 'currency_id': vendor.property_purchase_currency_id.id,
            'order_line': [Command.create({'product_id': _product(env, n).id, 'product_qty': q, 'price_unit': p})
                           for n, q, p in lines],
        })
        po.button_confirm()
        return po

    # PO1: China (CNY) - speakers short-shipped (480 of 500), rest on backorder
    po1 = make(v1, [('Bluetooth Speaker', 500, 40), ('Wireless Earbuds', 300, 28), ('Power Bank 10000mAh', 400, 55)],
              'Guangzhou - speakers, earbuds, power banks')
    _receive(po1.picking_ids[:1], {'Bluetooth Speaker': 480})
    # 20 speakers found defective -> moved to Defective location (not sellable)
    wh = env['stock.warehouse'].search([('company_id', '=', env.company.id)], limit=1)
    defective = env['stock.location'].search([('name', '=', 'Defective')], limit=1)
    sp = _product(env, 'Bluetooth Speaker')
    pick = env['stock.picking'].create({
        'picking_type_id': wh.int_type_id.id, 'location_id': wh.lot_stock_id.id, 'location_dest_id': defective.id,
        'origin': 'Defective pieces - ' + po1.name,
        'move_ids': [Command.create({'product_id': sp.id, 'product_uom_qty': 20,
                                     'location_id': wh.lot_stock_id.id, 'location_dest_id': defective.id,
                                     'description_picking': 'Defective Piece'})]})
    pick.action_confirm()
    _receive(pick)
    # PO2: Shenzhen (USD) - received in full
    po2 = make(v2, [('Smart Watch', 200, 22), ('LED Smart Bulb', 600, 1.8)], 'Shenzhen - smart watches & LED bulbs')
    _receive(po2.picking_ids[:1])
    # PO3: confirmed, still on the way (receipt pending)
    make(v1, [('Wireless Earbuds', 1000, 27)], 'Guangzhou - earbuds restock')
    # PO4: draft
    PO.create({'opportunity_id': opp('Shenzhen - smart watch reorder'), 'partner_id': v2.id, 'currency_id': v2.property_purchase_currency_id.id,
               'order_line': [Command.create({'product_id': _product(env, 'Smart Watch').id,
                                              'product_qty': 100, 'price_unit': 21})]})
    # PO5: clothing from Guangzhou Garments (CNY) - received in full
    vg = env['res.partner'].search([('name', '=', 'Guangzhou Garments Co.')])
    lines = [(('Cotton T-Shirt', sz, col), 100 if col == 'Black' else 80, 38) for col in ('Black', 'White') for sz in ('S', 'M', 'L', 'XL')]
    lines += [(('Denim Jeans', sz), 60, 85) for sz in ('30', '32', '34', '36')]
    lines += [(('Cotton Kurti', sz), 70, 52) for sz in ('M', 'L', 'XL')]
    po5 = PO.create({'opportunity_id': opp('Garments - T-shirts, jeans & kurtis'), 'partner_id': vg.id,
                     'currency_id': vg.property_purchase_currency_id.id,
                     'order_line': [Command.create({'product_id': _variant(env, *k).id, 'product_qty': q, 'price_unit': p})
                                    for k, q, p in lines]})
    po5.button_confirm()
    _receive(po5.picking_ids[:1])
    # PO6: winter jackets - confirmed, on the way
    po6 = PO.create({'opportunity_id': opp('Garments - winter jackets'), 'partner_id': vg.id,
                     'currency_id': vg.property_purchase_currency_id.id,
                     'order_line': [Command.create({'product_id': _variant(env, 'Winter Jacket', sz).id, 'product_qty': 50, 'price_unit': 140})
                                    for sz in ('M', 'L', 'XL')]})
    po6.button_confirm()


# --------------------------------------------------------------------- sales
def _sales(env):
    ramesh = env['res.users'].search([('login', '=', 'ramesh@demo.com')])
    suresh = env['res.users'].search([('login', '=', 'suresh@demo.com')])
    admin = env.ref('base.user_admin')

    def quote(user, customer, lines):
        partner = env['res.partner'].search([('name', '=', customer)], limit=1)
        so = env['sale.order'].with_user(user).create({
            'partner_id': partner.id, 'user_id': user.id,
            'order_line': [Command.create({'product_id': _product(env, n).id, 'product_uom_qty': q, 'price_unit': p})
                           for n, q, p in lines],
        })
        return so

    # history: one order already confirmed by Suresh and delivered by Admin
    so = quote(suresh, 'Om Mobile Hub', [('Wireless Earbuds', 50, 599), ('Power Bank 10000mAh', 20, 999)])
    so.with_user(suresh).action_confirm()
    for pick in so.picking_ids:
        _receive(pick.with_user(admin))
    # open quotations waiting for the salesperson to confirm (try these live)
    quote(ramesh, 'Shree Ram Electronics', [('Bluetooth Speaker', 100, 750)])
    quote(suresh, 'Krishna Traders', [('Smart Watch', 40, 2499), ('LED Smart Bulb', 100, 249)])
    quote(ramesh, 'Patel Gadgets', [('Power Bank 10000mAh', 60, 999), ('Wireless Earbuds', 80, 599)])
    # clothing quotations (variants)
    def quote_v(user, customer, lines):
        partner = env['res.partner'].search([('name', '=', customer)], limit=1)
        env['sale.order'].with_user(user).create({
            'partner_id': partner.id, 'user_id': user.id,
            'order_line': [Command.create({'product_id': _variant(env, *k).id, 'product_uom_qty': q, 'price_unit': p})
                           for k, q, p in lines]})
    quote_v(ramesh, 'Surat Fashion Hub', [(('Cotton T-Shirt', 'L', 'Black'), 40, 699), (('Cotton T-Shirt', 'M', 'Black'), 40, 699),
                                          (('Denim Jeans', '32'), 30, 1499)])
    quote_v(suresh, 'Rajkot Ready-Mades', [(('Cotton Kurti', 'L'), 50, 899), (('Cotton Kurti', 'M'), 50, 899)])
