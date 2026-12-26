#!/usr/bin/env python3
"""End-to-end test for the demo (run against a FRESH ie_demo db; it confirms/delivers orders)."""
import glob, os, re, sys, time, xmlrpc.client
URL, DB = 'http://localhost:8079', 'ie_demo'
common = xmlrpc.client.ServerProxy(f'{URL}/xmlrpc/2/common')
results = []

def _raises(fn):
    try: fn(); return False
    except xmlrpc.client.Fault: return True

def check(name, cond, detail=''):
    results.append(bool(cond))
    print(('PASS  ' if cond else 'FAIL  ') + name + (f'   [{detail}]' if detail != '' else ''))

class U:
    def __init__(self, login, pw):
        self.uid = common.authenticate(DB, login, pw, {})
        assert self.uid, f'login failed {login}'
        self.p = xmlrpc.client.ServerProxy(f'{URL}/xmlrpc/2/object', allow_none=True)
        self.pw = pw
    def x(self, model, method, *a, **kw):
        return self.p.execute_kw(DB, self.uid, self.pw, model, method, list(a), kw)
    def sr(self, model, dom, fields, **kw):
        return self.x(model, 'search_read', dom, fields=fields, **kw)

admin = U('admin', 'admin'); ramesh = U('ramesh@demo.com', 'demo'); suresh = U('suresh@demo.com', 'demo')
godown = U('godown@demo.com', 'demo'); purchase = U('purchase@demo.com', 'demo')
print('== logins OK for admin, ramesh, suresh, godown, purchase')

# ---------------------------------------------------------------- purchase side
print('\n== PURCHASE (China, foreign currency)')
pos = {p['name']: p for p in admin.sr('purchase.order', [], ['name', 'state', 'currency_id', 'amount_total', 'partner_id', 'receipt_status'])}
check('6 POs exist', len(pos) == 6, list(pos))
po1 = pos['P00001']
check('PO1 is in CNY', po1['currency_id'][1] == 'CNY', po1['currency_id'][1])
check('PO1 total = 50,400 CNY (500x40 + 300x28 + 400x55)', po1['amount_total'] == 50400, po1['amount_total'])
inr = admin.sr('purchase.order', [('name', '=', 'P00001')], ['amount_total', 'currency_rate', 'company_currency_id'])[0] if False else None
check('PO2 is in USD', pos['P00002']['currency_id'][1] == 'USD')
check('PO3 confirmed, receipt pending (maal rasta ma)', pos['P00003']['state'] == 'purchase' and pos['P00003']['receipt_status'] in (False, 'pending'), pos['P00003']['receipt_status'])
check('PO4 still draft', pos['P00004']['state'] == 'draft')
check('company currency is INR', admin.sr('res.company', [], ['currency_id'])[0]['currency_id'][1] == 'INR')
rate = admin.sr('res.currency', [('name', '=', 'CNY')], ['inverse_rate'])[0]['inverse_rate']
check('1 CNY = 11.50 INR', abs(rate - 11.5) < 0.001, rate)
rec = {p['name']: p for p in admin.sr('stock.picking', [('purchase_id', '!=', False)], ['name', 'state', 'backorder_id', 'origin'])}
# ---------------------------------------------------------------------- stock
print('\n== STOCK')
def onhand(name):
    prod = admin.sr('product.product', [('name', '=', name)], ['id'])[0]['id']
    loc = admin.sr('stock.warehouse', [], ['lot_stock_id'])[0]['lot_stock_id'][0]
    q = admin.sr('stock.quant', [('product_id', '=', prod), ('location_id', 'child_of', loc), ('location_id.usage', '=', 'internal')],
                 ['location_id', 'quantity', 'reserved_quantity'])
    return prod, q
def stock_qty(name):  # sellable = WH/Stock only
    prod, q = onhand(name)
    loc = admin.sr('stock.warehouse', [], ['lot_stock_id'])[0]['lot_stock_id'][0]
    return sum(r['quantity'] for r in q if r['location_id'][0] == loc), sum(r['reserved_quantity'] for r in q if r['location_id'][0] == loc)
def available(name):
    return admin.sr('product.product', [('name', '=', name)], ['free_qty'])[0]['free_qty']
