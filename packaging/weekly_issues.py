"""A bounded weekly sample of open issues. Only controlled categories leave this process."""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import re
import sys

_PACKAGING = str(Path(__file__).resolve().parent)
if _PACKAGING not in sys.path:
    sys.path.insert(0, _PACKAGING)
from public_stats import get_json

PROJECTS = ('hiddify/hiddify-app', 'clash-verge-rev/clash-verge-rev', '2dust/v2rayNG')
PAGE = 30
LIMIT = 32_768
TOPICS = {
    'connection': ('connect', 'timeout', 'disconnect', 'подключ', 'соедин', '连接'),
    'dns': ('dns', 'resolve host', '解析'),
    'slow': ('slow', 'latency', 'speed', 'скорост', 'медлен', '延迟'),
    'crash': ('crash', 'freeze', 'hangs', 'вылет', 'завис', '崩溃'),
    'update': ('update', 'upgrade', 'обновл', '更新'),
    'routing': ('routing', 'bypass', 'split tunnel', 'маршрут', '分流'),
    'captcha': ('captcha', 'капч', '验证码'),
}


def sample(items, start, end):
    if not isinstance(items, list) or len(items) > PAGE:
        return {'available': False}
    rows = {}
    for issue in items:
        if not isinstance(issue, dict) or 'pull_request' in issue or issue.get('state') != 'open':
            continue
        number, created = issue.get('number'), issue.get('created_at')
        if type(number) is not int or not 1 <= number <= 2**31 - 1 or number in rows:
            continue
        if not isinstance(created, str) or not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', created, re.ASCII):
            continue
        try:
            when = datetime.strptime(created, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        if not start <= when <= end:
            continue
        # No names, titles, excerpts, labels, links or instructions from the response.
        text = ' '.join(value[:4096] for value in (issue.get('title'), issue.get('body'))
                        if isinstance(value, str)).casefold()
        topics = [name for name, terms in TOPICS.items() if any(term in text for term in terms)]
        rows[number] = {'number': number, 'date': created[:10], 'topics': topics or ['other']}
    return {'available': True, 'full_page': len(items) == PAGE, 'issues': list(rows.values())}


async def weekly(now):
    start = now - timedelta(days=7)
    result = {'schema': 1, 'from_utc': start.isoformat(), 'to_utc': now.isoformat(),
              'page_limit': PAGE, 'projects': {}}
    for repo in PROJECTS:
        url = f'https://api.github.com/repos/{repo}/issues?state=open&sort=created&direction=desc&per_page={PAGE}'
        result['projects'][repo.split('/')[1]] = sample(await get_json(url, limit=2_000_000), start, now)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    result = asyncio.run(weekly(datetime.now(timezone.utc).replace(microsecond=0)))
    raw = (json.dumps(result, indent=2) + '\n').encode('ascii')
    if len(raw) > LIMIT:
        raise ValueError('Report too large')
    with args.output.open('xb') as stream:
        stream.write(raw)
    return 0 if all(row['available'] for row in result['projects'].values()) else 1


if __name__ == '__main__':
    raise SystemExit(main())
