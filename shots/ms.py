# Fetch a few seconds of each listed hero video (free MotionSites sample media, used to build sites with their skill)
# and keep 16 small frames per video. Runs in CI because the build workspace cannot reach the media host.
import os, subprocess, sys, urllib.request, imageio_ffmpeg
FF = imageio_ffmpeg.get_ffmpeg_exe(); OUT = 'shots/ms_hi'; os.makedirs(OUT, exist_ok=True); log = []
for line in open('shots/ms_list.txt'):
    if not line.strip(): continue
    name, url = line.split(); d = f'{OUT}/{name}'; os.makedirs(d, exist_ok=True)
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=120) as r, open('/tmp/v.mp4', 'wb') as f: f.write(r.read())
        p = subprocess.run([FF, '-y', '-ss', '0.3', '-i', '/tmp/v.mp4', '-vf', 'fps=6.667,scale=1152:-2', '-frames:v', '16', '-q:v', '4', f'{d}/%02d.jpg'], capture_output=True, text=True)
        info = [l.strip() for l in p.stderr.splitlines() if 'Duration' in l or ('Video:' in l and 'Stream #0' in l)]
        log.append(f'{name} ok {len(os.listdir(d))} frames {os.path.getsize("/tmp/v.mp4")//1024} KB | ' + ' | '.join(info)[:260])
    except Exception as e:
        log.append(f'{name} FAILED {e!r}')
open(f'{OUT}/log.txt', 'w').write('\n'.join(log) + '\n'); print('\n'.join(log))