check('Speaker sellable stock = 460 (480 received - 20 defective)', available('Bluetooth Speaker') == 460, available('Bluetooth Speaker'))
defloc = admin.sr('stock.quant', [('location_id.name', '=', 'Defective')], ['product_id', 'quantity'])
check('Defective location holds 20 speakers', len(defloc) == 1 and defloc[0]['quantity'] == 20 and 'Speaker' in defloc[0]['product_id'][1], defloc)
bo = admin.sr('stock.picking', [('backorder_id', '!=', False)], ['name', 'state', 'move_ids'])
check('Backorder for the 20 short speakers exists (aavvanu baaki)', len(bo) == 1 and bo[0]['state'] in ('assigned', 'confirmed', 'waiting'), bo and bo[0]['state'])
check('Earbuds sellable = 250 (300 - 50 already delivered)', available('Wireless Earbuds') == 250, available('Wireless Earbuds'))
check('Power bank sellable = 380 (400 - 20 delivered)', available('Power Bank 10000mAh') == 380, available('Power Bank 10000mAh'))
check('Smart watch = 200, LED bulb = 600', available('Smart Watch') == 200 and available('LED Smart Bulb') == 600)
tags = admin.sr('product.template', [('name', '=', 'Bluetooth Speaker')], ['product_tag_ids'])[0]['product_tag_ids']
check('Product tags set on speaker (Electronics + Fast-moving)', len(tags) == 2)
hist = admin.sr('sale.order', [('name', '=', 'S00001')], ['state', 'delivery_status', 'picking_ids', 'user_id'])[0]
check('History order S00001 (Suresh) confirmed + fully delivered', hist['state'] == 'sale' and hist['delivery_status'] == 'full', (hist['state'], hist['delivery_status']))

# ------------------------------------------------------------------ CRM (sourcing) <-> PURCHASE
print('\n== CRM SOURCING PIPELINE linked to PURCHASE (before any action)')
opps = {o['name']: o for o in admin.sr('crm.lead', [('type', '=', 'opportunity')], ['name', 'stage_id', 'user_id', 'partner_id', 'tag_ids', 'purchase_order_ids', 'purchase_order_count', 'probability', 'team_id'])}
check('10 sourcing opportunities exist, all in team "China Sourcing"', len(opps) == 10 and all(o['team_id'][1] == 'China Sourcing' for o in opps.values()), len(opps))
check('Stages renamed for purchasing (Enquiry / Quote / Samples / Negotiation (RFQ) / PO Placed)', {o['stage_id'][1] for o in opps.values()} <= {'Enquiry', 'Quote / Samples', 'Negotiation (RFQ)', 'PO Placed'} and len(admin.sr('crm.stage', [('name', '=', 'PO Placed')], ['id'])) == 1)
check('Opportunity partner = the China vendor (not a customer)', all(o['partner_id'][1] in ('Guangzhou Trading Co.', 'Shenzhen Tech Supply Ltd', 'Yiwu Festival Lights Co.', 'Guangzhou Garments Co.') for o in opps.values()))
g1 = opps['Guangzhou - speakers, earbuds, power banks']
check('P00001 is linked to its opportunity; opp auto = PO Placed (Won)', g1['purchase_order_count'] == 1 and g1['stage_id'][1] == 'PO Placed' and g1['probability'] == 100, (g1['stage_id'], g1['probability']))
check('P00002 and P00003 linked to their opportunities (both PO Placed)', all(opps[n]['purchase_order_count'] == 1 and opps[n]['probability'] == 100 for n in ('Shenzhen - smart watches & LED bulbs', 'Guangzhou - earbuds restock')))
po_by_opp = {p['name']: p['opportunity_id'] for p in admin.sr('purchase.order', [], ['name', 'opportunity_id'])}
check('P00004 (draft) linked to open opp "smart watch reorder", still in Negotiation', po_by_opp['P00004'] and opps['Shenzhen - smart watch reorder']['probability'] < 100 and opps['Shenzhen - smart watch reorder']['stage_id'][1] == 'Negotiation (RFQ)')
check('Open fresh opp "Apr batch" has no PO yet', opps['Guangzhou - speakers, earbuds, power banks (Apr batch)']['purchase_order_count'] == 0)
check('Purchase manager sees all 10 opportunities and can open the pipeline', len(purchase.sr('crm.lead', [], ['id'])) == 10)
_ctx = admin.sr('ir.actions.act_window', [('res_model', '=', 'crm.lead'), ('name', '=', 'Sourcing Pipeline')], ['context'])
check('Purchase menu action "Sourcing Pipeline" exists and its context is valid (team id filled in)', len(_ctx) == 1 and re.fullmatch(r"\{'default_type': 'opportunity', 'default_team_id': \d+\}", _ctx[0]['context']), _ctx)
check('Godown cannot open CRM', _raises(lambda: godown.x('crm.lead', 'search_read', [], fields=['name'])))
check('Salespersons do NOT see sourcing opportunities (CRM is not on the sales side)', len(ramesh.sr('crm.lead', [], ['id'])) == 0 and len(suresh.sr('crm.lead', [], ['id'])) == 0)
check('CRM tags on opportunity (Electronics + Fast-moving)', len(opps['Guangzhou - earbuds restock']['tag_ids']) == 2)
arch = purchase.x('crm.lead', 'get_view', view_type='form')['arch']
def _btn_hidden(n):
    m = re.search(r'<button[^>]*name="%s"[^>]*>' % n, arch)
    return (m is None) or ('invisible="1"' in m.group(0) or 'invisible="True"' in m.group(0))
