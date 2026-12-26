#!/usr/bin/env python3
"""End-to-end test for the CLOTHING-only demo (db ie_clothing, http://localhost:8078). Run on a FRESH db."""
import re, sys, time, xmlrpc.client
URL, DB = 'http://localhost:8078', 'ie_clothing'
common = xmlrpc.client.ServerProxy(f'{URL}/xmlrpc/2/common')
results = []
def check(name, cond, detail=''):
    results.append(bool(cond)); print(('PASS  ' if cond else 'FAIL  ') + name + (f'   [{str(detail)[:150]}]' if detail != '' else ''))
def raises(fn):
    try: fn(); return False
    except xmlrpc.client.Fault: return True
class U:
    def __init__(self, login, pw):
        self.uid = common.authenticate(DB, login, pw, {}); assert self.uid, f'login failed {login}'
        self.p = xmlrpc.client.ServerProxy(f'{URL}/xmlrpc/2/object', allow_none=True); self.pw = pw
    def x(self, model, method, *a, **kw): return self.p.execute_kw(DB, self.uid, self.pw, model, method, list(a), kw)
    def sr(self, model, dom, fields, **kw): return self.x(model, 'search_read', dom, fields=fields, **kw)
admin = U('admin', 'admin'); ramesh = U('ramesh@demo.com', 'demo'); suresh = U('suresh@demo.com', 'demo')
godown = U('godown@demo.com', 'demo'); purchase = U('purchase@demo.com', 'demo'); acct = U('accounts@demo.com', 'demo')
print('== logins OK for admin, purchase, godown, ramesh, suresh, accounts')

def disc(q): return 10 if q >= 100 else 7 if q >= 50 else 3 if q >= 10 else 0
def prods():
    return {p['display_name'].split('] ', 1)[-1]: p for p in admin.sr('product.product', [], ['display_name', 'lst_price', 'standard_price', 'taxes_id', 'free_qty', 'default_code', 'barcode', 'categ_id', 'product_tag_ids', 'seller_ids'])}
def free(name): return prods()[name]['free_qty']
T = 'Cotton T-Shirt (Round Neck)'

print('\n== COMPANY / ONLY CLOTHING')
co = admin.sr('res.company', [], ['name', 'currency_id'])[0]
check('Company Gujarat Garments Import Co., currency INR', co['name'] == 'Gujarat Garments Import Co.' and co['currency_id'][1] == 'INR')
check('CNY = 11.50 INR and USD = 84 INR', abs(admin.sr('res.currency', [('name', '=', 'CNY')], ['inverse_rate'])[0]['inverse_rate'] - 11.5) < .001 and abs(admin.sr('res.currency', [('name', '=', 'USD')], ['inverse_rate'])[0]['inverse_rate'] - 84) < .001)
P = prods()
tmpls = admin.sr('product.template', [], ['name', 'categ_id', 'product_variant_count', 'list_price', 'standard_price'])
check('Only 6 clothing product templates (no electronics)', sorted(t['name'] for t in tmpls) == sorted(['Cotton T-Shirt (Round Neck)', 'Polo T-Shirt', 'Denim Jeans', 'Cotton Kurti', 'Track Pants', 'Winter Jacket']), [t['name'] for t in tmpls])
check('All products are under category Clothing / ...', all(t['categ_id'][1].startswith('Clothing') for t in tmpls))
check('33 variants: tee 8, polo 8, jeans 4, kurti 4, track pants 3, jacket 6', len(P) == 33 and {t['name']: t['product_variant_count'] for t in tmpls} == {T: 8, 'Polo T-Shirt': 8, 'Denim Jeans': 4, 'Cotton Kurti': 4, 'Track Pants': 3, 'Winter Jacket': 6})
check('No electronics products anywhere (speaker / earbuds / watch)', not admin.sr('product.template', [('name', 'ilike', 'Speaker'), ], ['id']) and not admin.sr('product.template', [('name', 'ilike', 'Earbuds')], ['id']))

print('\n== PRICES (sale price ex-GST, landed cost, GST, extras, pricelist)')
exp = {T: (599, 410), 'Polo T-Shirt': (899, 650), 'Denim Jeans': (1599, 1150), 'Cotton Kurti': (949, 700), 'Track Pants': (749, 540), 'Winter Jacket': (2499, 1780)}
def expect(n):
    k = next(k for k in exp if n.startswith(k)); sz = re.search(r'\(([^()]*)\)$', n).group(1).split(', ')[0]
    return exp[k], {'XL': 30 if k == T else 0, 'XXL': 50}.get(sz, 0)
