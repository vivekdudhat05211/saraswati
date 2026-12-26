"""Clothing-only demo profile (db ie_clothing): products with size/colour variants, proper prices,
GST, wholesale pricelist, vendors, CRM sourcing, purchases + receipts, inventory management records
(defective, physical count, internal transfer, reordering rules) and salesperson quotations."""
from odoo import Command

# name, code, category, vendor key, vendor price, landed cost INR, sale price INR (ex-GST), sizes, colours, size extra, tags
PRODUCTS = [
    ('Cotton T-Shirt (Round Neck)', 'TS', 'Men', 'gz', 30, 410, 599, ('S', 'M', 'L', 'XL'), ('Black', 'White'), {'XL': 30}, ('Fast-moving',)),
    ('Polo T-Shirt', 'PL', 'Men', 'yw', 48, 650, 899, ('M', 'L', 'XL', 'XXL'), ('Navy', 'Maroon'), {'XXL': 50}, ('Fast-moving',)),
    ('Denim Jeans', 'DJ', 'Men', 'gz', 85, 1150, 1599, ('30', '32', '34', '36'), (), {}, ('Fast-moving',)),
    ('Cotton Kurti', 'KU', 'Women', 'gz', 52, 700, 949, ('S', 'M', 'L', 'XL'), (), {}, ()),
    ('Track Pants', 'TP', 'Men', 'yw', 40, 540, 749, ('M', 'L', 'XL'), (), {}, ()),
    ('Winter Jacket', 'WJ', 'Winter', 'nb', 18, 1780, 2499, ('M', 'L', 'XL'), ('Black', 'Olive'), {}, ('Seasonal',)),
]
GST = 5  # apparel up to Rs 2,500 per piece: 5% GST
WHOLESALE_RULES = ((10, 3), (50, 7), (100, 10))  # min qty -> % discount


def variant(env, tmpl, *values):
    for v in env['product.product'].search([('product_tmpl_id.name', '=', tmpl)]):
        if {x.name for x in v.product_template_variant_value_ids} == set(values):
            return v
    raise ValueError((tmpl, values))


def receive(picking, qty_by_variant=None):
    """Validate a receipt; qty_by_variant {product.product id: qty} limits quantity (rest -> backorder)."""
    for move in picking.move_ids:
        qty = move.product_uom_qty
        if qty_by_variant and move.product_id.id in qty_by_variant:
            qty = qty_by_variant[move.product_id.id]
        move.quantity = qty
        move.picked = True
    picking.with_context(skip_backorder=True, skip_sms=True, mail_notrack=True).button_validate()


