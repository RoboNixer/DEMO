// Opens each site in headless Chrome and saves a tall desktop and mobile picture of it.
import { chromium } from 'playwright';
import fs from 'fs';
fs.mkdirSync('shots/out', { recursive: true });
const list = fs.readFileSync('shots/urls.txt', 'utf8').split('\n').map(s => s.trim()).filter(Boolean).map(l => l.split(/\s+/));
const UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1';
const b = await chromium.launch();
for (const [name, url] of list) {
  for (const [tag, vp, dsf, mobile, maxh] of [['d', { width: 1440, height: 900 }, 1, false, 4600], ['m', { width: 390, height: 844 }, 2, true, 3300]]) {
    const ctx = await b.newContext({ viewport: vp, deviceScaleFactor: dsf, isMobile: mobile, hasTouch: mobile, locale: 'hr-HR', ...(mobile ? { userAgent: UA } : {}) });
    const pg = await ctx.newPage();
    try { await pg.goto(url, { waitUntil: 'networkidle', timeout: 40000 }); } catch (e) { console.log('goto', name, String(e.message).slice(0, 90)); }
    try {
      await pg.waitForTimeout(1500);
      const H = await pg.evaluate(() => document.documentElement.scrollHeight);
      for (let y = 0; y < Math.min(H, maxh); y += vp.height / 2) { await pg.evaluate(v => window.scrollTo(0, v), y); await pg.waitForTimeout(140); }
      await pg.evaluate(() => window.scrollTo(0, 0)); await pg.waitForTimeout(800);
      await pg.screenshot({ path: `shots/out/${name}_${tag}.jpg`, type: 'jpeg', quality: 84, fullPage: true, clip: { x: 0, y: 0, width: vp.width, height: Math.min(H, maxh) } });
      console.log('ok', name, tag, H);
    } catch (e) { console.log('fail', name, tag, String(e.message).slice(0, 90)); }
    await ctx.close();
  }
}
await b.close();