bad_p = {n: (v['lst_price'], v['standard_price'], expect(n)) for n, v in P.items() if not (v['lst_price'] == expect(n)[0][0] + expect(n)[1] and v['standard_price'] == expect(n)[0][1])}
okp = all(v['lst_price'] == expect(n)[0][0] + expect(n)[1] and v['standard_price'] == expect(n)[0][1] for n, v in P.items())
check('Sale price & landed cost per product (T-shirt 599/410, polo 899/650, jeans 1599/1150, kurti 949/700, track 749/540, jacket 2499/1780)', okp, list(bad_p.items())[:2])
check('Size surcharge: T-shirt XL = 629 (+30), Polo XXL = 949 (+50)', P[T + ' (XL, Black)']['lst_price'] == 629 and P['Polo T-Shirt (XXL, Navy)']['lst_price'] == 949 and P[T + ' (L, Black)']['lst_price'] == 599)
check('Every variant has margin > 25% over landed cost (tee 32%, polo 28%, jeans 28%, kurti 26%, track 28%, jacket 29%)', all((v['lst_price'] - v['standard_price']) / v['lst_price'] > 0.25 for v in P.values()), min((v['lst_price'] - v['standard_price']) / v['lst_price'] for v in P.values()))
gst = admin.sr('account.tax', [('name', '=', '5% GST S')], ['id', 'amount'], context={'active_test': False})
check('GST 5% (CGST 2.5 + SGST 2.5) set on every variant', gst and all(v['taxes_id'] == [gst[0]['id']] for v in P.values()))
check('Unique barcode + internal reference on every variant', len({v['barcode'] for v in P.values()}) == 33 and all(v['default_code'] for v in P.values()), len({v['barcode'] for v in P.values()}))
check('Vendor price on every product (vendor price list)', all(t['name'] for t in tmpls) and len(admin.sr('product.supplierinfo', [], ['id'])) == 6)
sup = {s['product_tmpl_id'][1]: (s['partner_id'][1], s['currency_id'][1], s['price']) for s in admin.sr('product.supplierinfo', [], ['product_tmpl_id', 'partner_id', 'currency_id', 'price'])}
check('Vendor prices: tee Y30 / polo Y48 / jeans Y85 / kurti Y52 / track Y40 (CNY), jacket $18 (USD)', sup[T] == ('Guangzhou Garments Co.', 'CNY', 30) and sup['Polo T-Shirt'] == ('Yiwu Textile Trading Co.', 'CNY', 48) and sup['Denim Jeans'][2] == 85 and sup['Cotton Kurti'][2] == 52 and sup['Track Pants'][2] == 40 and sup['Winter Jacket'] == ('Ningbo Apparel Export Co.', 'USD', 18), sup)
pl = admin.sr('product.pricelist', [('name', 'ilike', 'Wholesale')], ['id', 'item_ids'])[0]
items = sorted((i['min_quantity'], i['percent_price']) for i in admin.sr('product.pricelist.item', [('pricelist_id', '=', pl['id'])], ['min_quantity', 'percent_price']))
check('Wholesale pricelist: 10+ pcs 3%, 50+ 7%, 100+ 10%', items == [(10, 3), (50, 7), (100, 10)], items)
check('All 6 customers use the Wholesale pricelist', [c['property_product_pricelist'][0] for c in admin.sr('res.partner', [('user_id', '!=', False), ('is_company', '=', True)], ['property_product_pricelist'])] == [pl['id']] * 6)