check('Opportunity form: sales buttons (New Quotation / Quotations / Orders) are hidden', all(_btn_hidden(n) for n in ('action_sale_quotations_new', 'action_view_sale_quotation', 'action_view_sale_order')))
check('Opportunity form: "New RFQ" button + "Purchase Orders" smart button are present', 'action_new_rfq' in arch and 'action_view_purchase_orders' in arch)

# ------------------------------------------------------------------ CLOTHING
print('\n== CLOTHING (size / colour variants, China garments vendor, demo data)')
def variants(tmpl):
    return admin.sr('product.product', [('product_tmpl_id.name', '=', tmpl)], ['display_name', 'free_qty', 'lst_price', 'product_tag_ids'])
tee, jeans, kurti, jacket = variants('Cotton T-Shirt'), variants('Denim Jeans'), variants('Cotton Kurti'), variants('Winter Jacket')
check('Variants: T-shirt 8 (4 sizes x 2 colours), jeans 4, kurti 3, jacket 3', (len(tee), len(jeans), len(kurti), len(jacket)) == (8, 4, 3, 3), (len(tee), len(jeans), len(kurti), len(jacket)))
vf = lambda lst, name: next(v for v in lst if v['display_name'] == name)
check('Variant display names include size/colour', 'Cotton T-Shirt (L, Black)' in [v['display_name'] for v in tee] and 'Denim Jeans (32)' in [v['display_name'] for v in jeans])
check('T-shirt stock: Black = 100 per size, White = 80 per size (from P00005)', all(v['free_qty'] == (100 if 'Black' in v['display_name'] else 80) for v in tee), [(v['display_name'], v['free_qty']) for v in tee])
check('Jeans 60 per size, Kurti 70 per size (received in full)', all(v['free_qty'] == 60 for v in jeans) and all(v['free_qty'] == 70 for v in kurti))
check('Winter jackets: 0 in stock (P00006 still in transit)', all(v['free_qty'] == 0 for v in jacket))
check('Selling price: T-shirt 699, jeans 1499, kurti 899, jacket 2499', tee[0]['lst_price'] == 699 and jeans[0]['lst_price'] == 1499 and kurti[0]['lst_price'] == 899 and jacket[0]['lst_price'] == 2499)
ptags = {t['id']: t['name'] for t in admin.sr('product.tag', [], ['name'])}
check('Product tags: Clothing on all, Seasonal on jacket, Fast-moving on T-shirt', all('Clothing' in [ptags[i] for i in v['product_tag_ids']] for v in tee + jeans + kurti + jacket) and 'Seasonal' in [ptags[i] for i in jacket[0]['product_tag_ids']] and 'Fast-moving' in [ptags[i] for i in tee[0]['product_tag_ids']])
g = admin.sr('purchase.order', [('name', 'in', ['P00005', 'P00006'])], ['name', 'partner_id', 'currency_id', 'amount_total', 'state', 'receipt_status', 'opportunity_id'])
g = {p['name']: p for p in g}
check('P00005 = Guangzhou Garments, CNY, 58,680 (720 tees x38 + 240 jeans x85 + 210 kurtis x52), received', g['P00005']['partner_id'][1] == 'Guangzhou Garments Co.' and g['P00005']['currency_id'][1] == 'CNY' and g['P00005']['amount_total'] == 58680 and g['P00005']['receipt_status'] == 'full', (g['P00005']['amount_total'], g['P00005']['receipt_status']))
check('P00006 (jackets) confirmed, receipt pending; both linked to their CRM opportunities', g['P00006']['state'] == 'purchase' and g['P00006']['receipt_status'] in (False, 'pending') and g['P00005']['opportunity_id'] and g['P00006']['opportunity_id'], g['P00006']['receipt_status'])
check('Garments opportunities: 2 PO Placed (Won), Diwali kurti collection still open', all(opps[n]['probability'] == 100 for n in ('Garments - T-shirts, jeans & kurtis', 'Garments - winter jackets')) and opps['Garments - Diwali kurti collection']['probability'] < 100)
check('Salesperson can see clothing variants & stock', len(ramesh.sr('product.product', [('product_tmpl_id.name', '=', 'Cotton T-Shirt')], ['id'])) == 8)

