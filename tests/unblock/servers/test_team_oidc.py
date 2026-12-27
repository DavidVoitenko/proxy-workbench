"""Validate the ready-made OIDC work-account example and the local API contract behind it."""
from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import re
import secrets
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from proxy_workbench.base.storage import db
from proxy_workbench.web.api import legacy, server as api_server
from proxy_workbench.workspace.yaml import loads_yaml


ROOT = Path(__file__).resolve().parents[3]
OIDC_DIR = ROOT / 'examples' / 'team-oidc'


def compose_example():
    # Expand this example's inline lists and quote Compose substitutions for the workspace reader.
    lines = []
    for line in (OIDC_DIR / 'compose.oidc.yml').read_text(encoding='utf-8').splitlines():
        key, sep, value = line.partition(': ')
        if value.startswith('['):
            items = [value[1:-1]] if re.fullmatch(r'\[[A-Z_]+\]', value) else json.loads(value)
            lines.append(key + ':')
            indent = ' ' * (len(key) - len(key.lstrip()) + 2)
            lines.extend(indent + '- ' + json.dumps(item) for item in items)
        elif value.startswith('${'):
            lines.append(key + sep + json.dumps(value))
        elif line in ('  oidc-egress:', '  caddy-data:', '  caddy-config:', '  workbench-data:'):
            lines.append(line + ' null')
        else:
            lines.append(line)
    return loads_yaml('\n'.join(lines))


class TeamOidcExampleTest(unittest.TestCase):
    def test_compose_caddy_and_env_example_enforce_boundaries(self):
        compose = compose_example()
        services = compose['services']
        networks = compose['networks']
        self.assertTrue(networks['oidc-internal']['internal'])

        api = services['api']
        self.assertNotIn('ports', api)
        self.assertEqual(api['networks'], ['oidc-internal'])
        self.assertEqual(api['hostname'], 'api')
        self.assertTrue(api['read_only'])
        self.assertEqual(api['cap_drop'], ['ALL'])
        self.assertIn('no-new-privileges:true', api['security_opt'])
        self.assertIn('${PROXY_WORKBENCH_API_TOKEN:?', api['environment']['PROXY_WORKBENCH_API_TOKEN'])

        proxy = services['oauth2-proxy']
        self.assertNotIn('ports', proxy)
        self.assertTrue(proxy['read_only'])
        self.assertEqual(proxy['cap_drop'], ['ALL'])
        self.assertIn('no-new-privileges:true', proxy['security_opt'])
        env = proxy['environment']
        self.assertEqual(env['OAUTH2_PROXY_PROVIDER'], 'oidc')
        self.assertNotEqual(env['OAUTH2_PROXY_EMAIL_DOMAINS'], '*')
        self.assertEqual(env['OAUTH2_PROXY_COOKIE_SECURE'], 'true')
        self.assertEqual(env['OAUTH2_PROXY_COOKIE_HTTPONLY'], 'true')
        self.assertEqual(env['OAUTH2_PROXY_PASS_ACCESS_TOKEN'], 'false')
        self.assertEqual(env['OAUTH2_PROXY_PASS_AUTHORIZATION_HEADER'], 'false')
        self.assertEqual(env['OAUTH2_PROXY_UPSTREAMS'], 'static://202')
        self.assertIn('15m', env['OAUTH2_PROXY_COOKIE_REFRESH'])
        for key in (
            'OAUTH2_PROXY_OIDC_ISSUER_URL',
            'OAUTH2_PROXY_CLIENT_ID',
            'OAUTH2_PROXY_CLIENT_SECRET',
            'OAUTH2_PROXY_COOKIE_SECRET',
            'OAUTH2_PROXY_EMAIL_DOMAINS',
        ):
            self.assertIn(':?', env[key], key)

        caddyfile = (OIDC_DIR / 'Caddyfile').read_text(encoding='utf-8')
        for expected in (
            'forward_auth oauth2-proxy:4180',
            'uri /oauth2/auth',
            'redir * /oauth2/start?rd={uri} 302',
            'header_up Host api:8765',
            'header_up Authorization "Bearer {$PROXY_WORKBENCH_API_TOKEN}"',
        ):
            self.assertIn(expected, caddyfile)

        env_example = (OIDC_DIR / '.env.example').read_text(encoding='utf-8')
        defined = set(re.findall(r'^([A-Z0-9_]+)=', env_example, re.M))
        referenced = set(re.findall(r'\$\{([A-Z0-9_]+)[:}]', (OIDC_DIR / 'compose.oidc.yml').read_text(encoding='utf-8')))
        referenced |= set(re.findall(r'\{\$([A-Z0-9_]+)\}', caddyfile))
        self.assertLessEqual(referenced, defined)
        self.assertNotIn('pwk_', env_example)
        self.assertNotIn('pwg_', env_example)

    def test_api_accepts_proxy_host_and_keeps_read_only_token_scope(self):
        with patch.object(socket, 'gethostname', return_value='api'):
            self.assertIn('api', legacy.accepted_host_names('0.0.0.0'))

        token = secrets.token_hex(24)
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp).resolve()
            conn, _ = db.open_db(data / db.DB_FILENAME)
            conn.close()
            server = api_server.make_api_server(data, host='127.0.0.1', port=0, token=token)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def request(method, path, headers=None):
                    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
                    try:
                        conn.request(method, path, headers=headers or {})
                        resp = conn.getresponse()
                        resp.read()
                        return resp.status
                    finally:
                        conn.close()

                self.assertEqual(request('GET', '/status'), 401)
                self.assertEqual(
                    request('GET', '/status', {'Authorization': f'Bearer {token}'}),
                    200,
                )
                self.assertEqual(
                    request('POST', '/v1/keys', {'Authorization': f'Bearer {token}'}),
                    403,
                )
                self.assertEqual(
                    request('GET', '/v1/health', {'Host': 'evil.example'}),
                    403,
                )
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=5)
            self.assertFalse(thread.is_alive())
            self.assertFalse((data / 'team').exists())


if __name__ == '__main__':
    unittest.main()
