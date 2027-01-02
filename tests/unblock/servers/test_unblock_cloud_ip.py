"""Address rotation against local servers that follow the rules of each provider API."""
import asyncio
from datetime import datetime, timezone
import hashlib
import hmac
from http.client import parse_headers
import io
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import stat
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.parse import parse_qsl, urlsplit

from proxy_workbench.unblock.servers import cloud_ip, cloud_providers
from proxy_workbench.unblock.servers.cloud_ip import Guard, connect, load_secret, plan, rebind, recover, rotate
from proxy_workbench.unblock.servers.cloud_providers import (DigitalOcean, Hetzner, Lightsail, Scaleway, Secret, Vultr,
                                                             sigv4)
from proxy_workbench.unblock.nodes.model import Node, UnblockError


TOKEN = 'tok-SECRET-0123456789'
OLD, NEW, NEXT, THIRD = '198.51.100.1', '203.0.113.1', '203.0.113.2', '203.0.113.3'


class Refuse(Exception):
    def __init__(self, status, body=None):
        super().__init__(status)
        self.status, self.body = status, body or {}


def only(body, *allowed):
    """The real APIs reject unknown fields, so must the imitation."""
    if set(body or {}) != set(allowed):
        raise Refuse(422, {'error': {'code': 'invalid_input', 'message': 'fields'}})


class Fake:
    """One provider account with the rules all of them share.

    `faults` holds [method, path pattern, what, times]. `words` spells the four
    changes of the API: create, put on, take off, delete. An address stays busy
    for `slow` listings after each change.
    """

    main, first, slots, slow, page, drops_attached = 'srv', 'first', 20, 0, 2, False
    access = {'Authorization': 'Bearer ' + TOKEN}

    def __init__(self):
        self.calls, self.faults, self.count, self.open = [], [], 0, set()
        self.ips = {self.first: dict(id=self.first, ip=OLD, server=self.main, name='first', slow=0)}

    async def start(self):
        self.over = asyncio.Event()
        self.http = await asyncio.start_server(self.serve, '127.0.0.1', 0)
        self.base = 'http://127.0.0.1:%d' % self.http.sockets[0].getsockname()[1]

    async def close(self):
        self.over.set()
        self.http.close()
        for writer in self.open:
            writer.close()              # a client that is still connected must not keep the test waiting
        await self.http.wait_closed()

    async def serve(self, reader, writer):
        """HTTP/1.1 with kept connections in the loop of the test, without threads."""
        self.open.add(writer)
        try:
            while line := await reader.readline():
                method, target, _ = line.decode().split()
                head = b''
                while (line := await reader.readline()).strip():
                    head += line
                headers = parse_headers(io.BytesIO(head + b'\r\n'))
                raw = await reader.readexactly(int(headers.get('Content-Length') or 0))
                status, data, extra = await self.answer(method, target, headers, raw)
                if not status:
                    break               # the connection ends without an answer
                payload = b'' if status == 204 else json.dumps(data).encode()
                extra = ''.join(f'{key}: {value}\r\n' for key, value in extra.items())
                writer.write(f'HTTP/1.1 {status} X\r\n{extra}Content-Length: {len(payload)}\r\n\r\n'.encode() + payload)
                await writer.drain()
        except (OSError, asyncio.IncompleteReadError):
            pass
        finally:
            self.open.discard(writer)
            writer.close()

    def fail(self, method, path, what, times=1):
        self.faults.append([method, re.compile(path), what, times])

    def fault(self, method, path):
        for row in self.faults:
            if row[0] == method and row[1].search(path) and row[3] > 0:
                row[3] -= 1
                return row[2]
        return None

    def named(self, headers, path):
        return path

    async def answer(self, method, target, headers, raw):
        url = urlsplit(target)
        query, body = dict(parse_qsl(url.query)), json.loads(raw) if raw else None
        path = self.named(headers, url.path)
        self.calls.append((method, path, body))
        fault, extra = self.fault(method, path), {}
        try:
            self.authorize(headers, raw)
            if type(fault) is int:
                extra = {'Retry-After': '0'} if fault == 429 else {}
                raise Refuse(fault, {'error': {'code': 'x', 'message': TOKEN}})
            if fault == 'lost_before':
                return 0, None, extra
            status, data = self.route(method, path, query, body)
        except Refuse as error:
            return error.status, error.body, extra
        if fault == 'hang':
            await self.over.wait()      # no answer until the test is over, the client gives up first
        return 0 if fault else status, data, extra

    def authorize(self, headers, raw):
        if any(headers.get(name) != value for name, value in self.access.items()):
            raise Refuse(401, {'error': {'code': 'unauthorized', 'message': 'bad ' + TOKEN}})

    def make(self, number=None, name=''):
        self.count += 1
        ip = f'203.0.113.{self.count}'
        row = dict(id=number or ip, ip=ip, server=None, name=name, slow=self.slow)
        self.ips[row['id']] = row
        return row

    def row(self, number):
        if number not in self.ips:
            raise Refuse(404, {'error': {'code': 'not_found', 'message': ''}})
        return self.ips[number]

    @staticmethod
    def busy(row):
        row['slow'], busy = max(0, row['slow'] - 1), row['slow'] > 0
        return busy

    def move(self, row, server):
        if row['slow']:
            raise Refuse(422, dict(id='unprocessable_entity', message='pending event'))
        if server and (row['server'] or sum(item['server'] == server for item in self.ips.values()) >= self.slots):
            raise Refuse(422, dict(id='unprocessable_entity', message='taken'))
        row.update(server=server, slow=self.slow)

    def drop(self, row):
        if row['slow'] or row['server'] and not self.drops_attached:
            raise Refuse(422, {'error': {'code': 'must_be_unassigned', 'message': ''}})
        del self.ips[row['id']]
        return 204, None

    def part(self, start):
        """A short page, so forgetting the next one is noticed."""
        rows, end = list(self.ips.values()), start + self.page
        return [self.show(row) for row in rows[start:end]], end if end < len(rows) else None

    def on_server(self):
        """Addresses on which the server is reachable right now."""
        return {row['ip'] for row in self.ips.values() if row['server'] == self.main}

    def exist(self):
        return {row['ip'] for row in self.ips.values()}

    def changes(self):
        return [(method, path) for method, path, _ in self.calls if method != 'GET']