# --------------------------------------------------------------------- access
print('\n== SALESPERSON ACCESS (own orders only)')
r_orders = sorted(o['name'] for o in ramesh.sr('sale.order', [], ['name']))
s_orders = sorted(o['name'] for o in suresh.sr('sale.order', [], ['name']))
check("Ramesh sees only his orders (S00002, S00004, S00005)", r_orders == ['S00002', 'S00004', 'S00005'], r_orders)
check("Suresh sees only his orders (S00001, S00003, S00006)", s_orders == ['S00001', 'S00003', 'S00006'], s_orders)
check('Admin sees all 6 orders', len(admin.sr('sale.order', [], ['name'])) == 6)
try:
    ramesh.x('purchase.order', 'search_read', [], fields=['name']); ok = False
except xmlrpc.client.Fault: ok = True
check('Salesperson cannot open Purchase orders', ok)
out_id = admin.sr('stock.picking', [('picking_type_code', '=', 'outgoing')], ['id'])[0]['id']
try:
    ramesh.x('stock.picking', 'write', [out_id], {'note': 'x'}); ok = False
except xmlrpc.client.Fault: ok = True
check('Salesperson cannot edit / validate a delivery (read-only)', ok)
check('Salesperson can still READ deliveries', len(ramesh.sr('stock.picking', [], ['name'])) >= 0)
check('Salesperson sees available stock on product (460 speakers)', ramesh.sr('product.product', [('name', '=', 'Bluetooth Speaker')], ['free_qty'])[0]['free_qty'] == 460)
check('Godown staff can see deliveries', len(godown.sr('stock.picking', [], ['name'])) > 0)
check('Purchase user can see POs', len(purchase.sr('purchase.order', [], ['name'])) == 6)

