// Opens each site, waits for intro animations, then scrolls like a visitor and saves one picture per screen.
import { chromium } from 'playwright';
import fs from 'fs';
fs.mkdirSync('shots/out2', { recursive: true });
const list = fs.readFileSync('shots/urls2.txt', 'utf8').split('\n').map(s => s.trim()).filter(Boolean).map(l => l.split(/\s+/));
const UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1';
const b = await chromium.launch();
for (const [name, url] of list) {
  for (const [tag, vp, dsf, mobile] of [['d', { width: 1440, height: 900 }, 1, false], ['m', { width: 390, height: 844 }, 2, true]]) {
    const ctx = await b.newContext({ viewport: vp, deviceScaleFactor: dsf, isMobile: mobile, hasTouch: mobile, locale: 'hr-HR', ...(mobile ? { userAgent: UA } : {}) });
    const pg = await ctx.newPage(); const log = [];
    try { await pg.goto(url, { waitUntil: 'networkidle', timeout: 40000 }); } catch (e) { console.log('goto', name, String(e.message).slice(0, 90)); }
    try {
      await pg.waitForTimeout(8000);
      await pg.mouse.move(vp.width / 2, vp.height / 2);
      for (let k = 0; k < 7; k++) {
        const st = await pg.evaluate(() => ({ y: window.scrollY, h: document.documentElement.scrollHeight }));
        await pg.screenshot({ path: `shots/out2/${name}_${tag}_${k}.jpg`, type: 'jpeg', quality: 86 });
        log.push(st); console.log('ok', name, tag, k, JSON.stringify(st));
        if (k === 0) await pg.evaluate(() => { document.querySelectorAll('*').forEach(e => { const c = getComputedStyle(e); if ((c.position === 'fixed' || c.position === 'sticky') && e.getBoundingClientRect().height < 170) e.style.visibility = 'hidden'; }); });
        for (let i = 0; i < 3; i++) { await pg.mouse.wheel(0, vp.height / 3); await pg.waitForTimeout(260); }
        await pg.waitForTimeout(1300);
      }
      fs.writeFileSync(`shots/out2/${name}_${tag}.json`, JSON.stringify(log));
    } catch (e) { console.log('fail', name, tag, String(e.message).slice(0, 120)); }
    await ctx.close();
  }
}
await b.close();
