#!/usr/bin/env bash
# Who visited the site: a summary of Caddy's access log (kept 14 days).
#
# Usage: deploy/visits.sh [days] [user@host]   (default: 14 days, ubuntu@martinvolk.me)
# Env:   VISITS_KEY (SSH key, default ~/.ssh/martinvolk-lightsail)
#
# Lists every visitor (IP address) that opened a page, newest first: when,
# which pages, quiz logins and how many quiz photos were loaded, and the
# browser. Your own connection (the one this SSH session comes from) is
# marked "you". Bots and scanners are counted in one line at the end.
# Photos are cached by the browser, so "photos" counts first loads per device.

set -euo pipefail

days=${1:-14}
host=${2:-ubuntu@martinvolk.me}
key=${VISITS_KEY:-$HOME/.ssh/martinvolk-lightsail}

# Runs on the server: the client IP of this SSH session, then every log line.
remote=$(cat <<'SH'
echo "${SSH_CONNECTION%% *}"
cd ~/personal-website &&
docker compose exec -T proxy sh -c 'cat /var/log/caddy/access*.log 2>/dev/null; zcat /var/log/caddy/access*.log.gz 2>/dev/null; true'
SH
)

summary=$(cat <<'PY'
import json, re, sys, time
from collections import Counter
from datetime import datetime
from zoneinfo import ZoneInfo

days = int(sys.argv[1])
tz = ZoneInfo('Europe/Vienna')
me = sys.stdin.readline().strip()
cutoff = time.time() - days * 86400
BOT = re.compile(r'bot|crawl|spider|slurp|curl|wget|python|go-http|java/|okhttp|scan|zgrab|httpx|'
                 r'headless|facebookexternal|preview', re.I)
LOGIN = {303: 'ok', 401: 'wrong', 429: 'blocked'}


def when(ts):
    return datetime.fromtimestamp(ts, tz).strftime('%a %d.%m. %H:%M')


def browser(ua):
    os_ = next((n for k, n in [('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', 'Android'),
                               ('Windows', 'Windows'), ('Mac OS', 'Mac'), ('Linux', 'Linux')] if k in ua), '?')
    br = next((n for k, n in [('Edg/', 'Edge'), ('OPR/', 'Opera'), ('Firefox/', 'Firefox'), ('CriOS', 'Chrome'),
                              ('Chrome/', 'Chrome'), ('Safari/', 'Safari')] if k in ua), '?')
    return f'{os_} {br}' if ua else 'unknown browser'


visitors = {}
first_ts = last_ts = None
for line in sys.stdin:
    try:
        e = json.loads(line)
    except ValueError:
        continue
    if e.get('msg') != 'handled request' or e.get('ts', 0) < cutoff:
        continue
    ts, r, status = e['ts'], e.get('request', {}), e.get('status', 0)
    first_ts = ts if first_ts is None else min(first_ts, ts)
    last_ts = ts if last_ts is None else max(last_ts, ts)
    ip = r.get('client_ip') or r.get('remote_ip') or '?'
    headers = r.get('headers', {})
    ua = (headers.get('User-Agent') or [''])[0]
    path = r.get('uri', '').split('?')[0]
    v = visitors.setdefault(ip, {'first': ts, 'last': ts, 'requests': 0, 'pages': Counter(),
                                 'logins': Counter(), 'photos': 0, 'uas': Counter()})
    v['first'], v['last'] = min(v['first'], ts), max(v['last'], ts)
    v['requests'] += 1
    v['uas'][ua] += 1
    method = r.get('method')
    if method == 'GET' and 'text/html' in (headers.get('Accept') or [''])[0] and status in (200, 304):
        v['pages'][path] += 1
    if method == 'POST' and path == '/quiz/login':
        v['logins'][LOGIN.get(status, f'status {status}')] += 1
    if path.startswith('/quiz/data/img/') and status in (200, 304):
        v['photos'] += 1

if first_ts is None:
    print(f'No requests logged in the last {days} days.')
    sys.exit()
print(f'Log from {when(first_ts)} to {when(last_ts)} (Vienna time), last {days} days\n')

people, bots = [], []
for ip, v in visitors.items():
    ua = v['uas'].most_common(1)[0][0]
    is_bot = bool(BOT.search(ua)) or not v['pages']
    (bots if is_bot and ip != me else people).append((ip, v, ua))

for ip, v, ua in sorted(people, key=lambda p: -p[1]['last']):
    tag = '  (you)' if ip == me else ''
    print(f"{ip}{tag}  {when(v['first'])} - {when(v['last'])}, {browser(ua)}")
    pages = ', '.join(f'{p} ({n})' if n > 1 else p for p, n in v['pages'].most_common(8))
    print(f"    pages: {pages or '-'}")
    quiz = []
    if v['logins']:
        quiz.append('logins: ' + ', '.join(f'{n} {k}' for k, n in v['logins'].items()))
    if v['photos']:
        quiz.append(f"{v['photos']} photo{'s' if v['photos'] != 1 else ''} loaded")
    if quiz:
        print(f"    quiz: {'; '.join(quiz)}")
    print()

if bots:
    print(f'Bots and scanners (no page opened, or a bot user agent): {len(bots)} IPs, '
          f"{sum(v['requests'] for _, v, _ in bots)} requests")
PY
)

ssh -i "$key" "$host" "$remote" | python3 -c "$summary" "$days"
