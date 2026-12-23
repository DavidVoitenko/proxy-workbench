"""Public OCI pulls through a synthetic asynchronous transport. No registry sockets."""
from contextlib import redirect_stderr
import io
import json
import logging
import os
from unittest.mock import patch

import httpx

from proxy_workbench import __main__
from proxy_workbench.integrations import oci_cache as oci
from tests.integrations.test_oci_cache140 import LayoutFixture, encode


DOCKER = 'https://registry-1.docker.io'
GHCR = 'https://ghcr.io'
PORT = 39117
GATEWAY = f'http://127.0.0.1:{PORT}'
NOTICE = b'{"error":"authorization required"}'


class _Body(httpx.AsyncByteStream):
    def __init__(self, data):
        self.data = data

    async def __aiter__(self):
        yield self.data[:3]
        yield self.data[3:]


def reply(status, body=b'', headers=None):
    fields = httpx.Headers(headers)
    if 'transfer-encoding' not in fields:
        fields.setdefault('content-length', str(len(body)))
    fields['set-cookie'] = 'never=send'
    return httpx.Response(status, headers=fields, stream=_Body(body))


class PublicRegistry(LayoutFixture):
    def setUp(self):
        super().setUp()
        self.gateway = self.enterContext(patch.object(oci, '_private_gateway'))
        self.transport = self.enterContext(patch.object(httpx, 'AsyncHTTPTransport'))
        self.send = self.transport.return_value.__aenter__.return_value.handle_async_request
        self.enterContext(patch.dict(os.environ, SSLKEYLOGFILE=''))
        self.select(DOCKER)

    def select(self, origin):
        if origin == DOCKER:
            name, realm, service = 'library/example', 'https://auth.docker.io/token', 'registry.docker.io'
        else:
            name, realm, service = 'org/team/example', 'https://ghcr.io/token', 'ghcr.io'
        self.name = name
        self.args = ['pull', '--digest', self.one['digest'], '--gateway-port', str(PORT),
                     '--name', name, '--allow-registry', origin]
        self.challenge = (f'Bearer realm="{realm}",service="{service}",'
                          f'scope="repository:{name}:pull"')
        self.issuer = realm + '?service=' + service + '&scope=repository%3A' + name.replace('/', '%2F') + '%3Apull'
        self.objects = {}
        for desc in (self.one, self.config, self.layer):
            route = 'manifests' if desc is self.one else 'blobs'
            url = f"/v2/{name}/{route}/{desc['digest']}"
            self.objects[origin + url] = (desc['mediaType'], (self.blobs / desc['digest'][7:]).read_bytes())

    def denied(self):
        return reply(401, NOTICE, {'www-authenticate': self.challenge})

    def pull(self, *extra, ok=False, **kwargs):
        return self.cli(*self.args, '--public-bearer', *extra, ok=ok, **kwargs)

    def test_exact_issuer_scope_request_isolation_shared_budget_and_offline_hit(self):
        for origin in (DOCKER, GHCR):
            self.select(origin)
            self.transport.reset_mock()
            self.gateway.reset_mock()
            cache = self.base / origin.split('/')[-1]
            responses, expected = [], []
            size = 0
            for i, (url, (kind, body)) in enumerate(self.objects.items()):
                token = f'synthetic.test-{i}=='
                record = [dict(token=token, access_token=token, expires_in=60, issued_at='2025-01-01T00:00:00Z'),
                          dict(token=token), dict(access_token=token)][i]
                auth = encode(record)
                headers = {'content-type': 'application/json; charset=utf-8'}
                if i == 0:
                    headers['transfer-encoding'] = 'chunked'
                responses.extend([self.denied(), reply(200, auth, headers), reply(200, body, {
                    'content-type': kind, 'x-reflected': token,
                })])
                expected.extend([(url, None), (self.issuer, None), (url, 'Bearer ' + token)])
                size += len(NOTICE) + len(auth) + len(body)
            queue = iter(responses)

            def send(request):
                result = next(queue)
                logging.getLogger('httpcore.http11').debug('response headers %s', result.headers)
                return result

            self.send.side_effect = send
            with self.assertNoLogs('httpcore', 'DEBUG'):
                receipt = self.pull('--max-requests', 9, '--max-bytes', size, ok=True, cache=cache)
            self.assertEqual((receipt['registry_requests'], receipt['downloaded_bytes']), (9, size))
            self.assertEqual(receipt['bytes'], sum(len(body) for _, body in self.objects.values()))
            self.assertNotIn('synthetic.test', json.dumps(receipt))
            for path in cache.iterdir():
                self.assertNotIn(b'synthetic.test', path.read_bytes())
            self.cli('verify', '--allow', self.name + '@' + self.one['digest'], cache=cache)
            self.assertEqual(self.pull(ok=True, cache=cache)['registry_requests'], 0)
            self.assertEqual(self.gateway.await_count, 9)
            self.assertEqual(self.transport.call_count, 9)
            self.assertEqual(self.send.await_count, 9)
            for check, transport, call, (url, auth) in zip(
                    self.gateway.await_args_list, self.transport.call_args_list, self.send.await_args_list, expected):
                self.assertEqual(check.args, (GATEWAY,))
                self.assertEqual(str(transport.kwargs['proxy'].url), GATEWAY)
                self.assertEqual(transport.kwargs | {'proxy': None},
                                 dict(proxy=None, verify=True, trust_env=False, retries=0))
                request, = call.args
                self.assertEqual((request.method, str(request.url)), ('GET', url))
                self.assertEqual(request.headers.get('authorization'), auth)
                self.assertNotIn('cookie', request.headers)
                self.assertNotIn('proxy-authorization', request.headers)
                self.assertEqual(request.headers['accept-encoding'], 'identity')

    def test_partial_cache_challenges_only_the_missing_pinned_child(self):
        self.add(self.one, self.name)
        missing = self.cache / self.layer['digest'][7:]
        missing.unlink()
        url, (kind, body) = list(self.objects.items())[-1]
        self.send.side_effect = [
            self.denied(), reply(200, b'{"token":"test"}', {'content-type': 'application/json'}),
            reply(200, body, {'content-type': kind}),
        ]
        receipt = self.pull(ok=True)
        self.assertEqual(receipt['added_bytes'], len(body))
        self.assertEqual([str(call.args[0].url) for call in self.send.await_args_list],
                         [url, self.issuer, url])
        self.assertEqual(missing.read_bytes(), body)

    def test_requires_an_explicit_supported_destination_and_separate_auth_mode(self):
        for value in ('https://docker.io', 'https://ghcr.io.example.org', 'https://auth.docker.io'):
            self.args[-1] = value
            self.assertEqual(self.pull()['code'], 'invalid_public_registry')
        self.select(GHCR)
        self.args[-3] = 'unqualified'
        self.assertEqual(self.pull()['code'], 'invalid_public_registry')
        self.select(GHCR)
        with patch.dict(os.environ, SSLKEYLOGFILE=str(self.base / 'never')):
            self.assertEqual(self.pull()['code'], 'tls_key_logging_enabled')
        for other in ('--bearer-stdin', '--bearer-prompt'):
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
                __main__.main(['oci-cache', *self.args, '--cache', str(self.cache), other, '--public-bearer'])
            self.assertEqual(exc.exception.code, 2)
        self.gateway.assert_not_awaited()
        self.send.side_effect = [self.denied()]
        self.assertEqual(self.cli(*self.args, ok=False)['code'], 'registry_refused')
        self.assertEqual(self.send.await_count, 1)
        self.send.side_effect = [reply(200, body, {'content-type': kind}) for kind, body in self.objects.values()]
        self.assertEqual(self.pull(ok=True)['registry_requests'], 3)
        for call in self.send.await_args_list:
            self.assertNotIn('authorization', call.args[0].headers)

    def test_no_issuer_request_on_untrusted_or_ambiguous_challenge(self):
        original = self.challenge
        for bad in (original.replace('Bearer', 'Basic'), original.replace('https:', 'http:'),
                    original.replace('auth.docker.io', 'ghcr.io'), original.replace('/token', '/token?x=1'),
                    original.replace('registry.docker.io', 'ghcr.io'), original.replace('example', 'another'),
                    original.replace(':pull', ':pull,push'), original.split(',scope')[0],
                    original + ',scope="repository:library/example:pull"', original + ',other="x"'):
            self.send.side_effect = [reply(401, NOTICE, {'www-authenticate': bad})]
            self.assertEqual(self.pull()['code'], 'invalid_registry_challenge')
        self.send.side_effect = [reply(401, NOTICE, [('www-authenticate', original)] * 2)]
        self.assertEqual(self.pull()['code'], 'invalid_registry_challenge')
        self.assertFalse(list(self.cache.iterdir()))

    def test_no_redirect_second_challenge_or_token_disclosure(self):
        secret = 'synthetic.test-once'
        for status, code in ((401, 'registry_refused'), (403, 'registry_refused'), (429, 'registry_paused'),
                             (503, 'registry_paused'), (307, 'redirect_refused')):
            for authorized in (False, True):
                responses = [self.denied()]
                if authorized:
                    responses.append(reply(200, encode(dict(token=secret)), {'content-type': 'application/json'}))
                responses.append(reply(status, secret.encode(), {
                    'www-authenticate': self.challenge, 'location': 'https://other.invalid/out',
                    'x-reflected': secret,
                }))
                self.send.side_effect = responses
                self.assertEqual(self.pull(), dict(ok=False, code=code))
                self.assertFalse(list(self.cache.iterdir()))

    def test_bad_token_data_never_reaches_an_object_request(self):
        for raw in (b'{', b'[]', b'{"token":"x","token":"y"}', b'{"token":"x","access_token":"y"}',
                    b'{"token":"a","refresh_token":"b"}', b'{"token":1}', b'{"token":""}',
                    encode(dict(token='x\r\nInjected: yes')), encode(dict(token='x' * 8193))):
            self.send.side_effect = [self.denied(), reply(200, raw, {'content-type': 'application/json'})]
            self.assertEqual(self.pull()['code'], 'invalid_bearer')
        for headers, code in (({'content-type': 'text/html'}, 'invalid_registry_response'),
                              ({'content-type': 'application/json', 'content-length': '123'}, 'size_mismatch'),
                              ({'content-type': 'application/json', 'content-encoding': 'gzip'},
                               'invalid_registry_response')):
            self.send.side_effect = [self.denied(), reply(200, b'{"token":"x"}', headers)]
            self.assertEqual(self.pull()['code'], code)
        self.assertFalse(list(self.cache.iterdir()))

    def test_each_exchange_obeys_limits_private_gateway_deadline_and_digest_check(self):
        def issued():
            return reply(200, b'{"token":"test"}', {'content-type': 'application/json'})

        self.send.side_effect = [self.denied()]
        self.assertEqual(self.pull('--max-requests', 2)['code'], 'request_limit')
        self.send.side_effect = [self.denied()]
        self.assertEqual(self.pull('--max-bytes', len(NOTICE))['code'], 'byte_limit')
        self.send.side_effect = [self.denied(), issued()]
        self.assertEqual(self.pull('--max-bytes', len(NOTICE) + 10)['code'], 'byte_limit')
        self.send.side_effect = [self.denied(), reply(200, b'a' * 65537, {
            'content-type': 'application/json', 'transfer-encoding': 'chunked',
        })]
        self.assertEqual(self.pull()['code'], 'byte_limit')
        for at in (1, 2):
            self.gateway.side_effect = [None] * at + [oci.VpnError('private_gateway_required')]
            self.send.side_effect = [self.denied(), issued()][:at]
            self.assertEqual(self.pull()['code'], 'private_gateway_required')
        self.gateway.side_effect = None
        self.send.side_effect = [self.denied(), httpx.ReadTimeout('test-only')]
        self.assertEqual(self.pull()['code'], 'pull_timeout')
        self.send.side_effect = [self.denied(), issued(), reply(200, b'{}', {'content-type': oci.MANIFEST})]
        self.assertEqual(self.pull()['code'], 'digest_mismatch')
        self.assertFalse(list(self.cache.iterdir()))

    def test_storage_opt_in_is_bound_to_the_actual_blob_and_never_reuses_headers(self):
        self.add(self.one, self.name)
        missing = self.cache / self.layer['digest'][7:]
        missing.unlink()
        _, (_, body) = list(self.objects.items())[-1]
        key = self.layer['digest'][7:]
        target = ('https://production.cloudfront.docker.com/registry-v2/docker/registry/v2/blobs/sha256/'
                  f'{key[:2]}/{key}/data?Signature=SYNTHETIC_ABC&Expires=12345')
        token = reply(200, b'{"token":"test-only"}', {'content-type':'application/json'})
        self.send.side_effect = [self.denied(), token, reply(307, headers={'location':target}), reply(200,body)]
        result = self.pull('--docker-storage', ok=True)
        self.assertEqual(result['registry_requests'], 4)
        self.assertEqual(missing.read_bytes(), body)
        outbound = self.send.await_args_list[-1].args[0]
        self.assertEqual(str(outbound.url), target)
        for key in ('cookie','authorization','proxy-authorization','referer'):
            self.assertNotIn(key, outbound.headers)
        self.assertNotIn('SYNTHETIC', json.dumps(result))
        self.assertEqual(self.pull('--docker-storage',ok=True)['registry_requests'],0)

    def test_storage_never_follows_arbitrary_hosts_paths_or_chains(self):
        self.add(self.one, self.name)
        missing = self.cache / self.layer['digest'][7:]
        missing.unlink()
        key = self.layer['digest'][7:]
        url = ('https://production.cloudfront.docker.com/registry-v2/docker/registry/v2/blobs/sha256/'
               f'{key[:2]}/{key}/data?Expires=12345')
        for where in (url.replace(key, '0'*64), url.replace('https:', 'http:'),
                      url.replace('.com/', '.com.invalid/'), url+'#frag', url.split('?')[0],
                      url.replace('production.', 'user@production.'), url.replace('/data?', '/data/../data?')):
            self.send.side_effect = [reply(307, headers={'location':where})]
            self.assertEqual(self.pull('--docker-storage')['code'], 'redirect_refused')
            self.assertFalse(missing.exists())
        self.send.side_effect = [reply(307,headers={'location':url}), reply(307, headers={'location':url})]
        self.assertEqual(self.pull('--docker-storage')['code'], 'redirect_refused')
        self.send.side_effect = [reply(307,headers={'location':url})]
        self.assertEqual(self.pull('--docker-storage','--max-requests','1')['code'], 'request_limit')
        self.assertFalse(missing.exists())
        self.select(GHCR)
        self.assertEqual(self.pull('--docker-storage')['code'], 'invalid_storage_mode')