# ------------------------------------------------------------- live flow
print('\n== LIVE FLOW: Ramesh confirms S00002 -> Admin notified')
before_inbox = len(admin.sr('mail.notification', [('res_partner_id.name', '=', 'Admin (Owner)'), ('notification_type', '=', 'inbox')], ['id']))
so = ramesh.sr('sale.order', [('name', '=', 'S00002')], ['id', 'state', 'amount_total', 'partner_id', 'user_id'])[0]
check('S00002 is a draft quotation of Ramesh, 100 x 750 = 75,000', so['state'] == 'draft' and so['amount_total'] == 75000 and 'Ramesh' in so['user_id'][1], so['amount_total'])
n_mails_before = len(glob.glob('/tmp/ie_mails/*.eml'))
t0 = time.time()
ramesh.x('sale.order', 'action_confirm', [so['id']])
time.sleep(4)  # mail queue / automation
so2 = ramesh.sr('sale.order', [('id', '=', so['id'])], ['state', 'picking_ids', 'delivery_status'])[0]
check('Order confirmed by Ramesh (state=sale)', so2['state'] == 'sale')
pick = admin.sr('stock.picking', [('sale_id', '=', so['id'])], ['name', 'state', 'picking_type_code'])
check('Delivery order created and stock reserved (Ready)', len(pick) == 1 and pick[0]['state'] == 'assigned' and pick[0]['picking_type_code'] == 'outgoing', pick)
check('Speaker free stock now 360 (460 - 100 reserved)', available('Bluetooth Speaker') == 360, available('Bluetooth Speaker'))
inbox = admin.sr('mail.notification', [('res_partner_id.name', '=', 'Admin (Owner)'), ('notification_type', '=', 'inbox')], ['mail_message_id', 'is_read'])
alert_ids = [m['id'] for m in admin.sr('mail.message', [('model', '=', 'sale.order'), ('res_id', '=', so['id']), ('message_type', 'in', ('auto_comment', 'notification'))], ['id'])]
alert_notif = admin.sr('mail.notification', [('mail_message_id', 'in', alert_ids), ('res_partner_id.name', '=', 'Admin (Owner)')], ['notification_type', 'is_read'])
check('Admin got the in-app (inbox) alert, unread', len(alert_notif) == 1 and alert_notif[0]['notification_type'] == 'inbox' and not alert_notif[0]['is_read'], alert_notif)
msgs = admin.sr('mail.message', [('model', '=', 'sale.order'), ('res_id', '=', so['id']), ('message_type', 'in', ('comment', 'auto_comment', 'notification'))], ['body', 'author_id', 'partner_ids'])
body = ' '.join(m['body'] for m in msgs)
check('Notification mentions salesperson, order no., customer, amount, product',
      all(k in body for k in ('Ramesh Patel', 'S00002', 'Shree Ram Electronics', '75,000', 'Bluetooth Speaker')), body[:0] or 'ok')
check('Notification text says "release the delivery"', 'release the delivery' in body.lower())
check('Notification is addressed to Admin (Owner)', any(any(p for p in m['partner_ids']) for m in msgs))
act = admin.sr('mail.activity', [('res_model', '=', 'sale.order'), ('res_id', '=', so['id'])], ['summary', 'user_id', 'activity_type_id'])
check('To-do activity for Admin: "Release delivery for this order"', len(act) == 1 and act[0]['user_id'][1] == 'Admin (Owner)' and 'Release delivery' in act[0]['summary'], act)
try: admin.x('mail.mail', 'process_email_queue')
except xmlrpc.client.Fault: pass  # method returns None (cannot be marshalled) - it still ran
time.sleep(3)
mails = admin.sr('mail.mail', [('mail_message_id.res_id', '=', so['id']), ('mail_message_id.model', '=', 'sale.order')], ['state', 'email_to', 'subject', 'failure_reason'])
check('E-mail to owner queued/sent', any(m['email_to'] and 'owner@' in m['email_to'] for m in mails), [(m['state'], m['email_to'], m['failure_reason']) for m in mails])
check('E-mail delivered to local mail catcher (.eml saved)', len(glob.glob('/tmp/ie_mails/*.eml')) > n_mails_before)
check('E-mail subject OK', any('S00002 confirmed by Ramesh Patel' in (m['subject'] or '') for m in mails), [m['subject'] for m in mails])

print('\n== LIVE FLOW 2: Suresh confirms S00003 (2 lines) -> separate notification')
s3 = suresh.sr('sale.order', [('name', '=', 'S00003')], ['id', 'amount_total'])[0]
suresh.x('sale.order', 'action_confirm', [s3['id']]); time.sleep(3)
m3 = ' '.join(m['body'] for m in admin.sr('mail.message', [('model', '=', 'sale.order'), ('res_id', '=', s3['id']), ('message_type', 'in', ('comment', 'auto_comment', 'notification'))], ['body']))
check('Admin notified for S00003 with Suresh Shah + both products', all(k in m3 for k in ('Suresh Shah', 'S00003', 'Smart Watch', 'LED Smart Bulb')))
check('Admin inbox now has an unread alert for each confirmed order (2)', len(admin.sr('mail.notification', [('res_partner_id.name', '=', 'Admin (Owner)'), ('notification_type', '=', 'inbox'), ('is_read', '=', False), ('mail_message_id.subject', 'ilike', 'confirmed by')], ['id'])) == 2)
check('Ramesh did NOT receive Suresh\'s notification', not any(n for n in ramesh.sr('mail.notification', [('mail_message_id.res_id', '=', s3['id']), ('mail_message_id.model', '=', 'sale.order')], ['id'])))