class FakeHetzner(Fake):
    main, first, slots, client, old_kind = 42, 7, 1, Hetzner, 'primary'
    words = (('POST', r'/\w+_ips$'), ('POST', r'actions/assign'), ('POST', r'unassign'), ('DELETE', r'_ips/\d+'))

    def __init__(self):
        super().__init__()
        self.status, self.obeys_shutdown, self.actions = 'running', True, {}

    def on_server(self):
        return super().on_server() if self.status == 'running' else set()

    def show(self, row):
        data = dict(id=row['id'], name=row['name'], type='ipv4', ip=row['ip'], blocked=False,
                    protection=dict(delete=row.get('protected', False)))
        if row.get('kind', self.old_kind) == 'primary':
            return dict(data, assignee_id=row['server'], assignee_type='server', auto_delete=False)
        return dict(data, server=row['server'])

    def action(self):
        self.actions[len(self.actions) + 1] = 'running'
        return 201, dict(action=dict(id=len(self.actions), status='running'))

    def pages(self, key, rows, query):
        size, page = int(query['per_page']), int(query['page'])
        following = page + 1 if page * size < len(rows) else None
        return 200, {key: rows[(page - 1) * size:page * size], 'meta': {'pagination': {'next_page': following}}}

    def route(self, method, path, query, body):
        server = dict(id=42, name='srv', status=self.status, location=dict(name='fsn1'))
        if path == '/servers':
            return self.pages('servers', [dict(server, id=41, name='other'), server], query)
        if path == '/servers/42':
            return 200, dict(server=server)
        if path == '/pricing':
            row = dict(type='ipv4', prices=[dict(location='fsn1', price_monthly=dict(net='0.5000', gross='0.5950'))])
            return 200, dict(pricing=dict(currency='EUR', primary_ips=[dict(type='ipv6', prices=[]), row],
                                          floating_ips=[row]))
        states, self.actions = self.actions, dict.fromkeys(self.actions, 'success')
        if found := re.fullmatch(r'/actions/(\d+)', path):
            return 200, dict(action=dict(id=int(found[1]), status=states[int(found[1])]))
        if 'running' in states.values() and method != 'GET':
            raise Refuse(423, {'error': {'code': 'locked', 'message': ''}})
        if found := re.fullmatch(r'/servers/42/actions/(\w+)', path):
            if found[1] == 'poweron':
                self.status = 'running'
            elif found[1] == 'poweroff' or self.obeys_shutdown:
                self.status = 'off'
            return self.action()
        found = re.fullmatch(r'/(primary|floating)_ips(?:/(\d+)(?:/actions/(assign|unassign))?)?', path)
        kind, number, act = found[1], int(found[2] or 0), found[3]
        if not number and method == 'GET':
            rows = [self.show(row) for row in self.ips.values() if kind == row.get('kind', self.old_kind)]
            return self.pages(kind + '_ips', rows, query)
        if not number:
            place = 'location' if kind == 'primary' else 'home_location'
            only(body, 'type', 'name', place, *(('auto_delete',) if kind == 'primary' else ()))
            assert body[place] == 'fsn1' and body['type'] == 'ipv4'
            row = self.make(100 + len(self.calls), body['name'])
            row['kind'] = kind
            return 201, {kind + '_ip': self.show(row)}
        row = self.row(number)
        assert kind == row.get('kind', self.old_kind)
        if method == 'DELETE':
            return self.drop(row)
        if kind == 'primary' and self.status != 'off':
            raise Refuse(422, {'error': {'code': 'server_not_stopped', 'message': ''}})
        if act == 'assign':
            only(body, *(('assignee_type', 'assignee_id') if kind == 'primary' else ('server',)))
        self.move(row, None if act == 'unassign' else body.get('assignee_id') or body.get('server'))
        return self.action()


class FakeHetznerFloating(FakeHetzner):
    slots, old_kind = 20, 'floating'

    @staticmethod
    def client(secret, **options):
        return Hetzner(secret, floating=True, **options)


class FakeHetznerBoth(FakeHetznerFloating):
    """The usual server: it has a primary address and gets a floating one next to it."""

    def __init__(self):
        super().__init__()
        self.ips[7]['kind'] = 'primary'


class FakeDigitalOcean(Fake):
    main, first, slots, slow, client, old_kind = 501, OLD, 1, 2, DigitalOcean, 'reserved'
    words = (('POST', r'reserved_ips$'), ('POST', r'actions$'), ('POST', r'actions$'), ('DELETE', r'_ips/'))

    def show(self, row):
        return dict(ip=row['ip'], droplet=row['server'] and dict(id=row['server']), locked=self.busy(row),
                    region=dict(slug='ams3'))

    def route(self, method, path, query, body):
        if path == '/v2/droplets':
            nets = [dict(ip_address='10.0.0.2', type='private'), dict(ip_address='192.0.2.50', type='public')]
            return 200, dict(droplets=[dict(id=501, name='srv', status='active', region=dict(slug='ams3'),
                                            networks=dict(v4=nets, v6=[]))], links={}, meta=dict(total=1))
        if path == '/v2/reserved_ips' and method == 'GET':
            part, following = self.part((int(query['page']) - 1) * self.page)
            links = dict(pages=dict(next='http://127.0.0.1/ignored')) if following else {}
            return 200, dict(reserved_ips=part, links=links, meta=dict(total=len(self.ips)))
        if path == '/v2/reserved_ips':
            only(body, 'region')
            return 202, dict(reserved_ip=self.show(self.make()))
        row = self.row(path.split('/')[3])
        if method == 'DELETE':
            return self.drop(row)
        only(body, 'type', *(('droplet_id',) if body['type'] == 'assign' else ()))
        self.move(row, body.get('droplet_id'))
        return 201, dict(action=dict(id=1, status='in-progress'))


class FakeVultr(Fake):
    client, old_kind, main_ip = Vultr, 'reserved', '192.0.2.60'
    drops_attached = True           # the real call silently takes the address off a working server
    words = (('POST', r'reserved-ips$'), ('POST', r'attach$'), ('POST', r'detach$'), ('DELETE', r'-ips/'))

    def show(self, row):
        return dict(id=row['id'], region='ams', ip_type='v4', subnet=row['ip'], subnet_size=32, label=row['name'],
                    instance_id=row['server'] or '')

    def route(self, method, path, query, body):
        if path == '/v2/instances':
            return 200, dict(instances=[dict(id='srv', label='srv', region='ams', main_ip=self.main_ip,
                                             power_status='running', status='active')],
                             meta=dict(total=1, links=dict(next='', prev='')))
        if path == '/v2/reserved-ips' and method == 'GET':
            part, following = self.part(int(query.get('cursor') or 0))
            return 200, dict(reserved_ips=part, meta=dict(links=dict(next=str(following or ''), prev='')))
        if path == '/v2/reserved-ips':
            only(body, 'region', 'ip_type', 'label')
            assert body['ip_type'] == 'v4' and body['region'] == 'ams'
            return 201, dict(reserved_ip=self.show(self.make(name=body['label'])))
        row = self.row(path.split('/')[3])
        if method == 'DELETE':
            return self.drop(row)
        attach = path.endswith('/attach')
        only(body, *(('instance_id',) if attach else ()))
        self.move(row, body['instance_id'] if attach else None)
        return 204, None


class FakeScaleway(Fake):
    slots, slow, client, old_kind = 5, 2, Scaleway, 'flexible'
    access = {'X-Auth-Token': TOKEN, 'Authorization': None}
    words = (('POST', r'/ips$'), ('PATCH', r'/ips/'), ('PATCH', r'/ips/'), ('DELETE', r'/ips/'))

    def show(self, row):
        state = 'pending' if self.busy(row) else 'attached' if row['server'] else 'detached'
        return dict(id=row['id'], address=row['ip'], type='routed_ipv4', tags=[row['name']], state=state,
                    server=dict(id=row['server'], name='srv') if row['server'] else None, project='prj')

    def route(self, method, path, query, body):
        path = path.removeprefix('/instance/v1/zones/fr-par-1')
        if path == '/servers':
            nets = [dict(id=row['id'], address=row['ip'], dynamic=False, family='inet')
                    for row in self.ips.values() if row['server']]
            nets.append(dict(id='v6', address='2001:db8::1', dynamic=False, family='inet6'))
            return 200, dict(servers=[dict(id='srv', name='srv', state='running', project='prj', public_ips=nets)])
        if path == '/ips' and method == 'GET':
            six = dict(id='six', type='routed_ipv6', address=None, server=None)
            return 200, dict(ips=[self.show(row) for row in self.ips.values()] + [six])
        if path == '/ips':
            only(body, 'type', 'project', 'tags')
            assert body['type'] == 'routed_ipv4' and body['project'] == 'prj'
            return 201, dict(ip=self.show(self.make(name=body['tags'][0])))
        row = self.row(path.split('/')[2])
        if method == 'DELETE':
            return self.drop(row)
        only(body, 'server')
        self.move(row, body['server'])
        return 200, dict(ip=self.show(row))