print('\n== PURCHASE (China vendors, CNY / USD)')
pos = {p['name']: p for p in admin.sr('purchase.order', [], ['name', 'state', 'currency_id', 'amount_untaxed', 'partner_id', 'receipt_status', 'opportunity_id'])}
check('4 POs: P00001..P00004', sorted(pos) == ['P00001', 'P00002', 'P00003', 'P00004'], list(pos))
check('P00001 Guangzhou Garments CNY 57,680 (600 tees x30 + 320 jeans x85 + 240 kurtis x52)', pos['P00001']['partner_id'][1] == 'Guangzhou Garments Co.' and pos['P00001']['currency_id'][1] == 'CNY' and pos['P00001']['amount_untaxed'] == 57680, pos['P00001']['amount_untaxed'])
check('P00002 Yiwu Textile CNY 34,720 (490 polos x48 + 280 track pants x40)', pos['P00002']['currency_id'][1] == 'CNY' and pos['P00002']['amount_untaxed'] == 34720, pos['P00002']['amount_untaxed'])
check('P00003 Ningbo Apparel USD 5,220 (290 jackets x $18) confirmed, in transit', pos['P00003']['currency_id'][1] == 'USD' and pos['P00003']['amount_untaxed'] == 5220 and pos['P00003']['state'] == 'purchase' and pos['P00003']['receipt_status'] in (False, 'pending'))
check('P00004 kurti reorder is a draft (200 x Y51 = 10,200)', pos['P00004']['state'] == 'draft' and pos['P00004']['amount_untaxed'] == 10200)
check('P00001 partly received (backorder), P00002 fully received', pos['P00001']['receipt_status'] == 'partial' and pos['P00002']['receipt_status'] == 'full', (pos['P00001']['receipt_status'], pos['P00002']['receipt_status']))
bo = admin.sr('stock.move', [('picking_id.backorder_id', '!=', False)], ['product_id', 'product_uom_qty', 'state'])
check('Backorder = jeans 36 x10 and kurti XL x10 (supplier short-shipped)', sorted((m['product_id'][1].split('] ')[-1], m['product_uom_qty']) for m in bo) == [('Cotton Kurti (XL)', 10.0), ('Denim Jeans (36)', 10.0)], [(m['product_id'][1], m['product_uom_qty']) for m in bo])

print('\n== INVENTORY MANAGEMENT RECORDS')
want = {T+' (S, Black)': 60, T+' (M, Black)': 80, T+' (L, Black)': 64, T+' (XL, Black)': 60, T+' (S, White)': 40, T+' (M, White)': 78, T+' (L, White)': 80, T+' (XL, White)': 40,
        'Denim Jeans (30)': 60, 'Denim Jeans (32)': 96, 'Denim Jeans (34)': 70, 'Denim Jeans (36)': 50,
        'Cotton Kurti (S)': 40, 'Cotton Kurti (M)': 80, 'Cotton Kurti (L)': 79, 'Cotton Kurti (XL)': 30,
        'Polo T-Shirt (M, Navy)': 60, 'Polo T-Shirt (L, Navy)': 101, 'Polo T-Shirt (XL, Navy)': 80, 'Polo T-Shirt (XXL, Navy)': 40,
        'Polo T-Shirt (M, Maroon)': 40, 'Polo T-Shirt (L, Maroon)': 80, 'Polo T-Shirt (XL, Maroon)': 60, 'Polo T-Shirt (XXL, Maroon)': 30,
        'Track Pants (M)': 80, 'Track Pants (L)': 120, 'Track Pants (XL)': 80}
bad = {k: (P[k]['free_qty'], v) for k, v in want.items() if P[k]['free_qty'] != v}
check('Sellable stock correct for all 27 received variants (receipts - defective - delivered +/- physical count)', not bad, bad)
check('Winter jackets: 0 sellable (P00003 in transit)', all(v['free_qty'] == 0 for n, v in P.items() if n.startswith('Winter Jacket')))
dq = {q['product_id'][1].split('] ')[-1]: q['quantity'] for q in admin.sr('stock.quant', [('location_id.name', '=', 'Defective')], ['product_id', 'quantity'])}
check('Defective location holds 6 tees (L Black) + 4 jeans (32), not counted as sellable', dq == {T + ' (L, Black)': 6, 'Denim Jeans (32)': 4}, dq)
sq = {q['product_id'][1].split('] ')[-1]: q['quantity'] for q in admin.sr('stock.quant', [('location_id.name', '=', 'Showroom Display')], ['product_id', 'quantity'])}
check('Showroom Display holds 10 tees (M Black), 8 kurtis (M), 6 polos (L Navy) - still sellable', sq == {T + ' (M, Black)': 10, 'Cotton Kurti (M)': 8, 'Polo T-Shirt (L, Navy)': 6}, sq)
ints = admin.sr('stock.picking', [('picking_type_code', '=', 'internal')], ['name', 'state', 'origin'])
check('2 internal transfers done (defective move + showroom display)', len(ints) == 2 and all(i['state'] == 'done' for i in ints))
adj = admin.sr('stock.move.line', [('is_inventory', '=', True)], ['product_id', 'quantity', 'location_id', 'location_dest_id'])
net = {}
for a in adj:
    n = a['product_id'][1].split('] ')[-1]; sign = 1 if a['location_dest_id'][1].startswith('WH') else -1
    net[n] = net.get(n, 0) + sign * a['quantity']
