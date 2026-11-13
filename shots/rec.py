# rec.py : frame-exact 30 fps recording of a hand-like scroll down each site in rec_sites.txt.
# The page clock (timeweb) is stepped one video frame at a time, so page animations play at true speed.
import asyncio, base64, os, shutil, subprocess, sys, json, tempfile
from playwright.async_api import async_playwright
FPS = 30; TOTAL = float(os.environ.get('REC_SECS', '13.9')); N = int(round(TOTAL * FPS))
HITS = [3.34, 4.09, 5.59, 7.09, 8.59, 10.09, 11.59, 13.09]          # scroll flicks land on the music's hits
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'rec'); os.makedirs(OUT, exist_ok=True)
def ffmpeg():
    f = shutil.which('ffmpeg')
    if f: return f
    import imageio_ffmpeg; return imageio_ffmpeg.get_ffmpeg_exe()
def plan(S):
    drift = min(.12 * S, 600); d = min((S - drift) / len(HITS), 760)
    def y(t):
        v = drift * min(max((t - .34) / (TOTAL - .34), 0), 1)
        for h in HITS:
            u = (t - h) / .7
            if u > 0: v += d * (1 - (1 - min(u, 1)) ** 4)
        return v
    return y, d
async def record(p, name, url):
    chrome = '/usr/bin/google-chrome' if os.path.exists('/usr/bin/google-chrome') else None
    b = await p.chromium.launch(executable_path=chrome, args=['--no-sandbox', '--hide-scrollbars', '--force-device-scale-factor=1'])
    pg = await b.new_page(viewport={'width': 1440, 'height': 900})
    await pg.add_init_script(path=os.path.join(HERE, 'timeweb.js'))     # page clock under our control from the first script on
    try: await pg.goto(url, wait_until='load', timeout=60000)
    except Exception as e: print(name, 'goto:', str(e)[:120])
    t = 0.0
    for i in range(int(os.environ.get('REC_WAIT', '9000')) // 100):      # let loaders and intro animations play out at normal speed
        t += 100; await pg.evaluate('timeweb.goTo(%f)' % t); await pg.wait_for_timeout(100)
        if i == 20: await pg.evaluate("document.querySelectorAll('img[loading=lazy]').forEach(i=>i.loading='eager')")
    await pg.evaluate("window.scrollTo({top:0,behavior:'instant'})")
    H = await pg.evaluate('Math.max(document.documentElement.scrollHeight,document.body.scrollHeight)')
    y, d = plan(max(H - 900, 0)); tmp = tempfile.mkdtemp()
    cdp = await pg.context.new_cdp_session(pg)
    for k in range(N):
        t += 1000 / FPS
        await pg.evaluate("(async()=>{window.scrollTo({top:%.1f,behavior:'instant'});await timeweb.goTo(%f)})()" % (y(k / FPS), t))
        r = await asyncio.wait_for(cdp.send('Page.captureScreenshot', {'format': 'jpeg', 'quality': 92}), 60)
        open(f'{tmp}/{k:04d}.jpg', 'wb').write(base64.b64decode(r['data']))
    sy = await pg.evaluate('scrollY')
    await b.close()
    out = os.path.join(OUT, name + '.mp4')
    subprocess.run([ffmpeg(), '-y', '-loglevel', 'error', '-framerate', str(FPS), '-i', f'{tmp}/%04d.jpg', '-c:v', 'libx264', '-crf', '17', '-preset', 'medium', '-pix_fmt', 'yuv420p', '-movflags', '+faststart', out], check=True)
    shutil.rmtree(tmp)
    json.dump({'url': url, 'pageHeight': H, 'flickPx': round(d), 'endScrollY': sy, 'frames': N}, open(os.path.join(OUT, name + '.json'), 'w'))
    print(name, 'ok', H, round(d), sy, os.path.getsize(out) // 1024, 'KB', flush=True)
async def main():
    sites = [l.split() for l in open(os.path.join(HERE, 'rec_sites.txt')) if l.strip() and not l.startswith('#')]
    async with async_playwright() as p:
        for name, url in sites:
            try: await asyncio.wait_for(record(p, name, url), 600)
            except Exception as e: print(name, 'FAILED', repr(e)[:200], flush=True)
            if os.environ.get('REC_PUSH'):
                subprocess.run('git add shots/rec && (git commit -q -m "Add scroll recording [skip ci]" || true) && git push -q', shell=True, cwd=os.path.dirname(HERE))
asyncio.run(main())
