"""UFC ALERT: ESPN scoreboard -> Supabase. Run on a trusted server only."""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError

ESPN = 'https://site.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard'
# Change these only if existing DB CHECK constraints require different values.
STATUS = {'pre': 'scheduled', 'in': 'live', 'post': 'finished'}
CARD = {'early': 'early_prelims', 'prelim': 'prelims', 'main': 'main_card',
        'co': 'co_main', 'head': 'main_event', 'unknown': 'unknown'}


def request(url, headers=None, payload=None):
    req = Request(url, data=None if payload is None else json.dumps(payload).encode(),
                  headers={'Accept': 'application/json', 'User-Agent': 'UFC-ALERT/1.0', **(headers or {})},
                  method='GET' if payload is None else 'POST')
    try:
        with urlopen(req, timeout=40) as response:
            body = response.read()
            return json.loads(body) if body else None
    except HTTPError as e:
        # Avoid dumping headers or credentials in public Actions logs.
        detail = e.read().decode(errors='replace')[:1000]
        key = os.environ.get('SUPABASE_SECRET_KEY')
        if key:
            detail = detail.replace(key, '[REDACTED]')
        raise RuntimeError(f'HTTP {e.code}: {detail}') from None


def state(obj):
    return STATUS.get((obj.get('status') or {}).get('type', {}).get('state'))


def fighter_name(c):
    a = c.get('athlete') or {}
    return a.get('displayName') or a.get('fullName') or c.get('displayName')


def category(c):
    # Use explicit labels only; don't assume the list is in main-event order.
    fields = [c.get(k) for k in ('cardSegment', 'cardType', 'card', 'cardTitle', 'notes')]
    text = json.dumps(fields, ensure_ascii=False).lower().replace('_', ' ').replace('-', ' ')
    if 'co main' in text or 'comain' in text:
        return 'co'
    if 'main event' in text:
        return 'head'
    if 'early prelim' in text:
        return 'early'
    if 'prelim' in text:
        return 'prelim'
    if 'main card' in text or '"main"' in text:
        return 'main'
    return 'unknown'


def convert(events, now):
    event_rows, fight_rows = {}, {}
    for event in events:
        name = event.get('name') or event.get('shortName')
        if not name or not str(event.get('id', '')).isdigit():
            continue
        event_id = int(event['id'])
        bouts = event.get('competitions') or []
        venue = event.get('venue') or next((b.get('venue') for b in bouts if b.get('venue')), {})
        start = event.get('date') or event.get('startDate')
        event_rows[event_id] = dict(id=event_id, name=name, starts_at=start,
                                   venue=venue.get('fullName'), status=state(event) or STATUS['pre'])
        for index, bout in enumerate(bouts, 1):
            people = bout.get('competitors') or []
            if len(people) != 2 or not str(bout.get('id', '')).isdigit():
                continue
            people = sorted(people, key=lambda p: p.get('order') or 0)
            names = [fighter_name(p) for p in people]
            if not all(names):
                continue
            fight_id = int(bout['id'])
            cat = category(bout)
            rounds = bout.get('scheduledRounds') or bout.get('numberOfRounds') or bout.get('rounds')
            if not isinstance(rounds, int) or rounds not in (3, 5):
                # Schema requires an integer. 3/5 is an estimate when not supplied.
                rounds = 5 if cat == 'head' else 3
            order = bout.get('boutOrder') or bout.get('order') or index
            try:
                order = int(order)
            except (ValueError, TypeError):
                order = index
            fight_rows[fight_id] = dict(id=fight_id, event_id=event_id,
                red_fighter=names[0], blue_fighter=names[1], card_type=CARD[cat],
                bout_order=order, rounds=rounds,
                estimated_start_at=bout.get('scheduledStartTime'),
                status=state(bout) or STATUS['pre'], updated_at=now.isoformat())
    return list(event_rows.values()), list(fight_rows.values())


def main():
    url = os.environ['SUPABASE_URL'].rstrip('/').removesuffix('/rest/v1')
    key = os.environ['SUPABASE_SECRET_KEY']
    if not key.startswith('sb_secret_'):
        raise RuntimeError('SUPABASE_SECRET_KEY must be a new sb_secret_ key')
    now = datetime.now(timezone.utc)
    # Include the past week and the next 60 days, including across New Year.
    dates = f'{now-timedelta(days=7):%Y%m%d}-{now+timedelta(days=60):%Y%m%d}'
    data = request(ESPN + '?' + urlencode({'dates': dates, 'limit': 100}))
    if not isinstance(data, dict) or not isinstance(data.get('events'), list):
        raise RuntimeError('Unexpected ESPN response format')
    events, fights = convert(data['events'], now)
    if not events or not fights:
        raise RuntimeError(f'ESPN returned {len(events)} events / {len(fights)} fights; no DB writes made')
    headers = {'apikey': key, 'Content-Type': 'application/json',
               'Prefer': 'resolution=merge-duplicates,return=minimal,missing=default'}
    for table, rows in [('events', events), ('fights', fights)]:
        for i in range(0, len(rows), 100):
            request(f'{url}/rest/v1/{table}?on_conflict=id', headers, rows[i:i+100])
        print(f'{table}: {len(rows)} rows upserted', flush=True)
    print('UFC schedule sync completed')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        sys.exit(str(exc))