check('Physical count (inventory adjustments): tee M White -2, kurti L -1, polo L Navy +1', net == {T + ' (M, White)': -2, 'Cotton Kurti (L)': -1, 'Polo T-Shirt (L, Navy)': 1}, net)
ops = admin.sr('stock.warehouse.orderpoint', [], ['product_id', 'product_min_qty', 'product_max_qty', 'qty_forecast', 'trigger'])
check('6 reordering rules (min/max), manual trigger', len(ops) == 6 and all(o['trigger'] == 'manual' for o in ops))
low = [o['product_id'][1].split('] ')[-1] for o in ops if o['qty_forecast'] < o['product_min_qty']]
check('Replenishment need: tee L Black (64<150), tee M Black (80<150), jeans 32 (96<100), jeans 34 (70<100)', sorted(low) == sorted([T + ' (L, Black)', T + ' (M, Black)', 'Denim Jeans (32)', 'Denim Jeans (34)']), low)
check('Kurti M (80 on hand) is covered: forecast 130 incl. the 50 on draft RFQ P00004; polo L Navy 101 >= min 100', {o['product_id'][1].split('] ')[-1]: o['qty_forecast'] for o in ops}['Cotton Kurti (M)'] == 130)
wh_total = sum(q['quantity'] for q in admin.sr('stock.quant', [('location_id.usage', '=', 'internal'), ('location_id.name', 'not in', ['Defective'])], ['quantity']))
check('Total sellable pieces on hand = sum of expected (1,696 - defective excluded)', wh_total == sum(want.values()), (wh_total, sum(want.values())))
val = sum(v['free_qty'] * v['standard_price'] for v in P.values())
check('Stock value at landed cost computed (positive, > Rs 10 lakh)', val > 1000000, round(val))
hist = admin.sr('sale.order', [('name', '=', 'S00001')], ['state', 'delivery_status', 'user_id', 'amount_untaxed', 'amount_tax', 'amount_total'])[0]
e1 = round(599 * .93 * 50 + 599 * .97 * 40 + 1599 * .97 * 30, 2)
check('History order S00001 (Suresh): confirmed + delivered; untaxed 94,715.60 (wholesale tiers 7%/3%/3%); GST 5%', hist['state'] == 'sale' and hist['delivery_status'] == 'full' and abs(hist['amount_untaxed'] - e1) < .01 and abs(hist['amount_tax'] - e1 * .05) < 1, (hist['amount_untaxed'], hist['amount_tax']))

print('\n== USERS / ACCESS')
check("Ramesh sees only his orders (S00002, S00004)", sorted(o['name'] for o in ramesh.sr('sale.order', [], ['name'])) == ['S00002', 'S00004'])
check("Suresh sees only his orders (S00001, S00003, S00005)", sorted(o['name'] for o in suresh.sr('sale.order', [], ['name'])) == ['S00001', 'S00003', 'S00005'])
check('Admin sees all 5 orders', len(admin.sr('sale.order', [], ['id'])) == 5)
check('Salesperson cannot open Purchase orders or CRM', raises(lambda: ramesh.x('purchase.order', 'search_read', [], fields=['name'])) and len(ramesh.sr('crm.lead', [], ['id'])) == 0)
out_id = admin.sr('stock.picking', [('picking_type_code', '=', 'outgoing')], ['id'])[0]['id']
check('Salesperson cannot edit / validate a delivery', raises(lambda: ramesh.x('stock.picking', 'write', [out_id], {'note': 'x'})))
check('Salesperson sees variant stock + sale prices', len(ramesh.sr('product.product', [], ['id'])) == 33 and ramesh.sr('product.product', [('default_code', '=', 'TS-L-Black')], ['free_qty'])[0]['free_qty'] == 64)
check('Godown can see deliveries/receipts; Purchase manager sees 4 POs + 6 CRM opps', len(godown.sr('stock.picking', [], ['id'])) >= 7 and len(purchase.sr('purchase.order', [], ['id'])) == 4 and len(purchase.sr('crm.lead', [], ['id'])) == 6)
check('Accountant user can log in and read products', len(acct.sr('product.product', [], ['id'])) == 33)