def load(env):
    from .hooks import _user, PASSWORD
    cny, usd = env.ref('base.CNY'), env.ref('base.USD')
    inr = env.ref('base.INR')
    ind = env.ref('base.in'); gj = env.ref('base.state_in_gj')
    wh = env['stock.warehouse'].search([('company_id', '=', env.company.id)], limit=1)

    # ------------------------------------------------------------------ users
    _user(env, 'Accountant', 'accounts@demo.com', ['account.group_account_user'])
    ramesh = env['res.users'].search([('login', '=', 'ramesh@demo.com')])
    suresh = env['res.users'].search([('login', '=', 'suresh@demo.com')])
    pm = env['res.users'].search([('login', '=', 'purchase@demo.com')])
    admin = env.ref('base.user_admin')

    # ------------------------------------------------------------------ GST + pricelist
    Tax = env['account.tax'].with_context(active_test=False)
    gst = Tax.search([('name', '=', '5% GST S'), ('type_tax_use', '=', 'sale'), ('amount_type', '=', 'group')], limit=1)
    assert gst, 'India 5% GST (sale) tax not found - chart not loaded?'
    (gst | gst.children_tax_ids | Tax.search([('name', '=', '5% IGST S'), ('type_tax_use', '=', 'sale')])).write({'active': True})
    wholesale = env['product.pricelist'].create({
        'name': 'Wholesale (quantity discount)', 'currency_id': inr.id,
        'item_ids': [Command.create({'applied_on': '3_global', 'compute_price': 'percentage',
                                     'min_quantity': q, 'percent_price': pct}) for q, pct in WHOLESALE_RULES]})

    # ------------------------------------------------------------------ vendors, customers
    Partner = env['res.partner']
    cn = env.ref('base.cn')
    vendors = {
        'gz': Partner.create({'name': 'Guangzhou Garments Co.', 'is_company': True, 'country_id': cn.id, 'city': 'Guangzhou',
                              'email': 'orders@gz-garments.example.com', 'property_purchase_currency_id': cny.id}),
        'yw': Partner.create({'name': 'Yiwu Textile Trading Co.', 'is_company': True, 'country_id': cn.id, 'city': 'Yiwu',
                              'email': 'sales@yiwu-textile.example.com', 'property_purchase_currency_id': cny.id}),
        'nb': Partner.create({'name': 'Ningbo Apparel Export Co.', 'is_company': True, 'country_id': cn.id, 'city': 'Ningbo',
                              'email': 'export@ningbo-apparel.example.com', 'property_purchase_currency_id': usd.id}),
    }
    for name, city, user in (('Surat Fashion Hub', 'Surat', ramesh), ('Vadodara Trendz', 'Vadodara', ramesh),
                             ('Navsari Fashion Store', 'Navsari', ramesh), ('Rajkot Ready-Mades', 'Rajkot', suresh),
                             ('Ahmedabad Style Point', 'Ahmedabad', suresh), ('Bhavnagar Garments', 'Bhavnagar', suresh)):
        Partner.create({'name': name, 'is_company': True, 'city': city, 'state_id': gj.id, 'country_id': ind.id,
                        'user_id': user.id, 'property_product_pricelist': wholesale.id,
                        'phone': '+91 98250 %05d' % (abs(hash(name)) % 100000)})

    # ------------------------------------------------------------------ products
    Categ = env['product.category']
    root = Categ.create({'name': 'Clothing'})
    categs = {n: Categ.create({'name': n, 'parent_id': root.id}) for n in ('Men', 'Women', 'Winter')}
    tags = {n: env['product.tag'].create({'name': n}) for n in ('Clothing', 'Fast-moving', 'Seasonal')}
    Attr, Val = env['product.attribute'], env['product.attribute.value']
    size = Attr.create({'name': 'Size', 'create_variant': 'always'})
    colour = Attr.create({'name': 'Colour', 'create_variant': 'always'})
    sv = {n: Val.create({'name': n, 'attribute_id': size.id}) for n in ('S', 'M', 'L', 'XL', 'XXL', '30', '32', '34', '36')}
    cv = {n: Val.create({'name': n, 'attribute_id': colour.id}) for n in ('Black', 'White', 'Navy', 'Maroon', 'Olive')}
    counter = 0
    for name, code, cat, vk, vprice, cost, sale, sizes, colours, extra, tg in PRODUCTS:
        lines = [Command.create({'attribute_id': size.id, 'value_ids': [Command.set([sv[x].id for x in sizes])]})]
        if colours:
            lines.append(Command.create({'attribute_id': colour.id, 'value_ids': [Command.set([cv[x].id for x in colours])]}))
        vendor = vendors[vk]
        t = env['product.template'].create({
            'name': name, 'type': 'consu', 'is_storable': True, 'categ_id': categs[cat].id,
            'list_price': sale, 'standard_price': cost, 'taxes_id': [Command.set(gst.ids)],
            'product_tag_ids': [Command.set((tags['Clothing'] + sum((tags[x] for x in tg), env['product.tag'])).ids)],
            'attribute_line_ids': lines, 'sale_ok': True, 'purchase_ok': True,
            'seller_ids': [Command.create({'partner_id': vendor.id, 'price': vprice, 'currency_id': vendor.property_purchase_currency_id.id,
                                           'min_qty': 1, 'delay': 25, 'product_code': code})],
        })
        for ptav in t.attribute_line_ids.product_template_value_ids:
            if ptav.attribute_id == size and ptav.name in extra:
                ptav.price_extra = extra[ptav.name]
        for v in t.product_variant_ids:
            counter += 1
            v.write({'standard_price': cost, 'default_code': '-'.join([code] + [x.name for x in v.product_template_variant_value_ids]),
                     'barcode': '89010%07d' % counter})

    # ------------------------------------------------------------------ CRM sourcing pipeline
    team = env.ref('ie_demo.team_sourcing')
    Stage = env['crm.stage']
    for s in Stage.search([]):
        s.name = {'New': 'Enquiry', 'Qualified': 'Quote / Samples', 'Proposition': 'Negotiation (RFQ)', 'Won': 'PO Placed'}.get(s.name, s.name)
    st = {s.name: s for s in Stage.search([])}
    ctags = {n: env['crm.tag'].create({'name': n}) for n in ('Men', 'Women', 'Winter', 'Seasonal', 'New Vendor', 'Bulk Order')}
    opps = [
        ('Guangzhou - tees, jeans & kurtis (Q1 stock)', 'gz', 'Enquiry', ('Men', 'Women', 'Bulk Order'), '2'),
        ('Yiwu - polo & track pants', 'yw', 'Enquiry', ('Men', 'Bulk Order'), '2'),
        ('Ningbo - winter jackets (USD)', 'nb', 'Enquiry', ('Men', 'Winter', 'Seasonal'), '3'),
        ('Guangzhou - kurti reorder', 'gz', 'Negotiation (RFQ)', ('Women',), '1'),
        ('Guangzhou - Diwali kurti collection', 'gz', 'Quote / Samples', ('Women', 'Seasonal'), '3'),
        ('Ningbo - rain jacket samples', 'nb', 'Enquiry', ('Winter', 'New Vendor'), '1'),
    ]
    for name, vk, stage, tg, prio in opps:
        env['crm.lead'].create({'name': name, 'type': 'opportunity', 'user_id': pm.id, 'team_id': team.id,
                                'partner_id': vendors[vk].id, 'stage_id': st[stage].id, 'priority': prio,
                                'tag_ids': [Command.set([ctags[t].id for t in tg])]})

    def opp(name):
        return env['crm.lead'].search([('name', '=', name)], limit=1).id

    # ------------------------------------------------------------------ purchases
    PO = env['purchase.order']

    def make(vk, opp_name, lines, confirm=True):
        v = vendors[vk]
        po = PO.create({'opportunity_id': opp(opp_name), 'partner_id': v.id, 'currency_id': v.property_purchase_currency_id.id,
                        'user_id': pm.id,
                        'order_line': [Command.create({'product_id': variant(env, *k).id, 'product_qty': q, 'price_unit': p})
                                       for k, q, p in lines]})
        if confirm:
            po.button_confirm()
        return po

    T = 'Cotton T-Shirt (Round Neck)'
    po1_lines = []
    for col, qs in (('Black', (60, 120, 120, 60)), ('White', (40, 80, 80, 40))):
        po1_lines += [((T, sz, col), q, 30) for sz, q in zip(('S', 'M', 'L', 'XL'), qs)]
    po1_lines += [(('Denim Jeans', sz), q, 85) for sz, q in zip(('30', '32', '34', '36'), (60, 100, 100, 60))]
    po1_lines += [(('Cotton Kurti', sz), q, 52) for sz, q in zip(('S', 'M', 'L', 'XL'), (40, 80, 80, 40))]
    po1 = make('gz', 'Guangzhou - tees, jeans & kurtis (Q1 stock)', po1_lines)
    # supplier short-shipped: jeans 36 (50 of 60) and kurti XL (30 of 40) -> backorder for the rest
    receive(po1.picking_ids[:1], {variant(env, 'Denim Jeans', '36').id: 50, variant(env, 'Cotton Kurti', 'XL').id: 30})

    po2_lines = []
    for col, qs in (('Navy', (60, 100, 80, 40)), ('Maroon', (40, 80, 60, 30))):
        po2_lines += [(('Polo T-Shirt', sz, col), q, 48) for sz, q in zip(('M', 'L', 'XL', 'XXL'), qs)]
    po2_lines += [(('Track Pants', sz), q, 40) for sz, q in zip(('M', 'L', 'XL'), (80, 120, 80))]
    po2 = make('yw', 'Yiwu - polo & track pants', po2_lines)
    receive(po2.picking_ids[:1])

    po3_lines = []
    for col, qs in (('Black', (50, 80, 50)), ('Olive', (30, 50, 30))):
        po3_lines += [(('Winter Jacket', sz, col), q, 18) for sz, q in zip(('M', 'L', 'XL'), qs)]
    make('nb', 'Ningbo - winter jackets (USD)', po3_lines)   # confirmed, in transit

    make('gz', 'Guangzhou - kurti reorder', [(('Cotton Kurti', sz), 50, 51) for sz in ('S', 'M', 'L', 'XL')], confirm=False)  # draft

    # ------------------------------------------------------------------ inventory management records
    defective = env['stock.location'].create({'name': 'Defective', 'usage': 'internal'})   # outside WH tree: not sellable
    showroom = env['stock.location'].create({'name': 'Showroom Display', 'usage': 'internal', 'location_id': wh.lot_stock_id.id})
    Picking = env['stock.picking']

    def internal(src, dst, lines, origin):
        p = Picking.create({'picking_type_id': wh.int_type_id.id, 'location_id': src.id, 'location_dest_id': dst.id, 'origin': origin,
                            'move_ids': [Command.create({'product_id': variant(env, *k).id, 'product_uom_qty': q,
                                                         'location_id': src.id, 'location_dest_id': dst.id,
                                                         'description_picking': origin}) for k, q in lines]})
        p.action_confirm()
        receive(p)
        return p
    internal(wh.lot_stock_id, defective, [((T, 'L', 'Black'), 6), (('Denim Jeans', '32'), 4)], 'Defective pieces - ' + po1.name)
    internal(wh.lot_stock_id, showroom, [((T, 'M', 'Black'), 10), (('Cotton Kurti', 'M'), 8), (('Polo T-Shirt', 'L', 'Navy'), 6)], 'Showroom display stock')
    # physical count (inventory adjustment): shortage / excess found
    Quant = env['stock.quant'].with_context(inventory_mode=True)
    for key, counted in (((T, 'M', 'White'), 78), (('Cotton Kurti', 'L'), 79), (('Polo T-Shirt', 'L', 'Navy'), 95)):
        v = variant(env, *key)
        q = Quant.search([('product_id', '=', v.id), ('location_id', '=', wh.lot_stock_id.id)])
        q.inventory_quantity = counted
        q.action_apply_inventory()
    # reordering rules (manual trigger -> shown on Replenishment, no auto RFQ)
    for key, mn, mx in (((T, 'L', 'Black'), 150, 300), ((T, 'M', 'Black'), 150, 300), (('Denim Jeans', '32'), 100, 200),
                        (('Denim Jeans', '34'), 100, 200), (('Cotton Kurti', 'M'), 100, 200), (('Polo T-Shirt', 'L', 'Navy'), 100, 200)):
        env['stock.warehouse.orderpoint'].create({'product_id': variant(env, *key).id, 'location_id': wh.lot_stock_id.id,
                                                  'warehouse_id': wh.id, 'product_min_qty': mn, 'product_max_qty': mx, 'trigger': 'manual'})

    # ------------------------------------------------------------------ sales (pricelist drives the unit price)
    def quote(user, customer, lines, confirm=False):
        partner = Partner.search([('name', '=', customer)], limit=1)
        so = env['sale.order'].with_user(user).create({
            'partner_id': partner.id, 'user_id': user.id, 'pricelist_id': wholesale.id,
            'order_line': [Command.create({'product_id': variant(env, *k).id, 'product_uom_qty': q}) for k, q in lines]})
        if confirm:
            so.with_user(user).action_confirm()
            for p in so.picking_ids:
                receive(p.with_user(admin))
        return so
    quote(suresh, 'Ahmedabad Style Point', [((T, 'L', 'Black'), 50), ((T, 'M', 'Black'), 40), (('Denim Jeans', '34'), 30)], confirm=True)   # S00001 history, delivered
    quote(ramesh, 'Surat Fashion Hub', [((T, 'L', 'Black'), 60), ((T, 'M', 'White'), 40), (('Denim Jeans', '32'), 50)])                     # S00002
    quote(suresh, 'Rajkot Ready-Mades', [(('Cotton Kurti', 'S'), 40), (('Cotton Kurti', 'M'), 60), (('Cotton Kurti', 'L'), 50)])             # S00003
    quote(ramesh, 'Vadodara Trendz', [(('Polo T-Shirt', 'L', 'Navy'), 50), (('Polo T-Shirt', 'XL', 'Maroon'), 30), (('Track Pants', 'L'), 40)])  # S00004
    quote(suresh, 'Bhavnagar Garments', [(('Track Pants', 'M'), 20), (('Cotton T-Shirt (Round Neck)', 'XL', 'White'), 12)])               # S00005 (small, 3% tier)
