#!/usr/bin/env python3
# auto/daily.py - nightly driver for the @itjure Instagram trial reels (see auto/README.md).
#
#   python3 auto/daily.py next                 which dates still need reels (the posting plan is in pool.json)
#   python3 auto/daily.py build DATE [--have HH:MM,HH:MM] [--no-upload]
#                                              make that day's files, upload them, print the posts to schedule
#   python3 auto/daily.py commit DATE [--keep] record the day as scheduled (after all posts were created)
#   python3 auto/daily.py blank                empty the public upload branch
#
# Only needs python3, git and ffmpeg. Nothing here talks to Metricool: the session that runs this
# creates the posts with its Metricool tool from the lines that `build` prints.
import sys, os, json, random, subprocess, shutil, datetime, re, time, urllib.request
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TZ = ZoneInfo('Europe/Zagreb')
REPO = 'RoboNixer/DEMO'
BRANCH = 'site-screenshots'      # where the pool and the state live
UPBRANCH = 'auto-upload'         # throwaway branch that only carries the current day's files
BLOG = '7987244'                 # Metricool brand of @itjure
HORIZON = 3                      # keep today+3 days scheduled, so two failed nights do not leave a gap
WEEKDAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
MAX_DAYS = 2                     # at most this many days per run
MIN_LEAD_MIN = 40                # do not schedule a slot that is closer than this
WORK = os.environ.get('AUTO_WORK', '/tmp/itjure_auto')
TRAILER = os.environ.get('COMMIT_TRAILER', '').strip()


def load(name):
    with open(os.path.join(HERE, name), encoding='utf-8') as f:
        return json.load(f)


def save(name, obj):
    with open(os.path.join(HERE, name), 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write('\n')


def die(msg):
    print('ERROR: ' + msg)
    sys.exit(1)


def git(*args, check=True, cwd=ROOT, inp=None):
    r = subprocess.run(['git', *args], cwd=cwd, input=inp, capture_output=True, text=True)
    if check and r.returncode != 0:
        die('git ' + ' '.join(args[:3]) + ' failed: ' + (r.stderr or r.stdout).strip()[-400:])
    return r.stdout.strip()


def ffmpeg_bin():
    p = shutil.which('ffmpeg')
    if p:
        return p
    try:
        import imageio_ffmpeg
    except ImportError:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '-q', '--break-system-packages', 'imageio-ffmpeg'], check=False)
        try:
            import imageio_ffmpeg
        except ImportError:
            die('ffmpeg is not installed and could not be installed (pip install imageio-ffmpeg failed)')
    return imageio_ffmpeg.get_ffmpeg_exe()


def media_duration(ff, path):
    r = subprocess.run([ff, '-hide_banner', '-i', path], capture_output=True, text=True)
    m = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', r.stderr)
    return int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3)) if m else 0.0


# ---------------------------------------------------------------- which days

def today():
    fake = os.environ.get('AUTO_TODAY')          # for tests only
    return datetime.date.fromisoformat(fake) if fake else datetime.datetime.now(TZ).date()


def plan_slots(pool, d):
    """[(HH:MM, 'web' | 'talk')] that the weekly plan puts on date d."""
    return [tuple(x) for x in pool['plan'].get(WEEKDAYS[d.weekday()], [])]


def active_slots(state, pool, d):
    """The plan's slots on date d that fit under the monthly cap.

    Metricool Free publishes only `month_cap` posts per calendar month, so only the first
    (cap - posts already used outside the plan) slots of a month are used; later ones are left empty."""
    room = pool.get('month_cap', 20) - state.get('month_base', {}).get(d.strftime('%Y-%m'), 0)
    rank, out, x = 0, [], d.replace(day=1)
    while x <= d:
        for t, group in plan_slots(pool, x):
            rank += 1
            if x == d and rank <= room:
                out.append((t, group))
        x += datetime.timedelta(days=1)
    return out


def open_slots(state, pool, d):
    """Active slots that do not already hold a post made before this job took over."""
    pre = set(state.get('prefilled', []))
    return [(t, g) for t, g in active_slots(state, pool, d) if '%s %s' % (d.isoformat(), t) not in pre]


def pending_days(state, pool):
    through = datetime.date.fromisoformat(state['scheduled_through'])
    start = max(through + datetime.timedelta(days=1), today())
    target = today() + datetime.timedelta(days=HORIZON)
    days, d = [], start
    while d <= target and len(days) < MAX_DAYS:
        if open_slots(state, pool, d):
            days.append(d)
        d += datetime.timedelta(days=1)
    return days