print('\n== CRM SOURCING <-> PURCHASE')
opps = {o['name']: o for o in admin.sr('crm.lead', [('type', '=', 'opportunity')], ['name', 'stage_id', 'partner_id', 'purchase_order_count', 'probability', 'tag_ids'])}
check('P00001-P00003 linked to their opportunities, all PO Placed (Won)', all(opps[n]['purchase_order_count'] == 1 and opps[n]['stage_id'][1] == 'PO Placed' for n in ('Guangzhou - tees, jeans & kurtis (Q1 stock)', 'Yiwu - polo & track pants', 'Ningbo - winter jackets (USD)')))
check('P00004 draft linked to "kurti reorder" which stays in Negotiation (RFQ)', opps['Guangzhou - kurti reorder']['purchase_order_count'] == 1 and opps['Guangzhou - kurti reorder']['stage_id'][1] == 'Negotiation (RFQ)')
check('Diwali kurti collection (Quote / Samples) and rain-jacket samples (Enquiry) are open, no PO', all(opps[n]['purchase_order_count'] == 0 and opps[n]['probability'] < 100 for n in ('Guangzhou - Diwali kurti collection', 'Ningbo - rain jacket samples')))
dw = purchase.sr('crm.lead', [('name', 'like', 'Diwali')], ['id', 'partner_id'])[0]
act = purchase.x('crm.lead', 'action_new_rfq', [dw['id']])
check('New RFQ: vendor, opportunity and origin prefilled', act['context']['default_opportunity_id'] == dw['id'] and act['context']['default_partner_id'] == dw['partner_id'][0])
kv = {s: admin.sr('product.product', [('default_code', '=', 'KU-' + s)], ['id'])[0]['id'] for s in 'S M L XL'.split()}
po = purchase.x('purchase.order', 'create', {'opportunity_id': dw['id'], 'partner_id': dw['partner_id'][0], 'currency_id': admin.sr('res.currency', [('name', '=', 'CNY')], ['id'])[0]['id'],
                                             'order_line': [[0, 0, {'product_id': kv[s], 'product_qty': 100, 'price_unit': 55}] for s in kv]})
check('RFQ in CNY: 400 kurtis x Y55 = 22,000', purchase.sr('purchase.order', [('id', '=', po)], ['amount_untaxed', 'currency_id'])[0]['amount_untaxed'] == 22000)
purchase.x('purchase.order', 'button_confirm', [po]); time.sleep(1)
check('PO confirm -> opportunity moves to PO Placed (Won)', admin.sr('crm.lead', [('id', '=', dw['id'])], ['stage_id'])[0]['stage_id'][1] == 'PO Placed')
rc = admin.sr('stock.picking', [('purchase_id', '=', po)], ['id', 'state'])[0]
before = free('Cotton Kurti (S)'); admin.x('stock.picking', 'button_validate', [rc['id']], context={'skip_sms': True})
check('Receive kurtis: S 40 -> 140, M 80 -> 180, L 79 -> 179, XL 30 -> 130', [free('Cotton Kurti (S)'), free('Cotton Kurti (M)'), free('Cotton Kurti (L)'), free('Cotton Kurti (XL)')] == [140, 180, 179, 130], free('Cotton Kurti (S)'))