class FakeLightsail(Fake):
    slots, old_kind, key, dynamic = 1, 'static', 'aws/SECRET+key', 0
    words = (('POST', 'AllocateStaticIp'), ('POST', 'AttachStaticIp'), ('POST', 'DetachStaticIp'),
             ('POST', 'ReleaseStaticIp'))

    @staticmethod
    def client(_, **options):
        return Lightsail(Secret(FakeLightsail.key, 'AKIDEXAMPLE', 'session/TOKEN='), region='eu-west-1', **options)

    def named(self, headers, path):
        return (headers.get('X-Amz-Target') or '').removeprefix('Lightsail_20161128.')

    def authorize(self, headers, raw):
        """The signature is computed again here from what has really arrived."""
        found = re.fullmatch(r'AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/(\d{8})/eu-west-1/lightsail/aws4_request, '
                             r'SignedHeaders=([a-z0-9;-]+), Signature=([0-9a-f]{64})',
                             headers.get('Authorization') or '')
        if not found:
            raise Refuse(403, {'__type': 'UnrecognizedClientException', 'message': 'key'})
        day, names, signature = found.groups()
        assert {'host', 'x-amz-date', 'x-amz-target', 'x-amz-security-token'} <= set(names.split(';'))
        seen = ''.join(f'{name}:{headers[name]}\n' for name in names.split(';'))
        request = f'POST\n/\n\n{seen}\n{names}\n{hashlib.sha256(raw).hexdigest()}'
        text = f"AWS4-HMAC-SHA256\n{headers['X-Amz-Date']}\n{day}/eu-west-1/lightsail/aws4_request\n" \
            + hashlib.sha256(request.encode()).hexdigest()
        key = b'AWS4' + self.key.encode()
        for part in (day, 'eu-west-1', 'lightsail', 'aws4_request', text):
            key = hmac.new(key, part.encode(), hashlib.sha256).digest()
        if key.hex() != signature:
            raise Refuse(403, {'__type': 'com.amazon.coral.service#InvalidSignatureException', 'message': 'no'})

    def on_server(self):
        return super().on_server() or {f'192.0.2.{100 + self.dynamic}'}

    def show(self, row):
        return dict(name=row['id'], ipAddress=row['ip'], isAttached=bool(row['server']),
                    **({'attachedTo': row['server']} if row['server'] else {}))

    def changes(self):
        return [(method, path) for method, path, _ in self.calls if not path.startswith('Get')]

    def route(self, method, path, query, body):
        done = 200, dict(operations=[dict(id='op', status='Succeeded', isTerminal=True)])
        if path == 'GetInstances':
            state = dict(state=dict(name='running'), isStaticIp=bool(super().on_server()))
            return 200, dict(instances=[dict(state, name='srv', publicIpAddress=min(self.on_server()))])
        if path == 'GetStaticIps':
            part, following = self.part(int(body.get('pageToken') or 0))
            return 200, dict(staticIps=part, **({'nextPageToken': str(following)} if following else {}))
        if path == 'AllocateStaticIp':
            self.make(body['staticIpName'])
            return done
        row = self.row(body['staticIpName'])
        if path == 'GetStaticIp':
            return 200, dict(staticIp=self.show(row))
        if path == 'ReleaseStaticIp':
            self.drop(row)
        else:
            only(body, 'staticIpName', *(('instanceName',) if path == 'AttachStaticIp' else ()))
            self.move(row, body.get('instanceName'))
            self.dynamic += path == 'DetachStaticIp'
        return done


FAKES = (FakeHetzner, FakeHetznerFloating, FakeDigitalOcean, FakeVultr, FakeScaleway, FakeLightsail)


