#!/usr/bin/env python3
"""Headless-Chrome walkthrough: logs in as Ramesh (tablet size) and Admin, confirms an order, captures screens.
Run on a FRESH db (rebuild_demo.sh). Output: ../screenshots/*.png"""
import asyncio, base64, json, os, subprocess, sys, time, urllib.request
import aiohttp
URL = 'http://localhost:8078'; OUT = os.path.join(os.path.dirname(__file__), '..', 'screenshots')
PORT = 9337

class CDP:
    def __init__(self, ws): self.ws, self.i, self.fut = ws, 0, {}
    async def start(self):
        self.task = asyncio.create_task(self._rd())
    async def _rd(self):
        async for m in self.ws:
            d = json.loads(m.data)
            if 'id' in d and d['id'] in self.fut: self.fut.pop(d['id']).set_result(d)
    async def send(self, method, params=None, sid=None):
        self.i += 1; f = asyncio.get_event_loop().create_future(); self.fut[self.i] = f
        msg = {'id': self.i, 'method': method, 'params': params or {}}
        if sid: msg['sessionId'] = sid
        await self.ws.send_str(json.dumps(msg)); r = await f
        if 'error' in r: raise RuntimeError(r['error'])
        return r.get('result', {})

class Page:
    def __init__(self, cdp, sid): self.c, self.sid = cdp, sid
    async def go(self, path, wait=3.5):
        await self.c.send('Page.navigate', {'url': URL + path}, self.sid); await asyncio.sleep(wait)
    async def js(self, expr):
        r = await self.c.send('Runtime.evaluate', {'expression': expr, 'returnByValue': True, 'awaitPromise': True}, self.sid)
        return r.get('result', {}).get('value')
    async def shot(self, name, wait=1.0):
        await asyncio.sleep(wait)
        r = await self.c.send('Page.captureScreenshot', {'format': 'png'}, self.sid)
        p = os.path.join(OUT, name + '.png'); open(p, 'wb').write(base64.b64decode(r['data'])); print('saved', os.path.basename(p))
    async def click_text(self, text, sel='button, a, .o_menu_entry_lvl_2, .o_data_cell', wait=2.5):
        ok = await self.js("""(()=>{const t=%s;const els=[...document.querySelectorAll(%s)].filter(e=>e.offsetParent&&e.textContent.trim().replace(/\\s+/g,' ').startsWith(t));if(!els.length)return false;els[0].click();return true})()""" % (json.dumps(text), json.dumps(sel)))
        await asyncio.sleep(wait); return ok

async def new_page(cdp, w, h):
    ctx = (await cdp.send('Target.createBrowserContext'))['browserContextId']
    t = (await cdp.send('Target.createTarget', {'url': 'about:blank', 'browserContextId': ctx}))['targetId']
    sid = (await cdp.send('Target.attachToTarget', {'targetId': t, 'flatten': True}))['sessionId']
    p = Page(cdp, sid)
    await cdp.send('Page.enable', sid=sid)
    await cdp.send('Emulation.setDeviceMetricsOverride', {'width': w, 'height': h, 'deviceScaleFactor': 1, 'mobile': False}, sid)
    return p

async def login(p, user, pw):
    await p.go('/web/login', 2.5)
    await p.js("document.querySelector('#login').value=%s;document.querySelector('#password').value=%s;document.querySelector('form.oe_login_form').submit()" % (json.dumps(user), json.dumps(pw)))
    await asyncio.sleep(5)


async def main():
    chrome = subprocess.Popen(['google-chrome', '--headless=new', '--no-sandbox', '--disable-gpu', f'--remote-debugging-port={PORT}',
                               '--user-data-dir=/tmp/claude-1000/s/173069749058/scratchpad/chrome-prof4', 'about:blank'],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            try: ws_url = json.load(urllib.request.urlopen(f'http://127.0.0.1:{PORT}/json/version'))['webSocketDebuggerUrl']; break
            except Exception: time.sleep(0.5)
        async with aiohttp.ClientSession() as s, s.ws_connect(ws_url, max_msg_size=0) as ws:
            cdp = CDP(ws); await cdp.start()
            ad = await new_page(cdp, 1400, 850); await login(ad, 'admin', 'admin')
            await ad.go('/odoo/action-stock.product_template_action_product', 4); await ad.shot('21_clothing_products_prices')
            await ad.go('/odoo/action-stock.dashboard_open_quants', 4); await ad.shot('22_clothing_stock_by_variant_location')
            await ad.go('/odoo/action-stock.action_orderpoint_replenish', 4); await ad.shot('23_clothing_replenishment_reordering_rules')
            await ad.go('/odoo/action-purchase.purchase_form_action', 3); await ad.click_text('P00001', sel='.o_data_cell', wait=4); await ad.shot('24_clothing_purchase_P00001_cny')
            await ad.go('/odoo/action-stock.stock_move_line_action', 4); await ad.shot('25_clothing_stock_move_history')
            rm = await new_page(cdp, 1024, 768); await login(rm, 'ramesh@demo.com', 'demo')
            await rm.go('/odoo/action-sale.action_quotations_with_onboarding', 3); await rm.click_text('S00002', sel='.o_data_cell', wait=4)
            await rm.shot('26_clothing_ramesh_tablet_quotation_S00002_wholesale_price')
    finally:
        chrome.terminate()
asyncio.run(main())