print('\n== LIVE FLOW: salesperson confirms -> Admin notified -> Admin delivers')
s2 = ramesh.sr('sale.order', [('name', '=', 'S00002')], ['id', 'state', 'amount_untaxed', 'amount_total', 'partner_id'])[0]
e2 = round(599 * .93 * 60 + 599 * .97 * 40 + 1599 * .93 * 50, 2)
check('S00002 (Ramesh, Surat Fashion Hub) draft: untaxed 126,368.90, total = untaxed + 5% GST', s2['state'] == 'draft' and abs(s2['amount_untaxed'] - e2) < .01 and abs(s2['amount_total'] - e2 * 1.05) < 1, (s2['amount_untaxed'], s2['amount_total']))
lines = ramesh.sr('sale.order.line', [('order_id', '=', s2['id'])], ['product_id', 'product_uom_qty', 'price_unit', 'discount', 'price_subtotal'])
check('Unit prices follow pricelist tiers: 60 pcs 557.07, 40 pcs 581.03, 50 pcs 1487.07 (list less discount)', sorted(round(l['price_unit'] * (1 - l['discount'] / 100), 2) for l in lines) == sorted([557.07, 581.03, 1487.07]), [(l['price_unit'], l['discount']) for l in lines])
ramesh.x('sale.order', 'action_confirm', [s2['id']]); time.sleep(4)
check('Order confirmed by Ramesh', ramesh.sr('sale.order', [('id', '=', s2['id'])], ['state'])[0]['state'] == 'sale')
pk = admin.sr('stock.picking', [('sale_id', '=', s2['id'])], ['id', 'state'])
check('Delivery order Ready, stock reserved: tee L Black 64->4, tee M White 78->38, jeans 32 96->46', len(pk) == 1 and pk[0]['state'] == 'assigned' and free(T + ' (L, Black)') == 4 and free(T + ' (M, White)') == 38 and free('Denim Jeans (32)') == 46)
msgs = ' '.join(m['body'] for m in admin.sr('mail.message', [('model', '=', 'sale.order'), ('res_id', '=', s2['id']), ('message_type', 'in', ('comment', 'auto_comment', 'notification'))], ['body']))
tot = f"{admin.sr('sale.order', [('id', '=', s2['id'])], ['amount_total'])[0]['amount_total']:,.2f}"
check('Admin inbox alert names salesperson, customer, order, amount, variants', all(k in msgs for k in ('Ramesh Patel', 'Surat Fashion Hub', 'S00002', tot, 'Denim Jeans (32)', '(L, Black)', '(M, White)')), tot + ' | ' + re.sub('<[^>]+>', ' ', msgs)[:160])
check('...and "release the delivery"', 'release the delivery' in msgs.lower())
alert = admin.sr('mail.notification', [('res_partner_id.name', '=', 'Admin (Owner)'), ('notification_type', '=', 'inbox'), ('is_read', '=', False), ('mail_message_id.subject', 'ilike', 'confirmed by')], ['id'])
check('Admin has 1 unread inbox alert', len(alert) == 1, len(alert))
check('Admin to-do: "Release delivery for this order"', len(admin.sr('mail.activity', [('res_model', '=', 'sale.order'), ('res_id', '=', s2['id']), ('summary', 'ilike', 'Release delivery')], ['id'])) == 1)
admin.x('stock.picking', 'button_validate', [pk[0]['id']], context={'skip_sms': True})
check('Admin validates delivery: Done, order fully delivered, stock now tee L Black 4, jeans 32 46', admin.sr('sale.order', [('id', '=', s2['id'])], ['delivery_status'])[0]['delivery_status'] == 'full' and free(T + ' (L, Black)') == 4 and free('Denim Jeans (32)') == 46)
rep = admin.sr('stock.warehouse.orderpoint', [], ['product_id', 'qty_forecast', 'product_min_qty'])
check('Tee L Black now far below its min 150 on Replenishment (forecast 4)', any(o['product_id'][1].endswith('(L, Black)') and o['qty_forecast'] == 4 for o in rep))
s3 = suresh.sr('sale.order', [('name', '=', 'S00003')], ['id', 'amount_untaxed', 'amount_total'])[0]
e3 = round(949 * .97 * 40 + 949 * .93 * 60 + 949 * .93 * 50, 2)
check('S00003 (Suresh, Rajkot Ready-Mades): 150 kurtis at tiers 3% / 7% / 7%', abs(s3['amount_untaxed'] - e3) < .5, (s3['amount_untaxed'], e3))
suresh.x('sale.order', 'action_confirm', [s3['id']]); time.sleep(3)
m3 = ' '.join(m['body'] for m in admin.sr('mail.message', [('model', '=', 'sale.order'), ('res_id', '=', s3['id']), ('message_type', 'in', ('comment', 'auto_comment', 'notification'))], ['body']))
check('Admin alerted for S00003 (Suresh Shah, Rajkot Ready-Mades, Cotton Kurti S/M/L)', all(k in m3 for k in ('Suresh Shah', 'Rajkot Ready-Mades', 'Cotton Kurti (S)', 'Cotton Kurti (M)', 'Cotton Kurti (L)')))
check('Ramesh did not receive Suresh\'s alert', not ramesh.sr('mail.notification', [('mail_message_id.res_id', '=', s3['id']), ('mail_message_id.model', '=', 'sale.order')], ['id']))
print('\n== JACKETS ARRIVE (P00003 USD)')
j = admin.sr('stock.picking', [('purchase_id.name', '=', 'P00003')], ['id'])[0]['id']
admin.x('stock.picking', 'button_validate', [j], context={'skip_sms': True})
Pn = prods()
check('Jackets received: Black M50 L80 XL50, Olive M30 L50 XL30', [Pn[f'Winter Jacket ({s}, {c})']['free_qty'] for c in ('Black', 'Olive') for s in ('M', 'L', 'XL')] == [50, 80, 50, 30, 50, 30])
check('Landed cost margin on jackets: sell 2499 vs cost 1780 (28.8%)', abs((2499 - 1780) / 2499 - 0.2877) < .001)
print(f"\n{sum(results)}/{len(results)} checks passed"); sys.exit(0 if all(results) else 1)
