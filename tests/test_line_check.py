"""Speed, cleanliness and leaks: what is said for which answers. Every answer is prepared, nothing leaves the computer."""
import asyncio
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest import mock
from urllib.parse import parse_qs

import httpx

from proxy_workbench import line_check, probe_dnsbl
from proxy_workbench.unblock import service_check, service_jobs
from proxy_workbench.unblock.service import Service
from tests.offline_guard import offline_network

OWN, EXIT, OTHER = '192.0.2.10', '203.0.113.77', '198.51.100.5'


class World:
    """The asked services in memory. `through` is what sites see of a request that goes through a proxy."""

    def __init__(self):
        self.address = dict(direct=OWN, through=EXIT)
        self.networks = {'192.0.2.': (64500, 'HOMENET - Home Telecom, XX'), '203.0.113.': (64501, 'HOST - Big Hosting, XX'),
                         '198.51.100.': (64502, 'NAMES - Public Names, XX')}
        self.listed, self.dead, self.silent = {}, set(), set()
        self.resolver, self.kind, self.detections = OTHER, 'Hosting', {}
        self.asked, self.moved = [], 0

    def open(self, proxy=None, timeout=6.0, **more):
        return httpx.AsyncClient(transport=httpx.MockTransport(lambda request: self.answer(request, proxy)))

    def number(self, reversed_name):
        address = '.'.join(reversed(reversed_name.split('.')[:4]))
        return next((row for start, row in self.networks.items() if address.startswith(start)), None)

    def dns(self, name, kind):
        for zone in (*line_check.LISTS, line_check.TOR):
            if name.endswith('.' + zone):
                if zone in self.silent:
                    return dict(Status=2)
                address = '.'.join(reversed(name.removesuffix('.' + zone).split('.')))
                hit = zone not in self.dead and (address == '127.0.0.2' or address in self.listed.get(zone, ()))
                return dict(Status=0, Answer=[dict(type=1, data='127.0.0.2')]) if hit else dict(Status=3)
        if name.endswith('.origin.asn.cymru.com') and (row := self.number(name)):
            return dict(Status=0, Answer=[dict(type=16, data=f'"{row[0]} | 203.0.113.0/24 | XX | ripencc | 2020-01-01"')])
        if name.endswith('.asn.cymru.com'):
            row = next((row for row in self.networks.values() if name == f'AS{row[0]}.asn.cymru.com'), None)
            return dict(Status=0, Answer=[dict(type=16, data=f'"{row[0]} | XX | ripencc | 2020-01-01 | {row[1]}"')]) if row else dict(Status=3)
        return dict(Status=3)

    async def answer(self, request, proxy):
        url, host = request.url, request.url.host
        self.asked.append((host, url.path, proxy))
        if host in self.silent:
            raise httpx.ConnectError('silent')
        if host == 'speed.cloudflare.com':
            if url.path == '/__up':
                self.moved += len(await request.aread())
                return httpx.Response(200)
            size = int(parse_qs(url.query.decode())['bytes'][0])
            self.moved += size

            async def body():
                left = size
                while left > 0:
                    await asyncio.sleep(.03)
                    yield bytes(min(left, 262144))
                    left -= 262144
            return httpx.Response(200, content=body())
        if url.path == '/cdn-cgi/trace':
            if ':' in host:
                raise httpx.ConnectError('no IPv6')
            address = self.address['through' if proxy else 'direct']
            return httpx.Response(200, text=f'fl=1\nip={address}\nloc=NL\nwarp=off\n')
        if url.path in ('/dns-query', '/resolve'):
            query = parse_qs(url.query.decode())
            return httpx.Response(200, json=self.dns(query['name'][0], query['type'][0]))
        if host == 'proxycheck.io':
            address = parse_qs((await request.aread()).decode())['ips'][0]
            signs = dict(proxy=False, vpn=False, compromised=False, tor=False, hosting=False) | self.detections
            return httpx.Response(200, json={'status': 'ok', address: dict(network=dict(type=self.kind), detections=signs)})
        if host == 'bash.ws':
            if url.path == '/id':
                return httpx.Response(200, text='00ff00ff00ff00ff')
            number, name = next(row for start, row in self.networks.items() if self.resolver.startswith(start))
            return httpx.Response(200, json=[dict(ip=EXIT, type='ip'), dict(ip=self.resolver, country='nl', asn=f'AS{number} {name}', type='dns'),
                                             dict(ip='DNS may be leaking.', type='conclusion')])
        return httpx.Response(200)