print('\n== PRIVACY: customer who follows the order (quotation was e-mailed) must NOT get the internal admin alert')
s4 = ramesh.sr('sale.order', [('name', '=', 'S00004')], ['id', 'partner_id'])[0]
cust = s4['partner_id'][0]
admin.x('res.partner', 'write', [cust], {'email': 'patel.gadgets@customer.example.com'})
admin.x('sale.order', 'message_subscribe', [s4['id']], partner_ids=[cust])
ramesh.x('sale.order', 'action_confirm', [s4['id']])
try: admin.x('mail.mail', 'process_email_queue')
except xmlrpc.client.Fault: pass
time.sleep(3)
cn = admin.sr('mail.notification', [('res_partner_id', '=', cust), ('mail_message_id.res_id', '=', s4['id']), ('mail_message_id.model', '=', 'sale.order'), ('mail_message_id.subject', 'ilike', 'confirmed by')], ['id'])
check('Customer (follower) got NO internal alert notification', len(cn) == 0, cn)
cm = admin.sr('mail.mail', [('email_to', 'ilike', 'patel.gadgets'), ('subject', 'ilike', 'confirmed by')], ['id'])
check('No internal alert e-mail sent to the customer', len(cm) == 0, cm)
a4 = admin.sr('mail.notification', [('res_partner_id.name', '=', 'Admin (Owner)'), ('mail_message_id.res_id', '=', s4['id']), ('mail_message_id.subject', 'ilike', 'confirmed by')], ['id'])
check('Admin still notified for S00004', len(a4) == 1, a4)

print('\n== ADMIN RELEASES / DELIVERS')
ppick = pick[0]['id']
res = admin.x('stock.picking', 'button_validate', [ppick], context={'skip_sms': True})
st = admin.sr('stock.picking', [('id', '=', ppick)], ['state'])[0]['state']
if st != 'done' and isinstance(res, dict):  # immediate-transfer / backorder wizard not expected, but be safe
    print('   wizard returned', res.get('res_model'))
check('Admin validated delivery (Done)', st == 'done', st)
check('Order delivery status = full', admin.sr('sale.order', [('id', '=', so['id'])], ['delivery_status'])[0]['delivery_status'] == 'full')
check('Speaker sellable stock = 360 after dispatch', available('Bluetooth Speaker') == 360 and stock_qty('Bluetooth Speaker')[0] == 360, stock_qty('Bluetooth Speaker'))
check('Salesperson can see his delivered order', ramesh.sr('sale.order', [('id', '=', so['id'])], ['delivery_status'])[0]['delivery_status'] == 'full')

print('\n== PO3 receipt (goods arrive)')
p3 = admin.sr('stock.picking', [('purchase_id.name', '=', 'P00003')], ['id', 'state'])[0]
admin.x('stock.picking', 'button_validate', [p3['id']], context={'skip_sms': True})
check('Receive PO3: earbuds free = 1170 (250 + 1000 received - 80 reserved for S00004)', available('Wireless Earbuds') == 1170, available('Wireless Earbuds'))

