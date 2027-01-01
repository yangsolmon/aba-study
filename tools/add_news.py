"""Add one day's items to docs/news.json and publish it: add_news.py <items.json> [--date YYYY-MM-DD] [--no-push]
items.json = [{k:'exam|news|korea|paper', t:title, s:summary, w:link to the study (optional), ch:[chapter numbers], src:source, pd:'YYYY-MM-DD', u:'https://...', part:true if only an extract was read}]"""
import json, re, subprocess, sys, time, datetime as dt
from pathlib import Path
R = Path(__file__).resolve().parent.parent; F = R / 'docs/news.json'
a = sys.argv[1:]; day = a[a.index('--date') + 1] if '--date' in a else dt.date.today().isoformat()
new = json.loads(Path(a[0]).read_text(encoding='utf-8')); D = json.loads(F.read_text(encoding='utf-8')) if F.exists() else {'days': []}
have = {x['u'] for d in D['days'] for x in d['items']}; ok = []; bad = []
for x in new:
    e = []
    if x.get('k') not in ('exam', 'news', 'korea', 'paper'): e.append('k')
    if not (5 <= len(x.get('t', '')) <= 90): e.append('t length')
    if not (40 <= len(x.get('s', '')) <= 420): e.append('s length')
    if not re.match(r'https://[^\s<>"]+$', x.get('u', '')): e.append('u')
    if not re.match(r'\d{4}-\d\d-\d\d$', x.get('pd', '')) or x['pd'] > dt.date.today().isoformat(): e.append('pd')
    if not x.get('src') or any(not (isinstance(c, int) and 1 <= c <= 31) for c in x.get('ch', [])): e.append('src/ch')
    if re.search(r'(습니다|해요|에요|예요|세요)[.!?]?(\s|$)', x.get('s', '') + ' ' + x.get('w', '')): e.append('style: ~다 or noun endings only')
    if re.search('BACB|BCBA|BCaBA|bacb', json.dumps(x, ensure_ascii=False)) and x.get('k') == 'exam': e.append('BACB news is not wanted')
    if re.search('흰' + '둥이', json.dumps(x, ensure_ascii=False)): e.append('nickname')
    if e: bad.append((x.get('t'), e)); continue
    if x['u'] in have: print('already there:', x['t']); continue
    have.add(x['u']); ok.append({k: x[k] for k in ('k', 't', 's', 'w', 'ch', 'src', 'pd', 'u', 'part') if x.get(k)})
if bad: print('NOT SAVED, fix these:', *bad, sep='\n'); sys.exit(1)
d = next((d for d in D['days'] if d['d'] == day), None)
if not d: d = {'d': day, 'items': []}; D['days'].append(d)
d['items'] += ok; D['days'] = sorted(D['days'], key=lambda d: d['d'], reverse=True)[:90]; D['at'] = dt.datetime.now().astimezone().isoformat(timespec='minutes')
F.write_text(json.dumps(D, ensure_ascii=False, indent=1), encoding='utf-8', newline='\n'); print('saved', len(ok), 'items for', day)
if '--no-push' in a: sys.exit()
def git(*c): return subprocess.run(['git', '-C', str(R), *c], capture_output=True, text=True, encoding='utf-8')
for k in range(6):   # another job of this project may be committing at the same moment
    git('add', 'docs/news.json'); r = git('commit', '-m', f'ABA news {day}', '--', 'docs/news.json')
    p = git('push')
    if p.returncode == 0 and not git('status', '--porcelain', 'docs/news.json').stdout.strip(): print('published'); break
    print('retry', (r.stderr + p.stderr)[-200:]); time.sleep(8)
else: sys.exit('not published')