def cmd_next():
    state, pool = load('state.json'), load('pool.json')
    days = pending_days(state, pool)
    print('today (Europe/Zagreb): %s   last date handled: %s' % (today().isoformat(), state['scheduled_through']))
    print('plan: ' + '; '.join('%s %s' % (k, ' + '.join(t for t, _ in v)) for k, v in pool['plan'].items() if v)
          + '   (at most %d posts per calendar month)' % pool.get('month_cap', 20))
    if not days:
        print('NOTHING TO DO')
    else:
        print('DATES TO SCHEDULE: ' + ' '.join(d.isoformat() for d in days))
        print('Handle them in this order; for each: build -> create the posts -> commit.')


# ---------------------------------------------------------------- the day's line-up

def day_lineup(state, pool, d):
    """The open slots of date d in time order. Website reels and own reels each walk through their own list."""
    web, talk = pool['web'], pool['talk']
    wi, ti, out = state['web_next'], state['talk_next'], []
    for slot, group in sorted(open_slots(state, pool, d)):
        if group == 'web':
            e = web[wi % len(web)]
            caps = pool['captions'][e['kind']]
            out.append(dict(slot=slot, group='web', kind=e['kind'], src='auto/web/' + e['file'], base=e['file'][:-4],
                            caption=caps[(wi // len(web) + wi) % len(caps)], cover=e['cover_ms'], dur=e['dur']))
            wi += 1
        else:
            e = talk[ti % len(talk)]
            out.append(dict(slot=slot, group='talk', kind='talk', src='auto/talk/' + e['code'] + '.mp4', base='talk_' + e['code'],
                            caption=e['caption'], cover=e.get('cover_ms', 500), dur=e['dur']))
            ti += 1
    return out


# ---------------------------------------------------------------- one new cut of a reel

def make_variant(ff, e, date, dst):
    """A fresh cut of the same reel: new framing, colour, grain, start and end, new export. Never retimed."""
    rng = random.Random('%s|%s|%s' % (date, e['slot'], e['base']))
    talk = e['kind'] == 'talk'
    ss = rng.choice([1, 2, 3]) / 30.0 if talk else rng.choice([0, 1, 2, 3]) / 30.0
    end_cut = 0.0 if talk else rng.choice(range(0, 9)) / 30.0
    dur = round(e['dur'] - ss - end_cut, 3)
    z = rng.uniform(1.03, 1.07) if talk else rng.uniform(1.012, 1.038)
    w, h = 2 * round(540 * z), 2 * round(960 * z)
    mx, my = w - 1080, h - 1920
    x = mx // 2 + round(rng.uniform(-0.6, 0.6) * mx / 2)
    y = my // 2 + round(rng.uniform(-0.5, 0.5) * my / 2)
    eq = 'eq=brightness=%.3f:contrast=%.3f:saturation=%.3f:gamma=%.3f' % (
        rng.uniform(-0.008, 0.022), rng.uniform(1.0, 1.06 if talk else 1.045),
        rng.uniform(0.98, 1.10 if talk else 1.07), rng.uniform(0.985, 1.03))
    chain = ['scale=%d:%d:flags=lanczos' % (w, h), 'crop=1080:1920:%d:%d' % (x, y), eq,
             'hue=h=%.2f' % rng.uniform(-4, 4)]
    if talk:
        chain.append('unsharp=5:5:0.5:5:5:0.0')
    chain.append('noise=alls=%d:allf=t' % (rng.choice([1, 2]) if talk else rng.choice([1, 2, 3])))
    if rng.random() < 0.5:
        chain.append('vignette=PI/%.1f' % rng.uniform(10, 14))
    chain += ['fps=30', 'format=yuv420p']
    af = ['volume=%.3f' % rng.uniform(0.97, 1.04), 'afade=t=in:st=0:d=0.03',
          'afade=t=out:st=%.3f:d=0.12' % max(0, dur - 0.12), 'aresample=48000']
    crf = rng.choice([21, 22]) if talk else rng.choice([19, 20])
    tmp = dst + '.tmp.mp4'
    cmd = [ff, '-y', '-loglevel', 'error', '-ss', '%.4f' % ss, '-i', os.path.join(ROOT, e['src']), '-t', '%.3f' % dur,
           '-filter_complex', '[0:v]%s[v];[0:a]%s[a]' % (','.join(chain), ','.join(af)), '-map', '[v]', '-map', '[a]',
           '-c:v', 'libx264', '-preset', 'medium', '-crf', str(crf), '-profile:v', 'high', '-g', str(rng.choice([48, 60, 72])),
           '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709',
           '-c:a', 'aac', '-b:a', rng.choice(['160k', '192k']), '-ar', '48000',
           '-map_metadata', '-1', '-movflags', '+faststart', tmp]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(tmp):
        die('ffmpeg failed for %s: %s' % (e['base'], r.stderr.strip()[-400:]))
    got = media_duration(ff, tmp)
    if abs(got - dur) > 0.25 or os.path.getsize(tmp) < 300000:
        die('bad output for %s: %.2f s (wanted %.2f), %d bytes' % (e['base'], got, dur, os.path.getsize(tmp)))
    os.replace(tmp, dst)
    return dict(seconds=round(got, 2), mb=round(os.path.getsize(dst) / 1e6, 1), zoom=round(z, 3), start_cut=round(ss, 3), end_cut=round(end_cut, 3))


# ---------------------------------------------------------------- public upload

def commit_tree(tree, msg):
    if TRAILER:
        msg += '\n\n' + TRAILER
    env = dict(os.environ)
    env.setdefault('GIT_AUTHOR_NAME', 'itjure-trial-reels'); env.setdefault('GIT_AUTHOR_EMAIL', 'noreply@anthropic.com')
    env.setdefault('GIT_COMMITTER_NAME', 'itjure-trial-reels'); env.setdefault('GIT_COMMITTER_EMAIL', 'noreply@anthropic.com')
    r = subprocess.run(['git', 'commit-tree', tree, '-m', msg], cwd=ROOT, capture_output=True, text=True, env=env)
    if r.returncode != 0:
        die('git commit-tree failed: ' + r.stderr.strip()[-300:])
    return r.stdout.strip()


def push_upload(commit):
    for attempt in range(4):
        r = subprocess.run(['git', 'push', '-q', '-f', 'origin', commit + ':refs/heads/' + UPBRANCH], cwd=ROOT, capture_output=True, text=True)
        if r.returncode == 0:
            return
        time.sleep(20 + 20 * attempt)
    die('could not push the upload branch: ' + r.stderr.strip()[-400:])


def upload(files, date):
    """Puts the files on the upload branch as one parentless commit. The working tree is not touched."""
    lines = []
    for path in files:
        blob = git('hash-object', '-w', path)
        lines.append('100644 blob %s\t%s' % (blob, os.path.basename(path)))
    tree = git('mktree', inp='\n'.join(lines) + '\n')
    commit = commit_tree(tree, 'Trial reel files for %s' % date)
    push_upload(commit)
    return commit


def url_ok(url, size):
    for attempt in range(8):
        try:
            req = urllib.request.Request(url, method='HEAD', headers={'User-Agent': 'itjure-trial-reels'})
            with urllib.request.urlopen(req, timeout=30) as r:
                n = int(r.headers.get('Content-Length') or 0)
                if r.status == 200 and (n == size or n == 0):
                    return True
        except Exception:
            pass
        time.sleep(6)
    return False


def cmd_blank():
    tree = git('mktree', inp='')
    push_upload(commit_tree(tree, 'Empty the trial reel upload branch'))
    print('upload branch emptied')


# ---------------------------------------------------------------- build

def cmd_build(args):
    if not args:
        die('usage: build DATE [--have HH:MM,HH:MM] [--no-upload]')
    date = args[0]
    have, no_upload = set(), '--no-upload' in args
    if '--have' in args:
        have = set(t.strip() for t in args[args.index('--have') + 1].split(',') if t.strip())
    state, pool = load('state.json'), load('pool.json')
    days = pending_days(state, pool)
    if not days or date != days[0].isoformat():
        die('%s is not the next date to schedule (run `next`; expected %s)' % (date, days[0].isoformat() if days else 'nothing'))
    ff = ffmpeg_bin()
    outdir = os.path.join(WORK, date)
    os.makedirs(outdir, exist_ok=True)
    now = datetime.datetime.now(TZ)
    d = datetime.date.fromisoformat(date)
    posts, skipped = [], []
    for e in day_lineup(state, pool, d):
        hh, mm = map(int, e['slot'].split(':'))
        when = datetime.datetime(d.year, d.month, d.day, hh, mm, tzinfo=TZ)
        if e['slot'] in have:
            skipped.append('%s already has a post' % e['slot']); continue
        if when < now + datetime.timedelta(minutes=MIN_LEAD_MIN):
            skipped.append('%s is too close or in the past' % e['slot']); continue
        if 'DT8NgodCGYL' in e['src']:
            die('the excluded reel DT8NgodCGYL is in the pool - remove it from auto/pool.json')
        if not os.path.exists(os.path.join(ROOT, e['src'])):
            die('missing source file ' + e['src'])
        name = '%s_%s_%s.mp4' % (date.replace('-', ''), e['slot'].replace(':', ''), e['base'])
        dst = os.path.join(outdir, name)
        info = make_variant(ff, e, date, dst)
        posts.append(dict(e, name=name, path=dst, when=when, made=info))
    if not posts:
        print('NOTHING TO CREATE for %s (%s). Run: python3 auto/daily.py commit %s' % (date, '; '.join(skipped), date))
        return
    if no_upload:
        for p in posts:
            print('%s  %-34s %s' % (p['slot'], p['name'], json.dumps(p['made'])))
        print('files in ' + outdir)
        return
    commit = upload([p['path'] for p in posts], date)
    bad = []
    for p in posts:
        p['url'] = 'https://raw.githubusercontent.com/%s/%s/%s' % (REPO, commit, p['name'])
        if not url_ok(p['url'], os.path.getsize(p['path'])):
            bad.append(p['name'])
    if bad:
        die('uploaded files are not publicly reachable (%s). The repo %s must be PUBLIC for Metricool to fetch the videos; '
            'do not change it yourself - report this to the owner.' % (', '.join(bad), REPO))
    print('DATE %s - %d posts to create with the Metricool createScheduledPost tool (blogId "%s").' % (date, len(posts), BLOG))
    print('For each post pass `date` and `info` exactly as printed (info is one JSON string).')
    for s in skipped:
        print('skipped: ' + s)
    for i, p in enumerate(posts, 1):
        info = {"autoPublish": True, "descendants": [], "draft": False, "firstCommentText": "", "hasNotReadNotes": False,
                "media": [p['url']], "mediaAltText": [], "providers": [{"network": "instagram"}],
                "publicationDate": {"dateTime": p['when'].strftime('%Y-%m-%dT%H:%M:%S'), "timezone": "Europe/Zagreb"},
                "shortener": False, "smartLinkData": {"ids": []}, "text": p['caption'], "videoCoverMilliseconds": p['cover'],
                "instagramData": {"type": "TRIAL_REEL", "showReelOnFeed": True, "isAiGenerated": False}}
        print('\nPOST %d/%d  slot %s  %s  (%s s, %s MB)' % (i, len(posts), p['slot'], p['name'], p['made']['seconds'], p['made']['mb']))
        print('date: ' + p['when'].isoformat())
        print('info: ' + json.dumps(info, ensure_ascii=False, separators=(',', ':')))
    print('\nWhen every post above was created: python3 auto/daily.py commit %s' % date)


# ---------------------------------------------------------------- commit

def cmd_commit(args):
    if not args:
        die('usage: commit DATE [--keep]')
    date = args[0]
    state, pool = load('state.json'), load('pool.json')
    days = pending_days(state, pool)
    if not days or date != days[0].isoformat():
        die('%s is not the date that was being scheduled (expected %s)' % (date, days[0].isoformat() if days else 'nothing'))
    lineup = day_lineup(state, pool, datetime.date.fromisoformat(date))
    state['web_next'] += sum(1 for e in lineup if e['group'] == 'web')
    state['talk_next'] += sum(1 for e in lineup if e['group'] == 'talk')
    state['scheduled_through'] = date
    save('state.json', state)
    with open(os.path.join(HERE, 'log.md'), 'a', encoding='utf-8') as f:
        f.write('- %s: %s\n' % (date, ' | '.join('%s %s' % (e['slot'], e['base']) for e in lineup)))
    git('add', 'auto/state.json', 'auto/log.md')
    msg = 'Trial reels scheduled for %s' % date
    if TRAILER:
        msg += '\n\n' + TRAILER
    git('-c', 'user.name=itjure-trial-reels', '-c', 'user.email=noreply@anthropic.com', 'commit', '-q', '-m', msg)
    for attempt in range(4):
        r = subprocess.run(['git', 'push', '-q', 'origin', 'HEAD:' + BRANCH], cwd=ROOT, capture_output=True, text=True)
        if r.returncode == 0:
            break
        subprocess.run(['git', 'pull', '-q', '--rebase', 'origin', BRANCH], cwd=ROOT, capture_output=True, text=True)
        time.sleep(15 + 15 * attempt)
    else:
        die('state was updated locally but could not be pushed: ' + r.stderr.strip()[-300:])
    if '--keep' not in args:
        cmd_blank()
    print('recorded: scheduled through %s' % date)


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else ''
    if cmd == 'next':
        cmd_next()
    elif cmd == 'build':
        cmd_build(sys.argv[2:])
    elif cmd == 'commit':
        cmd_commit(sys.argv[2:])
    elif cmd == 'blank':
        cmd_blank()
    else:
        print(__doc__ or 'usage: daily.py next | build DATE | commit DATE | blank')