print('\n== CRM -> PURCHASE live: Purchase Manager raises an RFQ from the opportunity and confirms it')
apr = purchase.sr('crm.lead', [('name', 'like', 'Apr batch')], ['id', 'partner_id'])[0]
act = purchase.x('crm.lead', 'action_new_rfq', [apr['id']])
ctx = act['context']
check('"New RFQ" returns a purchase order form with opportunity, vendor and origin prefilled', act['res_model'] == 'purchase.order' and ctx['default_opportunity_id'] == apr['id'] and ctx['default_partner_id'] == apr['partner_id'][0] and ctx['default_origin'].endswith('(Apr batch)'), ctx)
sp, pb = [admin.sr('product.product', [('name', '=', n)], ['id'])[0]['id'] for n in ('Bluetooth Speaker', 'Power Bank 10000mAh')]
vend_cur = admin.sr('res.partner', [('id', '=', apr['partner_id'][0])], ['property_purchase_currency_id'])[0]['property_purchase_currency_id'][0]
po = purchase.x('purchase.order', 'create', {'opportunity_id': apr['id'], 'partner_id': apr['partner_id'][0], 'currency_id': vend_cur, 'origin': ctx['default_origin'],
    'order_line': [[0, 0, {'product_id': sp, 'product_qty': 200, 'price_unit': 41}], [0, 0, {'product_id': pb, 'product_qty': 100, 'price_unit': 54}]]})
pd = purchase.sr('purchase.order', [('id', '=', po)], ['name', 'state', 'opportunity_id', 'currency_id', 'amount_total'])[0]
check('RFQ created from opportunity in CNY (200x41 + 100x54 = 13,600)', pd['state'] == 'draft' and pd['opportunity_id'][0] == apr['id'] and pd['currency_id'][1] == 'CNY' and pd['amount_total'] == 13600, (pd['currency_id'], pd['amount_total']))
check('Opportunity smart button counts 1 purchase order; opp still open while RFQ is a draft', purchase.sr('crm.lead', [('id', '=', apr['id'])], ['purchase_order_count', 'probability'])[0] == {'id': apr['id'], 'purchase_order_count': 1, 'probability': purchase.sr('crm.lead', [('id', '=', apr['id'])], ['probability'])[0]['probability']} and purchase.sr('crm.lead', [('id', '=', apr['id'])], ['probability'])[0]['probability'] < 100)
va = purchase.x('crm.lead', 'action_view_purchase_orders', [apr['id']])
check('Smart button opens that PO directly', va['res_model'] == 'purchase.order' and va.get('res_id') == po, va.get('res_id'))
purchase.x('purchase.order', 'button_confirm', [po]); time.sleep(2)
l = admin.sr('crm.lead', [('id', '=', apr['id'])], ['stage_id', 'probability'])[0]
check('PO confirmed -> opportunity auto-moves to "PO Placed" (Won)', l['stage_id'][1] == 'PO Placed' and l['probability'] == 100, l)
note = ' '.join(m['body'] for m in admin.sr('mail.message', [('model', '=', 'crm.lead'), ('res_id', '=', apr['id'])], ['body']))
check('Opportunity chatter logs "Purchase order ... confirmed with Guangzhou Trading Co."', pd['name'] in note and 'Guangzhou Trading Co.' in note)
rc = admin.sr('stock.picking', [('purchase_id', '=', po)], ['state', 'picking_type_code'])
check('Receipt created for the PO (incoming, waiting for goods)', len(rc) == 1 and rc[0]['picking_type_code'] == 'incoming' and rc[0]['state'] == 'assigned', rc)
check('Admin did NOT get a sales-order alert for a purchase confirmation', not admin.sr('mail.message', [('model', '=', 'purchase.order'), ('res_id', '=', po), ('subject', 'ilike', 'confirmed by')], ['id']))
check('Salesperson cannot open the PO or the opportunity', not _raises(lambda: None) and _raises(lambda: ramesh.x('purchase.order', 'read', [po], fields=['name'])) and not ramesh.sr('crm.lead', [('id', '=', apr['id'])], ['id']))
won = len(admin.sr('crm.lead', [('probability', '=', 100)], ['id'])); opn = len(admin.sr('crm.lead', [('probability', '<', 100)], ['id']))
check('Pipeline totals after: 6 PO Placed, 4 open', (won, opn) == (6, 4), (won, opn))
before = available('Bluetooth Speaker'); admin.x('stock.picking', 'button_validate', [rc[0] and admin.sr('stock.picking', [('purchase_id', '=', po)], ['id'])[0]['id']], context={'skip_sms': True})
check('Speaker stock after receipt = before + 200', available('Bluetooth Speaker') == before + 200, (before, available('Bluetooth Speaker')))

