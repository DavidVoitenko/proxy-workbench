"""Read-only terminal status for the local Proxy Workbench API (stdlib only)."""
import argparse
import http.client
import json
import os
import sys
import time
from urllib.parse import quote

MAX_RESPONSE = 4 * 1024 * 1024


class StatusError(Exception):
    """An error whose message is safe to show without server response text."""


def get(port, token, path):
    # HTTPConnection does not follow redirects or use environment proxies.
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        connection.request('GET', path, headers={'Authorization': 'Bearer ' + token,
                                                 'Accept': 'application/json'})
        response = connection.getresponse()
        if response.status == 401:
            raise StatusError('401: API key is missing or invalid. Check PROXY_WORKBENCH_KEY.')
        if response.status == 403:
            raise StatusError('403: API key lacks permission. Check read.status and collections.read.')
        if response.status != 200:
            raise StatusError(f'HTTP {response.status}: status request failed.')
        body = response.read(MAX_RESPONSE + 1)
        if len(body) > MAX_RESPONSE:
            raise StatusError('The API response is too large for this status example.')
    except (OSError, http.client.HTTPException):
        raise StatusError('Proxy Workbench is not running or unreachable. Start the local app '
                          'or run ./run.sh serve, and check its port.') from None
    finally:
        connection.close()
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        raise StatusError('The API returned an unexpected response.') from None
    if not isinstance(data, dict):
        raise StatusError('The API returned an unexpected response.')
    return data


def count(data, field):
    value = data.get(field)
    if type(value) is not int or value < 0:
        raise StatusError('The API returned an unexpected response.')
    return value


def encoded(value):
    try:
        return quote(value, safe='')
    except UnicodeError:
        raise StatusError('The API returned an unexpected response.') from None


def collections(port, token):
    path = '/v1/collections'
    seen = set()
    while True:
        page = get(port, token, path)
        items = page.get('items')
        if not isinstance(items, list):
            raise StatusError('The API returned an unexpected response.')
        yield from items
        cursor = page.get('next_cursor')
        if cursor is None or cursor == '':
            break
        if not isinstance(cursor, str) or cursor in seen:
            raise StatusError('The API returned an unexpected response.')
        seen.add(cursor)
        path = '/v1/collections?cursor=' + encoded(cursor)


def report(port, token):
    readiness = get(port, token, '/v1/readiness')
    queue = get(port, token, '/v1/queue')
    ready = readiness.get('ready')
    if type(ready) is not bool:
        raise StatusError('The API returned an unexpected response.')
    lines = [f"Ready: {'yes' if ready else 'no'}",
             f"Queue: {count(queue, 'depth')}/{count(queue, 'capacity')}"]
    states = ('queued', 'running', 'paused')
    if all(state in queue for state in states):
        lines[-1] += ' (' + ', '.join(f'{state} {count(queue, state)}' for state in states) + ')'
    lines.append('Collections (visible to your key):')
    has_collections = False
    for collection in collections(port, token):
        if not isinstance(collection, dict):
            raise StatusError('The API returned an unexpected response.')
        identifier = collection.get('id')
        if not isinstance(identifier, str) or identifier in ('', '.', '..'):
            raise StatusError('The API returned an unexpected response.')
        name = collection.get('name')
        if not isinstance(name, str) or not name:
            name = identifier
        # Do not allow terminal control characters or an echoed key in the label.
        label = ''.join(char if char.isprintable() else ' ' for char in name.replace(token, '[redacted]'))
        members = get(port, token, '/v1/collections/' + encoded(identifier) + '/members?limit=1')
        # The list endpoint returns collection metadata, not membership counts.
        # The member page's total is the full count, not the number of rows returned.
        lines.append(f"  {label}: {count(members, 'total')} proxies")
        has_collections = True
    if not has_collections:
        lines.append('  No collections visible.')
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true', help='Print one report, then exit.')
    parser.add_argument('--port', type=int, default=8765, help='Local API port (default: 8765).')
    args = parser.parse_args(argv)
    if not 1 <= args.port <= 65535:
        parser.error('--port must be between 1 and 65535')
    token = os.environ.get('PROXY_WORKBENCH_KEY', '')
    if not token or not token.isascii() or not token.isprintable() or any(c.isspace() for c in token):
        print('Set PROXY_WORKBENCH_KEY to a valid API key in your environment.', file=sys.stderr)
        return 1
    try:
        while True:
            print(report(args.port, token), flush=True)
            if args.once:
                return 0
            print(flush=True)
            time.sleep(5)
    except KeyboardInterrupt:
        return 0
    except StatusError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