class Cloud(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        asyncio.get_running_loop().set_debug(False)     # the debug mode only makes the requests slower

    async def account(self, kind=FakeVultr, **options):
        fake, self.at = kind(), kind.__name__
        await fake.start()
        self.addAsyncCleanup(fake.close)
        options = dict(dict(base=fake.base, timeout=5, poll=0.002, patience=1.0), **options)
        cloud = kind.client(TOKEN, **options)
        cloud.grace = 0.05
        self.addAsyncCleanup(cloud.close)
        return fake, cloud

    async def each(self, *kinds):
        """A fresh account of every provider."""
        for kind in kinds or FAKES:
            yield kind, *await self.account(kind)

    def _formatMessage(self, msg, standard):
        return f'{self.at}: ' + super()._formatMessage(msg, standard)

    def undone(self, fake, result, code):
        """The server is on the old address again and nothing new is left to pay for."""
        self.assertEqual((result.ok, result.code, result.active, result.restored, result.leftovers),
                         (False, code, OLD, True, ()))
        self.assertEqual((fake.exist(), fake.on_server()), ({OLD},) * 2)

    def left(self, result, *rows):
        self.assertEqual([(row.ip, row.reason) for row in result.leftovers], list(rows))

    def probe(self, fake, blocked=()):
        """Answers like a client in the restricted network and remembers what it has seen."""
        self.probed = []

        async def check(address):
            self.probed.append((address, address in fake.on_server(), OLD in fake.exist()))
            return address in fake.on_server() and address not in blocked
        return check

    async def rotate(self, fake, cloud, blocked=(), **options):
        options = dict(dict(confirm=lambda _: True, probe=self.probe(fake, blocked), guard=Guard(per_day=9),
                            settle=0), **options)
        address = options.pop('address', OLD)
        return await rotate(await plan(cloud, 'srv', address=address), **options)

    async def refused(self, code, work):
        with self.assertRaises(UnblockError) as caught:
            await work
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn('SECRET', repr(caught.exception) + str(caught.exception.detail))
        return caught.exception


class Providers(Cloud):
    async def test_every_provider_goes_through_the_whole_life_of_an_address(self):
        async for kind, fake, cloud in self.each():
            fake.page, server = 1, await cloud.server('srv')
            old = await cloud.current(server, OLD)
            self.assertEqual((old.ip, old.kind, old.server, old.managed), (OLD, kind.old_kind, server.id, True))
            await self.refused('address_attached', cloud.release(old))
            self.assertIn(OLD, fake.exist())
            new = await cloud.allocate(server)
            self.assertEqual((new.ip, new.server), (NEW, None))
            await cloud.stop(server)
            await cloud.detach(old)
            await cloud.attach(server, new)
            # Done means that the provider has finished too, not only accepted the request.
            self.assertFalse([row for row in fake.ips.values() if row['slow']])
            await cloud.start(server)
            self.assertIn(new.ip, fake.on_server())
            self.assertNotIn(OLD, fake.on_server())
            await cloud.release(old)
            self.assertEqual(fake.exist(), {new.ip})
            await cloud.release(old)            # already gone is not an error

    async def test_prices_come_from_the_api_or_name_the_documentation(self):
        prices = {}
        async for kind, fake, cloud in self.each():
            price = await cloud.price(await cloud.server('srv'))
            prices[kind] = price and (price.amount, price.source)
        self.assertEqual(prices, {FakeHetzner: ('0.5950', 'api'), FakeHetznerFloating: ('0.5950', 'api'),
                                  FakeDigitalOcean: ('5.00', 'docs'), FakeVultr: ('3.00', 'docs'),
                                  FakeLightsail: ('0.005', 'docs'), FakeScaleway: None})

    async def test_wrong_token_is_one_closed_code_without_the_token(self):
        async for kind, fake, cloud in self.each():
            cloud._secret = Secret('wrong-SECRET', 'AKIDEXAMPLE', 'session/TOKEN=')
            await self.refused('cloud_auth', plan(cloud, 'srv'))
            self.assertEqual(len(fake.calls), 1)        # a wrong token is not tried again
            self.assertNotIn('SECRET', repr(cloud) + repr(cloud._secret))

    async def test_rate_limit_is_waited_out_and_then_given_up(self):
        fake, cloud = await self.account(FakeHetzner)
        fake.fail('GET', '/servers$', 429, 3)
        cloud.poll = 30                 # the answer asks for less, and it knows better
        self.assertEqual((await asyncio.wait_for(cloud.server('srv'), 10)).id, '42')
        self.assertEqual(len(fake.calls), 4)
        cloud.poll = 0.002
        fake.fail('GET', '/servers$', 429, 99)
        await self.refused('cloud_rate_limited', cloud.server('srv'))
        self.assertEqual(len(fake.calls), 4 + cloud.tries)

    async def test_provider_codes_and_statuses(self):
        fake, cloud = await self.account(FakeHetzner)
        for status, body, code in ((403, {'error': {'code': 'resource_limit_exceeded'}}, 'cloud_quota'),
                                   (400, {'__type': 'a.b#ThrottlingException'}, 'cloud_rate_limited'),
                                   (409, {'error': {'code': 'uniqueness_error'}}, 'cloud_rejected'),
                                   (423, {'error': {'code': 'protected'}}, 'cloud_protected'),
                                   (403, {'type': 'quotas_exceeded'}, 'cloud_quota'),
                                   (302, {}, 'cloud_bad_response'), (500, {}, 'cloud_unavailable'),
                                   (422, {'id': 'unprocessable_entity'}, 'cloud_rejected'),
                                   (422, {'error': 'free text ' + TOKEN}, 'cloud_rejected')):
            answer = cloud_providers.httpx.Response(status, json=body)
            self.assertEqual(cloud._read(answer)[0], code, (status, body))
            self.assertNotIn(TOKEN, str(cloud._read(answer)[1]))
        self.assertEqual(cloud._read(cloud_providers.httpx.Response(200, text='<html>'))[0], 'cloud_bad_response')

    async def test_a_dripping_or_endless_answer_is_cut_off(self):
        self.at, ended, left = 'raw', [], []

        async def drip(reader, writer):
            part, until = size, time.monotonic() + 3
            try:
                await reader.readuntil(b'\r\n\r\n')
                writer.write(b'HTTP/1.1 200 X\r\nContent-Length: 999999999\r\n\r\n')
                # By the clock and not by a count: a short sleep may take no time at all on Windows.
                while time.monotonic() < until:
                    writer.write(b' ' * part)
                    await writer.drain()
                    await asyncio.sleep(0.01)
                ended.append(part)
            except OSError:
                left.append(part)
            finally:
                writer.close()
        server = await asyncio.start_server(drip, '127.0.0.1', 0)
        self.addAsyncCleanup(server.wait_closed)
        self.addCleanup(server.close)
        for size, timeout, code in ((1, 0.1, 'cloud_timeout'), (9000, 5, 'cloud_bad_response')):
            async with Vultr(TOKEN, base='http://127.0.0.1:%d' % server.sockets[0].getsockname()[1],
                             timeout=timeout, tries=1) as cloud:
                with patch.object(cloud_providers, 'MAX_ANSWER', 50000):
                    await self.refused(code, cloud.servers())
        async with asyncio.timeout(4):
            while len(left) + len(ended) < 2:
                await asyncio.sleep(0.01)
        self.assertEqual((ended, sorted(left)), ([], [1, 9000]))

    async def test_token_goes_to_the_api_host_only(self):
        fake, cloud = await self.account(FakeScaleway)
        other, _ = await self.account(FakeScaleway)
        answer = fake.answer

        async def moved(method, target, headers, raw):
            await answer(method, target, headers, raw)
            return 307, {}, {'Location': other.base + target}
        fake.answer, cloud.tries = moved, 1
        await self.refused('cloud_bad_response', cloud.servers())
        self.assertEqual((len(fake.calls), other.calls), (1, []))
        # A proxy is used when it is given, and never taken from the environment.
        fake.answer = answer
        with patch.dict(os.environ, dict.fromkeys(('HTTP_PROXY', 'ALL_PROXY', 'http_proxy', 'all_proxy'), other.base)):
            async with Scaleway(TOKEN, base=fake.base) as direct:
                self.assertEqual((await direct.server('srv')).id, 'srv')
            self.assertEqual(other.calls, [])
            async with Scaleway(TOKEN, base='http://127.0.0.1:1', proxy=other.base) as tunnelled:
                self.assertEqual((await tunnelled.server('srv')).id, 'srv')
        self.assertEqual(len(other.calls), 1)

    @unittest.skipUnless(shutil.which('openssl'), 'openssl makes the certificate')
    async def test_a_server_with_a_strange_certificate_never_sees_the_token(self):
        self.at, seen = 'tls', []

        async def serve(reader, writer):
            seen.append(await reader.read(100))
            writer.close()
        with tempfile.TemporaryDirectory() as folder:
            key, cert = f'{folder}/key.pem', f'{folder}/cert.pem'
            await asyncio.to_thread(subprocess.run, [
                'openssl', 'req', '-x509', '-newkey', 'ec', '-pkeyopt', 'ec_paramgen_curve:prime256v1', '-nodes',
                '-keyout', key, '-out', cert, '-subj', '/CN=localhost'],
                check=True, capture_output=True)
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
        server = await asyncio.start_server(serve, '127.0.0.1', 0, ssl=context)
        self.addCleanup(server.close)
        async with Vultr(TOKEN, base='https://localhost:%d' % server.sockets[0].getsockname()[1], tries=1) as cloud:
            await self.refused('cloud_unreachable', cloud.servers())
        self.assertEqual(seen, [])

    async def test_digitalocean_address_without_its_owner_field_is_not_taken_for_a_free_one(self):
        fake, cloud = await self.account(FakeDigitalOcean)
        old, show = await cloud.current('srv', OLD), fake.show
        fake.show = lambda row: {key: value for key, value in show(row).items() if key != 'droplet'}
        await self.refused('cloud_bad_response', cloud.release(old))
        self.assertEqual(fake.changes(), [])

    async def test_scaleway_address_of_ipam_is_seen_and_left_alone(self):
        fake, cloud = await self.account(FakeScaleway)
        route = fake.route

        def hidden(method, path, query, body):
            status, data = route(method, path, query, body)
            if method == 'GET' and path.endswith('/ips'):
                data['ips'] = [row for row in data['ips'] if row['id'] != 'first']
            return status, data
        fake.route = hidden
        wanted = await plan(cloud, 'srv')
        self.assertEqual((wanted.old.ip, wanted.public()['detaches'], wanted.public()['deletes']), (OLD, [], []))
        self.assertIn('address_may_need_os_setup', wanted.notes)
        result = await self.rotate(fake, cloud)
        self.assertEqual((result.ok, result.active, fake.on_server()), (True, NEW, {OLD, NEW}))
        self.left(result, (OLD, 'protected'))

    async def test_strange_answer_and_unreachable_api(self):
        fake, cloud = await self.account()
        fake.main_ip = 'not an address ' + TOKEN
        await self.refused('cloud_bad_response', cloud.servers())
        cloud.tries, cloud.base = 2, 'http://127.0.0.1:1'
        await self.refused('cloud_unreachable', cloud.servers())

    async def test_lost_answers_are_settled_by_reading(self):
        labelled, two = [kind for kind in FAKES if kind is not FakeDigitalOcean], (FakeHetzner, FakeVultr)
        for number, what, kinds in ((0, 'lost_after', labelled), (1, 'lost_after', FAKES), (3, 'lost_after', FAKES),
                                    (1, 'lost_before', two), (3, 'lost_before', two)):
            async for kind, fake, cloud in self.each(*kinds):
                fake.fail(*kind.words[number], what)
                result = await self.rotate(fake, cloud)
                self.assertEqual((result.ok, fake.exist(), result.leftovers), (True, {NEW}, ()), (number, what))

    async def test_a_hanging_api_runs_into_the_timeout_and_the_work_goes_on(self):
        fake, cloud = await self.account(FakeVultr, timeout=0.15)
        fake.fail('POST', '/detach$', 'hang')
        fake.fail('GET', '/v2/instances$', 'hang')
        result = await self.rotate(fake, cloud)
        self.assertEqual((result.ok, result.leftovers, fake.exist()), (True, (), {NEW}))

    async def test_unknown_creation_is_reported_and_neither_repeated_nor_deleted(self):
        fake, cloud = await self.account(FakeDigitalOcean)
        fake.fail('POST', 'reserved_ips$', 'lost_after')
        result = await self.rotate(fake, cloud)
        self.assertEqual((result.ok, result.code, result.active), (False, 'allocation_unknown', OLD))
        self.left(result, (NEW, 'maybe_created'))
        self.assertEqual((fake.exist(), len(fake.changes())), ({OLD, NEW}, 1))
        fake, cloud = await self.account()
        fake.fail('POST', 'reserved-ips$', 500)
        self.undone(fake, await self.rotate(fake, cloud), 'allocation_unknown')
        self.assertEqual(len(fake.changes()), 1)

    async def test_hetzner_cuts_the_power_when_the_system_ignores_a_shutdown(self):
        fake, cloud = await self.account(FakeHetzner)
        fake.obeys_shutdown = False
        self.assertTrue((await self.rotate(fake, cloud)).ok)
        words = [path.rpartition('/')[2] for _, path in fake.changes()]
        self.assertEqual(words[1:7], ['shutdown', 'poweroff', 'unassign', 'assign', 'poweron', '7'])

    async def test_lightsail_address_is_found_when_reading_it_back_fails(self):
        fake, cloud = await self.account(FakeLightsail)
        fake.fail('POST', 'GetStaticIp$', 400)
        new = await cloud.allocate(await cloud.server('srv'))
        self.assertEqual((new.ip, len(fake.changes())), (NEW, 1))

    def test_signature_matches_the_published_examples(self):
        # From the AWS Signature Version 4 test suite: get-vanilla, post-x-www-form-urlencoded, post-sts-header-after.
        secret = Secret('wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY', 'AKIDEXAMPLE')
        shared = dict(host='example.amazonaws.com', region='us-east-1', service='service',
                      when=datetime(2015, 8, 30, 12, 36, tzinfo=timezone.utc))
        for method, headers, body, expected in (
                ('GET', {}, b'', '5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31'),
                ('POST', {}, b'', '5da7c1a2acd57cee7505fc6676e4e544621c30862966e37dddb68e92efbe5d6b'),
                ('POST', {'Content-Type': 'application/x-www-form-urlencoded'}, b'Param1=value1',
                 'ff11897932ad3f4e8b18135d722051e5ac45fc38421b1da7b9d196a0fe09473a')):
            made = sigv4(secret, method=method, headers=headers, body=body, **shared)
            self.assertTrue(made['Authorization'].endswith(expected), made)

    def test_unsafe_options_are_refused(self):
        for make, code in ((lambda: Vultr(TOKEN, base='http://api.example.com'), 'insecure_api_address'),
                           (lambda: Vultr('two words'), 'invalid_token'), (lambda: Vultr('a\nb'), 'invalid_token'),
                           (lambda: Lightsail(Secret('a', 'b'), region='x.example.com/'), 'invalid_region'),
                           (lambda: Lightsail('only-one-part'), 'invalid_token'),
                           (lambda: Scaleway(TOKEN, zone='../v1'), 'invalid_zone'),
                           (lambda: Vultr(TOKEN, proxy='ftp://user:SECRET@127.0.0.1:1'), 'invalid_proxy'),
                           (lambda: Vultr(TOKEN, proxy='http://user:SECRET@127.0.0.1:x'), 'invalid_proxy')):
            with self.assertRaises(UnblockError) as caught:
                make()
            self.assertEqual(caught.exception.code, code)
            self.assertNotIn('SECRET', repr(caught.exception))


class Rotation(Cloud):
    async def test_new_address_is_proven_before_the_old_one_is_deleted(self):
        async for kind, fake, cloud in self.each():
            result = await self.rotate(fake, cloud)
            self.assertEqual((result.ok, result.code, result.active, result.restored, result.leftovers),
                             (True, None, NEW, None, ()))
            self.assertEqual((fake.exist(), fake.on_server()), ({NEW},) * 2)
            # At the time of every question the address was on the server and the old one still existed.
            self.assertEqual(set(self.probed), {(NEW, True, True)})
            self.assertNotIn('SECRET', json.dumps(result.public()) + repr(result))
            # With room for both the old one leaves later and the new one is asked again.
            self.assertEqual([row['step'] for row in result.steps if row['step'] not in ('stop', 'start')],
                             ['allocate', 'detach', 'attach', 'probe', 'release'] if kind.slots == 1 else
                             ['allocate', 'attach', 'probe', 'detach', 'probe', 'release'])

    async def test_blocked_addresses_are_held_until_the_next_one_is_made(self):
        async for kind, fake, cloud in self.each(FakeHetzner, FakeDigitalOcean, FakeVultr):
            result = await self.rotate(fake, cloud, blocked={NEW, NEXT})
            self.assertEqual((result.ok, result.active, result.tried), (True, THIRD, (NEW, NEXT, THIRD)))
            self.assertEqual(fake.exist(), {THIRD})
            steps = [(row['step'], row['address']) for row in result.steps]
            self.assertLess(steps.index(('allocate', NEXT)), steps.index(('release', NEW)))

    async def test_old_address_returns_when_every_new_one_is_blocked(self):
        async for kind, fake, cloud in self.each():
            result = await self.rotate(fake, cloud, max_tries=1, blocked={NEW})
            self.undone(fake, result, 'no_reachable_address')

    async def test_a_failure_at_any_step_brings_the_old_address_back(self):
        for number in range(3):
            async for kind, fake, cloud in self.each():
                fake.fail(*kind.words[number], 403)
                result = await self.rotate(fake, cloud)
                if number == 2 and kind in (FakeHetznerFloating, FakeVultr):
                    # The new address works by then, so it stays and the old one is only reported.
                    self.assertEqual((result.ok, result.active, fake.on_server()), (True, NEW, {OLD, NEW}))
                    self.left(result, (OLD, 'not_released'))
                else:
                    self.undone(fake, result, 'cloud_forbidden')

    async def test_floating_address_joins_a_primary_one_without_a_power_off(self):
        fake, cloud = await self.account(FakeHetznerBoth)
        wanted = await plan(cloud, 'srv')
        self.assertEqual((wanted.old.kind, wanted.scheme.kind), ('primary', 'floating'))
        self.assertEqual((wanted.public()['detaches'], wanted.public()['deletes']), ([], []))
        self.assertEqual(wanted.notes, ('address_needs_os_setup', 'old_address_stays'))
        result = await self.rotate(fake, cloud)
        self.assertEqual((result.ok, result.active, fake.on_server()), (True, NEW, {OLD, NEW}))
        self.left(result, (OLD, 'kept'))
        self.assertEqual([path.rpartition('/')[2] for _, path in fake.changes()], ['floating_ips', 'assign'])

    async def test_server_keeps_a_new_address_when_the_old_one_is_gone(self):
        def deleted(fake):
            fake.ips.pop(fake.first, None)

        def taken(fake):
            fake.ips[fake.first]['server'] = 999
        for lose, kinds in ((deleted, (FakeHetzner, FakeLightsail)), (taken, (FakeHetzner, FakeDigitalOcean))):
            async for kind, fake, cloud in self.each(*kinds):
                guard = Guard(per_day=9)
                result = await self.rotate(fake, cloud, probe=lambda _: lose(fake), max_tries=1, guard=guard)
                self.assertEqual((result.ok, result.code, result.active, result.restored, result.leftovers),
                                 (False, 'probe_inconclusive', NEW, False, ()))
                self.assertEqual((fake.on_server(), guard.unfinished()), ({NEW}, []))

    async def test_old_address_that_cannot_be_deleted_is_named_with_its_price(self):
        async for kind, fake, cloud in self.each():
            fake.fail(*kind.words[3], 403, 9)
            result = await self.rotate(fake, cloud)
            self.assertEqual((result.ok, result.active), (True, NEW))
            self.left(result, (OLD, 'not_released'))
            self.assertEqual(bool(result.public()['leftovers'][0]['price']), kind is not FakeScaleway)

    async def test_new_address_that_dies_after_the_switch_is_undone(self):
        fake, cloud = await self.account()
        # It works only while the old address is still there.
        result = await self.rotate(fake, cloud, probe=lambda _: OLD in fake.on_server())
        self.undone(fake, result, 'address_lost_after_switch')

    async def test_kept_and_protected_old_addresses(self):
        fake, cloud = await self.account(FakeDigitalOcean)
        self.left(await self.rotate(fake, cloud, keep_old=True), (OLD, 'kept'))
        self.assertEqual(fake.exist(), {OLD, NEW})
        fake, cloud = await self.account(FakeHetznerFloating)
        fake.ips[7]['protected'] = True
        wanted = (await plan(cloud, 'srv')).public()
        self.assertEqual((wanted['deletes'], wanted['detaches']), ([], []))
        self.left(await self.rotate(fake, cloud), (OLD, 'protected'))

    async def test_probe_that_cannot_tell_stops_paying_for_more_addresses(self):
        def offline(address):
            raise OSError('no route ' + TOKEN)
        for probe in (offline, lambda address: None):
            fake, cloud = await self.account(FakeScaleway)
            result = await self.rotate(fake, cloud, probe=probe)
            self.undone(fake, result, 'probe_inconclusive')
            self.assertEqual(result.tried, (NEW,))
            self.assertNotIn(TOKEN, repr(result))

    async def test_probe_is_repeated_while_the_server_starts_and_a_hanging_one_counts_as_no(self):
        fake, cloud = await self.account()
        answers = iter([False, None, True, True])
        result = await self.rotate(fake, cloud, probe=lambda _: next(answers), settle=5)
        self.assertTrue(result.ok)

        async def hang(address):
            await asyncio.sleep(60)
        result = await self.rotate(fake, cloud, address=NEW, probe=hang, max_tries=1, probe_timeout=0.05)
        self.assertEqual((result.code, result.active), ('no_reachable_address', NEW))

    async def test_configure_runs_before_the_probe_and_precheck_before_the_switch(self):
        fake, cloud = await self.account()
        seen = []
        result = await self.rotate(fake, cloud, precheck=lambda ip: ip != NEW,
                                   configure=lambda ip: seen.append((ip, ip in fake.on_server(), bool(self.probed))))
        self.assertEqual((result.ok, result.active, seen), (True, NEXT, [(NEXT, True, False)]))
        self.assertEqual(fake.exist(), {NEXT})
        self.assertEqual([path for _, path in fake.changes()].count('/v2/reserved-ips/first/detach'), 1)

        def broken(ip):
            raise RuntimeError(TOKEN)
        result = await self.rotate(fake, cloud, address=NEXT, configure=broken)
        self.assertEqual((result.code, result.active, result.leftovers), ('configure_failed', NEXT, ()))

    async def test_own_address_of_a_server_is_only_joined_never_removed(self):
        fake, cloud = await self.account(FakeDigitalOcean)
        await self.refused('address_slot_taken', plan(cloud, 'srv', address='192.0.2.50'))
        fake.ips.clear()
        wanted = await plan(cloud, 'srv')
        self.assertEqual((wanted.old.kind, wanted.public()['deletes'], wanted.public()['detaches']), ('fixed', [], []))
        self.assertIn('old_address_belongs_to_server', wanted.notes)
        result = await self.rotate(fake, cloud, address=None)
        self.assertEqual((result.ok, result.active, result.leftovers), (True, NEW, ()))
        fake, cloud = await self.account()
        fake.main_ip = OLD              # a reserved address can be the main one of an instance
        wanted = await plan(cloud, 'srv')
        self.assertEqual((wanted.old.kind, wanted.public()['deletes']), ('fixed', []))

    async def test_changing_address_of_lightsail_cannot_return_and_the_result_says_so(self):
        fake, cloud = await self.account(FakeLightsail)
        fake.ips.clear()
        self.assertIn('old_address_cannot_return', (await plan(cloud, 'srv')).notes)
        result = await self.rotate(fake, cloud, address=None, max_tries=1, blocked={NEW})
        self.assertEqual((result.old, result.active, fake.exist()), ('192.0.2.100', '192.0.2.101', set()))
        self.assertIsNone(result.restored)

    async def test_unrestored_server_blocks_the_next_rotation_until_it_is_recovered(self):
        with tempfile.TemporaryDirectory() as folder:
            guard = Guard(Path(folder) / 'rotations.json', per_day=9)
            fake, cloud = await self.account(FakeDigitalOcean)
            fake.fail('POST', r'/actions$', 403, 0)

            def probe(address):
                fake.faults[0][3] = 99          # from now on the account may not move addresses
                return False
            result = await self.rotate(fake, cloud, probe=probe, guard=guard, max_tries=1)
            self.assertEqual((result.ok, result.restored, result.active), (False, False, NEW))
            self.left(result, (NEW, 'not_released'))
            await self.refused('rotation_unfinished', self.rotate(fake, cloud, guard=guard, address=NEW))
            fake.faults.clear()
            again = Guard(guard.path, per_day=9)        # as after a restart
            [fixed] = await recover(cloud, again)
            self.undone(fake, fixed, 'interrupted')
            self.assertEqual((again.unfinished(), await recover(cloud, again)), ([], []))

    async def test_server_is_switched_on_again_even_when_the_old_address_cannot_return(self):
        fake, cloud = await self.account(FakeHetzner)

        def probe(address):
            fake.fail('POST', '/primary_ips/7/actions/assign', 403, 99)
            return False
        result = await self.rotate(fake, cloud, probe=probe, max_tries=1)
        self.assertEqual((result.ok, result.restored, fake.status), (False, False, 'running'))
        # Better the new address than none at all.
        self.assertEqual((result.active, fake.on_server()), (NEW, {NEW}))
        self.left(result, (NEW, 'not_released'))

    async def test_recovery_follows_the_way_the_rotation_was_begun(self):
        fake, cloud = await self.account(FakeHetzner)
        guard = Guard(per_day=9)
        fake.fail('POST', '/primary_ips/7/actions/assign', 403, 99)
        self.assertFalse((await self.rotate(fake, cloud, guard=guard, blocked={NEW}, max_tries=1)).restored)
        fake.faults.clear()
        cloud.floating = True           # another choice in the settings since then
        [result] = await recover(cloud, guard)
        self.undone(fake, result, 'interrupted')

    async def test_deleted_server_does_not_stand_in_the_way_of_the_others(self):
        with tempfile.TemporaryDirectory() as folder:
            guard = Guard(Path(folder) / 'rotations.json', per_day=9)
            fake, cloud = await self.account(FakeScaleway)
            fake.make('r-1', 'pwb-1')
            spare = dict(self.record('scaleway')['old'], id='r-1', ip=NEW, kind='flexible', server=None)
            for number, changed in (('gone', dict(server='deleted', created=[spare])), ('here', {}),
                                    ('zone', dict(place='nl-ams-1'))):
                guard.save(dict(self.record('scaleway', place='fr-par-1'), id=number, **changed))
            lost, fixed = await recover(cloud, guard)
            self.assertEqual((lost.code, lost.active, lost.restored), ('server_not_found', None, False))
            self.left(lost, (NEW, 'not_released'))
            self.assertEqual((fixed.code, fixed.restored), ('interrupted', True))
            self.assertEqual([row['id'] for row in guard.unfinished()], ['gone', 'zone'])
            guard.forget('gone')
            self.assertEqual([row['id'] for row in guard.unfinished()], ['zone'])
            self.assertEqual(fake.changes(), [])
            # The same name in another zone or region is another server.
            self.assertTrue((await self.rotate(fake, cloud, guard=guard)).ok)

    @staticmethod
    def record(provider, **changed):
        old = dict(id='first', ip=OLD, kind='reserved', server='srv', name='first', protected=False, busy=False)
        return dict(dict(id='1', at=Guard().now(), provider=provider, place='', server='srv', old=old, price=None,
                         scheme=dict(kind=old['kind'], swap=False), keep_old=False, known=[], created=[], steps=[],
                         good=False, done=False), **changed)

    async def test_crash_after_success_keeps_the_new_address(self):
        fake, cloud = await self.account()
        fake.ips['r-9'] = dict(id='r-9', ip='203.0.113.99', server=None, name='pwb-forgotten', slow=0)
        guard = Guard(per_day=9)
        price = dict(amount='3.00', currency='USD', per='month')
        guard.save(self.record('vultr', good=True, active='203.0.113.5', price=price))
        [result] = await recover(cloud, guard)
        self.assertEqual((result.ok, result.active, result.leftovers[0].price.amount), (True, '203.0.113.5', '3.00'))
        self.left(result, (OLD, 'not_released'))
        guard.save(self.record('vultr', id='2'))
        [result] = await recover(cloud, guard)
        self.left(result, ('203.0.113.99', 'maybe_created'))
        self.assertEqual(fake.changes(), [])

    async def test_crash_at_any_moment_leaves_an_address_and_a_full_account_of_the_rest(self):
        class Crash(BaseException):
            """Like a kill: nothing in the module may catch it."""
        for kind in (FakeDigitalOcean, FakeVultr):
            for number in range(len(kind.words)):
                fake, cloud = await self.account(kind)
                fake.ips[fake.first]['name'] = 'pwb-earlier'        # the blocked one came from a rotation too
                fake.ips['mine'] = dict(id='mine', ip='192.0.2.77', server=None, name='', slow=0)
                call, sent = cloud._call, []

                async def crashing(method, *values, **named):
                    answer = await call(method, *values, **named)
                    sent.extend([method] if method != 'GET' else [])
                    if len(sent) == number + 1:
                        raise Crash
                    return answer
                guard, cloud._call = Guard(per_day=9), crashing
                with self.assertRaises(Crash):
                    await self.rotate(fake, cloud, guard=guard)
                cloud._call = call
                [result] = await recover(cloud, guard)
                self.assertEqual(guard.unfinished(), [])
                self.assertEqual(fake.on_server(), {result.active}, number)
                self.assertEqual(fake.exist() - {result.active, '192.0.2.77'},
                                 {row.ip for row in result.leftovers}, number)
                self.assertEqual(result.active, NEW if number == 3 else OLD)

    async def test_cancel_during_the_check_restores_the_server(self):
        async for kind, fake, cloud in self.each(FakeHetzner, FakeVultr):
            started, guard, steps = asyncio.Event(), Guard(per_day=9), []

            async def probe(address):
                started.set()
                await asyncio.sleep(60)
            task = asyncio.create_task(self.rotate(fake, cloud, probe=probe, guard=guard, on_step=steps.append))
            await asyncio.wait_for(started.wait(), 5)
            task.cancel()
            await asyncio.sleep(0.01)
            task.cancel()               # an impatient second press must not break the return
            with self.assertRaises(asyncio.CancelledError):
                await task
            self.assertEqual((fake.exist(), fake.on_server()), ({OLD},) * 2)
            self.assertEqual((guard.unfinished(), guard.rows()[0]['code']), ([], 'cancelled'))
            self.assertEqual(steps, guard.rows()[0]['steps'])

    async def test_cancel_while_an_address_is_being_created_does_not_lose_it(self):
        fake, cloud = await self.account(FakeScaleway)
        send, started = cloud._allocate, asyncio.Event()

        async def slow(*values):
            started.set()
            return await send(*values)
        cloud._allocate = slow
        task = asyncio.create_task(self.rotate(fake, cloud))
        await asyncio.wait_for(started.wait(), 5)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual((fake.count, fake.exist(), fake.on_server()), (1, {OLD}, {OLD}))

    async def test_cancel_in_the_moment_a_change_ends_is_not_swallowed(self):
        gate = asyncio.Event()
        task = asyncio.create_task(cloud_ip._whole(gate.wait()))
        await asyncio.sleep(0.01)
        gate.set()
        await asyncio.sleep(0)          # the change is done, its caller has not seen that yet
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task


class Safety(Cloud):
    async def test_nothing_changes_without_a_clear_yes(self):
        fake, cloud = await self.account()
        guard = Guard()
        for confirm, code in ((None, 'confirmation_required'), (lambda _: False, 'rotation_declined'),
                              (lambda _: 'later', 'rotation_declined')):
            await self.refused(code, self.rotate(fake, cloud, confirm=confirm, guard=guard))
        for tries in (0, 6, True, 2.0):
            await self.refused('invalid_limit', self.rotate(fake, cloud, max_tries=tries))
        self.assertEqual((fake.changes(), guard.left()), ([], 3))

    async def test_confirmation_shows_what_will_be_made_and_deleted(self):
        fake, cloud = await self.account(FakeHetzner)
        shown = []
        await self.rotate(fake, cloud, confirm=lambda row: shown.append((row.public(), fake.changes())) or True,
                          max_tries=2)
        [(data, changed)] = shown
        self.assertEqual((data['creates'], data['detaches'], data['deletes'], changed),
                         (dict(kind='primary', at_most=2, keeps=1), [OLD], [OLD], []))
        self.assertEqual((data['price']['amount'], data['price']['currency']), ('0.5950', 'EUR'))
        self.assertEqual(data['notes'], ['server_restarts', 'connections_drop'])
        self.assertNotIn('SECRET', json.dumps(data))

    async def test_several_addresses_need_a_choice(self):
        fake, cloud = await self.account()
        error = await self.refused('address_ambiguous', plan(cloud, 'srv'))
        self.assertEqual(set(error.detail), {OLD, '192.0.2.60'})
        await self.refused('address_not_found', plan(cloud, 'srv', address='203.0.113.200'))
        await self.refused('server_not_found', plan(cloud, 'other'))
        fake, cloud = await self.account(FakeHetzner)
        fake.status = 'off'
        await self.refused('server_not_running', plan(cloud, 'srv'))

    async def test_changed_account_makes_the_plan_outdated(self):
        fake, cloud = await self.account()
        wanted = await plan(cloud, 'srv', address=OLD)
        fake.ips['first']['server'] = 'somebody-else'
        guard = Guard()
        await self.refused('plan_outdated', rotate(wanted, confirm=lambda _: True, probe=lambda _: True, guard=guard))
        self.assertEqual((fake.changes(), guard.left()), ([], 3))

    async def test_old_address_taken_by_another_server_is_not_deleted(self):
        fake, cloud = await self.account(FakeDigitalOcean)
        result = await self.rotate(fake, cloud, probe=lambda _: fake.ips[OLD].update(server=999) or True)
        self.assertTrue(result.ok)
        self.left(result, (OLD, 'not_released'))
        self.assertIn(OLD, fake.exist())

    async def test_daily_limit_counts_failures_and_moves_with_the_clock(self):
        clock = [1_800_000_000.0]
        guard = Guard(per_day=2, now=lambda: clock[0])
        fake, cloud = await self.account(FakeScaleway)
        self.assertFalse((await self.rotate(fake, cloud, guard=guard, max_tries=1, blocked={NEW})).ok)
        self.assertTrue((await self.rotate(fake, cloud, guard=guard)).ok)
        asked = []
        await self.refused('daily_limit_reached', self.rotate(fake, cloud, address=NEXT, guard=guard,
                                                              confirm=asked.append))
        self.assertEqual(asked, [])
        clock[0] += 24 * 3600
        self.assertTrue((await self.rotate(fake, cloud, address=NEXT, guard=guard)).ok)

    async def test_automatic_mode_needs_its_own_limit_and_the_default_one_always_applies(self):
        with self.assertRaises(UnblockError) as caught:
            Guard(auto=True)
        self.assertEqual(caught.exception.code, 'daily_limit_required')
        for session, guard, confirm, allowed in ((Guard(), None, lambda _: True, 3),
                                                 (None, Guard(auto=True, per_day=1), None, 1)):
            fake, cloud = await self.account(FakeScaleway)
            address = OLD
            with patch.object(cloud_ip, 'SESSION', session):
                for _ in range(allowed):
                    address = (await self.rotate(fake, cloud, address=address, guard=guard, confirm=confirm)).active
                await self.refused('daily_limit_reached', self.rotate(fake, cloud, address=address, guard=guard,
                                                                      confirm=confirm))

    async def test_record_survives_a_restart_without_the_token(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'state' / 'rotations.json'
            fake, cloud = await self.account()
            release, seen = cloud._release, []

            async def deleting(address):
                [row] = json.loads(path.read_text())['rotations']
                seen.append((address.ip, row['good'], row['active'], row['done']))
                await release(address)
            cloud._release = deleting
            self.assertTrue((await self.rotate(fake, cloud, guard=Guard(path, per_day=1))).ok)
            # A crash from here on must not lead back to an address that no longer exists.
            self.assertEqual(seen, [(OLD, True, NEW, False)])
            await self.refused('daily_limit_reached',
                               self.rotate(fake, cloud, address=NEW, guard=Guard(path, per_day=1)))
            text = path.read_text()
            self.assertIn(NEW, text)
            self.assertNotIn('SECRET', text)
            if os.name == 'posix':
                self.assertEqual({stat.S_IMODE(item.stat().st_mode) for item in path.parent.iterdir()}, {0o600})
            self.assertEqual({item.name for item in path.parent.iterdir()}, {'rotations.json', 'rotations.json.lock'})
            for damaged in ('', '[]', '{"version": 1, "rotations": [{}]}',
                            '{"version": 1, "rotations": [{"id": "1", "at": 1, "done": false}]}',
                            '{"version": 2, "rotations": []}'):
                path.write_text(damaged)
                await self.refused('rotation_record_unreadable',
                                   self.rotate(fake, cloud, address=NEW, guard=Guard(path)))

    async def test_two_rotations_do_not_run_together(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'rotations.json'
            for guard, other in ((Guard(path), Guard(path)), (Guard(),) * 2):
                fake, cloud = await self.account()
                with guard.hold():
                    await self.refused('rotation_in_progress', self.rotate(fake, cloud, guard=other))
                self.assertTrue((await self.rotate(fake, cloud, guard=other)).ok)

    def test_record_keeps_unfinished_and_recent_rows(self):
        guard = Guard(now=lambda: 10 * cloud_ip.DAY)
        for number in range(70):
            guard.save(dict(id=str(number), at=float(number), done=number != 3))
        self.assertEqual((len(guard.rows()), [row['id'] for row in guard.unfinished()]), (Guard.KEPT, ['3']))


class Keychain(dict):
    def set_password(self, service, name, value):
        self[service, name] = value

    def get_password(self, service, name):
        return self.get((service, name))

    def delete_password(self, service, name):
        del self[service, name]


class Access(unittest.IsolatedAsyncioTestCase):
    def code(self, call, *values, **named):
        with self.assertRaises(UnblockError) as caught:
            call(*values, **named)
        self.assertNotIn('SECRET', repr(caught.exception))
        return caught.exception.code

    async def test_token_comes_from_the_environment_or_the_keychain(self):
        chain = Keychain()
        self.assertEqual(self.code(load_secret, 'vultr', {}, chain), 'token_missing')
        cloud_ip.save_secret('vultr', 'saved-SECRET', chain)
        self.assertEqual(load_secret('vultr', {}, chain).token, 'saved-SECRET')
        self.assertEqual(load_secret('vultr', {'VULTR_API_KEY': 'env-SECRET'}, chain).token, 'env-SECRET')
        self.assertTrue(cloud_ip.forget_secret('vultr', chain))
        self.assertFalse(cloud_ip.forget_secret('vultr', chain))
        self.assertEqual(self.code(cloud_ip.forget_secret, 'nobody', chain), 'unknown_provider')
        self.assertEqual(self.code(load_secret, 'nobody', {}, chain), 'unknown_provider')
        self.assertEqual(self.code(cloud_ip.save_secret, 'lightsail', 'SECRET', chain), 'invalid_token')
        for damaged, code in (('SECRET not json', 'keychain_unavailable'), ('{"a": "SECRET"}', 'invalid_token')):
            chain[cloud_ip.SERVICE, 'vultr'] = damaged
            self.assertEqual(self.code(load_secret, 'vultr', {}, chain), code)

    async def test_a_locked_keychain_does_not_pretend_that_the_token_is_gone(self):
        class Locked(Keychain):
            def delete_password(self, service, name):
                raise RuntimeError('SECRET: the user refused')

        chain = Locked()
        cloud_ip.save_secret('vultr', 'saved-SECRET', chain)
        self.assertEqual(self.code(cloud_ip.forget_secret, 'vultr', chain), 'keychain_unavailable')
        self.assertEqual(load_secret('vultr', {}, chain).token, 'saved-SECRET')
        with patch.object(cloud_ip, '_keychain', return_value=None):
            self.assertEqual(self.code(cloud_ip.forget_secret, 'vultr'), 'keychain_unavailable')

    async def test_connect_reads_the_place_and_hides_the_token(self):
        values = {'AWS_SECRET_ACCESS_KEY': 'SECRET', 'AWS_ACCESS_KEY_ID': 'AKID', 'AWS_DEFAULT_REGION': 'eu-central-1'}
        cloud = connect('lightsail', environ=values, keychain=Keychain())
        self.assertEqual((cloud.host, cloud._secret.key_id), ('lightsail.eu-central-1.amazonaws.com', 'AKID'))
        self.assertNotIn('SECRET', repr(cloud) + repr(cloud._secret))
        await cloud.close()
        cloud = connect('scaleway', zone='pl-waw-2',
                        environ={'SCW_SECRET_KEY': 'SECRET', 'SCW_DEFAULT_ZONE': 'nl-ams-1'})
        self.assertEqual(cloud.zone, 'pl-waw-2')
        await cloud.close()
        for name in cloud_providers.CLOUDS:
            self.assertIn(name, cloud_ip.ENVIRONMENT)



class Rebind(unittest.TestCase):
    def test_only_own_nodes_on_the_old_address_move(self):
        def node(server, name='', source='personal'):
            return Node.build(dict(type='trojan', server=server, port=443, password='SECRET', sni='a.example'),
                              name, source)
        nodes = [node(OLD, 'Home'), node(OLD), node('198.51.100.10'), node('my.example.com'),
                 node(OLD, source='public')]
        moved = rebind(nodes, OLD, '203.0.113.7')
        self.assertEqual([row.server for row in moved],
                         ['203.0.113.7', '203.0.113.7', '198.51.100.10', 'my.example.com', OLD])
        self.assertEqual([row.name for row in moved[:2]], ['Home', 'trojan 203.0.113.7'])
        self.assertEqual((moved[0].options['password'], moved[0].sni, nodes[0].server), ('SECRET', 'a.example', OLD))
        with self.assertRaises(UnblockError):
            rebind(nodes, OLD, 'not an address')


if __name__ == '__main__':
    unittest.main()