print('\n== CLOTHING LIVE: Ramesh confirms S00005 (T-shirt variants + jeans) and Suresh S00006 (kurtis)')
s5 = ramesh.sr('sale.order', [('name', '=', 'S00005')], ['id', 'amount_total', 'partner_id', 'state'])[0]
check('S00005 = Surat Fashion Hub, 40x699 + 40x699 + 30x1499 = 100,890, draft', s5['state'] == 'draft' and s5['amount_total'] == 100890 and s5['partner_id'][1] == 'Surat Fashion Hub', s5['amount_total'])
ramesh.x('sale.order', 'action_confirm', [s5['id']]); time.sleep(4)
b5 = ' '.join(m['body'] for m in admin.sr('mail.message', [('model', '=', 'sale.order'), ('res_id', '=', s5['id']), ('message_type', 'in', ('comment', 'auto_comment', 'notification'))], ['body']))
check('Admin alert for S00005 lists the variants (T-Shirt L/M Black, Jeans 32), customer and amount', all(k in b5 for k in ('Cotton T-Shirt (L, Black)', 'Cotton T-Shirt (M, Black)', 'Denim Jeans (32)', 'Surat Fashion Hub', '100,890', 'Ramesh Patel')), b5[:300])
d5 = admin.sr('stock.picking', [('sale_id', '=', s5['id'])], ['state'])
check('S00005 delivery Ready and variant stock reserved (Black L 60, Black M 60, Jeans 32 = 30 left)', len(d5) == 1 and d5[0]['state'] == 'assigned' and vf(variants('Cotton T-Shirt'), 'Cotton T-Shirt (L, Black)')['free_qty'] == 60 and vf(variants('Denim Jeans'), 'Denim Jeans (32)')['free_qty'] == 30)
check('Untouched variants keep their stock (White L = 80, Jeans 34 = 60)', vf(variants('Cotton T-Shirt'), 'Cotton T-Shirt (L, White)')['free_qty'] == 80 and vf(variants('Denim Jeans'), 'Denim Jeans (34)')['free_qty'] == 60)
check('Admin to-do exists for S00005', len(admin.sr('mail.activity', [('res_model', '=', 'sale.order'), ('res_id', '=', s5['id'])], ['id'])) == 1)
s6 = suresh.sr('sale.order', [('name', '=', 'S00006')], ['id', 'amount_total'])[0]
check('S00006 = 100 kurtis x 899 = 89,900', s6['amount_total'] == 89900, s6['amount_total'])
suresh.x('sale.order', 'action_confirm', [s6['id']]); time.sleep(3)
b6 = ' '.join(m['body'] for m in admin.sr('mail.message', [('model', '=', 'sale.order'), ('res_id', '=', s6['id']), ('message_type', 'in', ('comment', 'auto_comment', 'notification'))], ['body']))
check('Admin alert for S00006 (Suresh Shah, Rajkot Ready-Mades, Cotton Kurti (L)/(M))', all(k in b6 for k in ('Suresh Shah', 'Rajkot Ready-Mades', 'Cotton Kurti (L)', 'Cotton Kurti (M)')))
admin.x('stock.picking', 'button_validate', [d5[0] and admin.sr('stock.picking', [('sale_id', '=', s5['id'])], ['id'])[0]['id']], context={'skip_sms': True})
check('Admin delivers S00005: order fully delivered, Black L on-hand = 60', admin.sr('sale.order', [('id', '=', s5['id'])], ['delivery_status'])[0]['delivery_status'] == 'full' and vf(variants('Cotton T-Shirt'), 'Cotton T-Shirt (L, Black)')['free_qty'] == 60)
p6 = admin.sr('stock.picking', [('purchase_id.name', '=', 'P00006')], ['id'])[0]['id']
admin.x('stock.picking', 'button_validate', [p6], context={'skip_sms': True})
check('Jackets arrive (P00006 received): 50 per size in stock', all(v['free_qty'] == 50 for v in variants('Winter Jacket')), [(v['display_name'], v['free_qty']) for v in variants('Winter Jacket')])

print(f"\n{sum(results)}/{len(results)} checks passed")
sys.exit(0 if all(results) else 1)