class Parts(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.world = World()
        line_check._alive.clear()
        # The review of exits refuses addresses out of the documentation range, and this test has no others.
        self.enterContext(mock.patch('proxy_workbench.exit_screen._ip', lambda value: value if value.count('.') == 3 else None))
        self.enterContext(offline_network())

    async def test_a_speed_is_what_has_arrived_and_the_budget_holds(self):
        seen = []
        async with self.world.open() as way:
            down, least = await line_check.download(way, 12_000_000, tell=lambda **now: seen.append(now))
            up, _ = await line_check.upload(way, 1_000_000)
        self.assertGreater(down, 5)
        self.assertFalse(least)
        self.assertIsNotNone(up)
        self.assertLessEqual(self.world.moved, 13_000_000)
        self.assertTrue(seen and all(0 < row['share'] <= 1 and row['part'] == 'down' for row in seen))
        self.assertLess(line_check.DOWN + line_check.UP, 25_000_000)

    async def test_a_slow_line_is_measured_by_the_part_that_came(self):
        async with self.world.open() as way:
            begin = time.monotonic()
            down, _ = await line_check.download(way, 200_000_000, seconds=1.0)
        self.assertLess(time.monotonic() - begin, 3)
        self.assertGreater(down, 5)

    async def test_no_answer_is_no_number(self):
        self.world.silent.add('speed.cloudflare.com')
        async with self.world.open() as way:
            with self.assertRaises(line_check.NoAnswer):
                await line_check.download(way)

    def test_words_for_a_speed(self):
        self.assertEqual([line_check.enough(value) for value in (None, .4, 1.5, 5, 24.9, 25)], [None, 'slow', 'web', 'hd', 'hd', '4k'])

    async def test_clean_needs_two_lists_that_work(self):
        async with self.world.open() as way:
            lists, tor = await line_check.listed(way, EXIT)
            self.assertEqual((line_check.verdict(lists), tor), ('clean', False))
            self.world.listed['bl.spamcop.net'] = [EXIT]
            lists, _ = await line_check.listed(way, EXIT)
            self.assertEqual((line_check.verdict(lists), line_check.named(lists)), ('listed', ['SpamCop']))

    async def test_a_dead_list_or_a_silent_one_says_nothing(self):
        # A closed list answers "not listed" to every question, also about its own test address.
        self.world.dead.update(['dnsbl.dronebl.org', 'bl.spamcop.net'])
        async with self.world.open() as way:
            lists, _ = await line_check.listed(way, EXIT)
        self.assertEqual(lists, {'DroneBL': None, 'SpamCop': None, 'blocklist.de': False})
        self.assertEqual(line_check.verdict(lists), 'unknown')
        self.assertEqual(line_check.verdict({}), 'unknown')
        self.assertEqual(line_check.verdict(dict(a=None, b=True)), 'listed')

    async def test_an_ipv6_address_is_not_clean_by_lists_that_do_not_know_it(self):
        async with self.world.open() as way:
            lists, tor = await line_check.listed(way, '2001:db8::1')
        self.assertEqual((set(lists), tor), ({'DroneBL'}, None))
        self.assertEqual(line_check.verdict(lists), 'unknown')

    async def test_what_kind_of_address_it_is(self):
        self.world.detections = dict(vpn=True, hosting=True)
        async with self.world.open() as way:
            self.assertEqual(await line_check.owner(way, EXIT), (64501, 'Big Hosting'))
            found = await line_check.known(way, EXIT)
        self.assertEqual((found['kind'], found['vpn'], found['harm']), ('hosting', True, False))

    def test_leaks_are_told_by_the_network_of_the_provider(self):
        rows = [dict(address=OTHER, number=64502, name='Public Names')]
        self.assertEqual(line_check.dns_state(rows, 64500, 64501), 'ok')
        self.assertEqual(line_check.dns_state(rows, 64502, 64501), 'leak')
        self.assertEqual(line_check.dns_state(rows, 64502, 64502), 'ok')        # The server is at the same provider.
        self.assertEqual(line_check.dns_state(None, 64500, 64501), 'unknown')
        self.assertEqual(line_check.dns_state(rows, None, 64501), 'unknown')
        numbers = {OWN: 64500, EXIT: 64501}
        for told, state in ((None, 'unknown'), ([], 'ok'), ([EXIT], 'ok'), ([OWN], 'leak')):
            self.assertEqual(line_check.browser_state(told, OWN, 64500, numbers, EXIT), state, told)
        self.assertEqual(line_check.browser_state([OTHER], None, None, {}, EXIT), 'unknown')


class Jobs(unittest.TestCase):
    def setUp(self):
        self.world = World()
        line_check._alive.clear()
        self.enterContext(mock.patch('proxy_workbench.exit_screen._ip', lambda value: value if value.count('.') == 3 else None))
        self.enterContext(mock.patch.object(line_check, 'client', self.world.open))
        self.enterContext(mock.patch.object(line_check, 'public', lambda address: address))
        self.enterContext(mock.patch('proxy_workbench.unblock.public_nodes.public_host', lambda name: not name.startswith('10.')))
        self.enterContext(offline_network())
        self.data = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.service = Service(self.data)
        self.addCleanup(self.service.close)

    def run_job(self, **request):
        reply = self.service.act(request)
        self.assertTrue(reply['ok'], reply)
        job = self.service.jobs.get(reply['job'])
        self.assertTrue(self.service.jobs.wait(job, 30))
        return job

    def connect(self, **more):
        """A connection as the page sees it. Nothing is started."""
        view = self.service.connection.view()
        view.update(dict(phase='connected', running=True, way='key', mode='all', sites='connection', device=False, port=17890, current=dict(id='n1')), **more)
        self.enterContext(mock.patch.object(self.service.connection, 'view', lambda: view))

        async def own():
            return OWN
        self.enterContext(mock.patch.object(self.service.auto, 'own_address', own))

    def test_a_connection_that_hides_everything(self):
        self.connect()
        self.assertEqual(self.run_job(action='check.line', browser=[]).state, 'done')
        line = self.service.act(dict(action='check.now'))['line']
        self.assertEqual((line['way'], line['running'], line['moved']), ('server', False, False))
        self.assertEqual([line[name]['state'] for name in service_check.PARTS], ['done'] * 3)
        self.assertEqual((line['address']['address'], line['address']['verdict'], line['address']['provider']), (EXIT, 'clean', 'Big Hosting'))
        self.assertEqual(line['leaks']['rows'], dict(address='ok', dns='ok', ipv6='ok', webrtc='ok'))
        self.assertEqual(line['leaks']['verdict'], 'ok')
        self.assertTrue(all(proxy for host, _, proxy in self.world.asked if host == 'speed.cloudflare.com'))

    def test_leaks_and_a_browser_that_goes_past(self):
        self.connect()
        self.world.resolver = '192.0.2.53'
        self.run_job(action='check.line', browser=[OWN])
        leaks = self.service.act(dict(action='check.now'))['line']['leaks']
        self.assertEqual((leaks['verdict'], leaks['rows']['dns'], leaks['rows']['webrtc']), ('leak', 'leak', 'leak'))
        self.connect(sites='direct')
        self.run_job(action='check.line')
        leaks = self.service.act(dict(action='check.now'))['line']['leaks']
        self.assertEqual((leaks['verdict'], leaks['rows']['webrtc']), ('past', 'unknown'))

    def test_without_a_connection_it_speaks_about_the_own_line(self):
        self.enterContext(mock.patch.object(line_check, 'lookups', mock.AsyncMock(return_value=[dict(number=64500, name='Home Telecom')])))
        self.run_job(action='check.line', browser=[OWN])
        line = self.service.act(dict(action='check.now'))['line']
        self.assertEqual((line['way'], line['leaks']['verdict'], line['address']['address']), ('none', 'open', OWN))
        self.assertEqual(line['leaks']['resolvers'], ['Home Telecom'])

    def test_a_failed_part_does_not_stop_the_others_and_is_not_good_news(self):
        self.connect()
        self.world.silent.add('speed.cloudflare.com')
        self.world.address['through'] = OWN         # The server does not hide anything.
        self.run_job(action='check.line', browser=[])
        line = self.service.act(dict(action='check.now'))['line']
        self.assertEqual([line[name]['state'] for name in service_check.PARTS], ['failed', 'done', 'done'])
        self.assertEqual((line['leaks']['rows']['address'], line['leaks']['verdict']), ('leak', 'leak'))

    def test_the_address_stays_out_of_the_jobs_and_off_the_disk(self):
        self.enterContext(mock.patch.object(line_check, 'lookups', mock.AsyncMock(return_value=None)))
        self.run_job(action='check.line', browser=[OWN])
        self.assertNotIn(OWN, json.dumps(self.service.act(dict(action='state'))))
        for path in self.data.rglob('*'):
            if path.is_file():
                self.assertNotIn(OWN.encode(), path.read_bytes(), path)

    def test_found_proxies_get_a_speed_and_a_sign_and_keep_them_for_a_day(self):
        good, bad = 'http://203.0.113.9:8080', 'socks5://203.0.113.8:1080'
        self.world.listed['dnsbl.dronebl.org'] = [EXIT]
        job = self.run_job(action='check.proxies', proxies=[good, bad, 'http://10.0.0.1:80', 'http://user:secret@203.0.113.7:80', 'nonsense'])
        self.assertEqual((job.done, job.total, job.result['checked'], job.result['clean']), (2, 2, 2, 0))
        known = self.service.act(dict(action='check.known'))
        self.assertEqual(set(known['rows']), {good, bad})
        row = known['rows'][good]
        self.assertEqual((row['clean'], row['lists'], row['country']), ('listed', ['DroneBL'], 'NL'))
        self.assertGreater(row['mbps'], 0)
        self.assertLessEqual(self.world.moved, 2 * line_check.SAMPLE)
        # Only the lists are asked again: the measured speed stays.
        self.world.listed.clear()
        self.run_job(action='check.proxies', proxies=[good], speed=False)
        row = self.service.act(dict(action='check.known'))['rows'][good]
        self.assertEqual(row['clean'], 'clean')
        self.assertGreater(row['mbps'], 0)
        with mock.patch('time.time', lambda now=time.time: now() + service_check.FRESH + 60):
            self.assertEqual(self.service.act(dict(action='check.known'))['rows'], {})

    def test_a_check_can_be_stopped(self):
        reply = self.service.act(dict(action='check.proxies', proxies=[f'http://203.0.113.{n}:80' for n in range(1, 60)]))
        self.service.act(dict(action='cancel', job=reply['job']))
        job = self.service.jobs.get(reply['job'])
        self.assertTrue(self.service.jobs.wait(job, 10))
        self.assertEqual(job.state, 'cancelled')
        self.assertEqual(self.service.act(dict(action='check.proxies', proxies=['nonsense']))['ok'], True)

    def test_requests_are_checked(self):
        self.assertIn('check.line', service_jobs.ACTIONS)
        self.assertFalse(self.service.act(dict(action='check.proxies'))['ok'])
        self.assertFalse(self.service.act(dict(action='check.line', address=OWN))['ok'])


if __name__ == '__main__':
    unittest.main()
