"""Run inside a fresh, offline ARM64 Supervisor test container only.

The VM supplies /cases/{app,events}.zip from package.py, /data, /run/os,
Docker's socket, the hassio bridge, a local registry and a matching Buildx
image. Never mount a live installation or the host's Docker socket.
"""
import asyncio
import json
import logging
import os
from pathlib import Path
import time
import unittest
from zipfile import ZipFile


SLUG = 'local_proxy_workbench'
CASES = Path('/cases')


@unittest.skipUnless(os.environ.get('PWB_SUPERVISOR_LAB') == '1', 'requires disposable Supervisor VM')
class SupervisorPanel(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        import aiohttp
        import jinja2
        from supervisor.bootstrap import initialize_coresys
        from supervisor.const import CoreState, SUPERVISOR_VERSION
        from supervisor.jobs.const import JobCondition
        from supervisor.plugins.dns import HOSTS_TMPL

        self.assertEqual(SUPERVISOR_VERSION, '2026.12.4')
        self.assertTrue(Path('/.dockerenv').exists())
        self.assertEqual(list(Path('/data').iterdir()), [])
        self.assertEqual(os.environ['SUPERVISOR_SHARE'], '/data')
        self.assertTrue(all((CASES / name).is_file() for name in ('app.zip', 'events.zip')))
        core = self.core = await initialize_coresys()
        self.addAsyncCleanup(core.docker.docker.close)
        await core.arch.load()
        await core.docker.load()
        self.addAsyncCleanup(core.docker.unload)
        await core.init_websession()
        self.addAsyncCleanup(core.websession.close)
        await core.api.load()
        self.addAsyncCleanup(core.api.stop)
        await core.supervisor.load()
        # The guest has no Core, DNS container, OS agent or Internet access.
        core.plugins.dns._hosts_template = jinja2.Template(HOSTS_TMPL.read_text())
        await core.apps.load()
        await core.ingress.load()
        await core.core.set_state(CoreState.RUNNING)
        core.jobs.ignore_conditions = [
            JobCondition.FREE_SPACE, JobCondition.INTERNET_HOST,
            JobCondition.PLUGINS_UPDATED, JobCondition.SUPERVISOR_UPDATED,
        ]
        socket = aiohttp.UnixConnector(path='/run/os/supervisor/core/supervisor.sock')
        self.api = await self.enterAsyncContext(aiohttp.ClientSession(connector=socket))
        self.browser = await self.enterAsyncContext(aiohttp.ClientSession())

    async def request(self, route, body=None):
        async with self.api.request('GET' if body is None else 'POST',
                                    'http://localhost' + route, json=body) as response:
            result = await response.json()
            print(route, response.status, result['result'])
            self.assertEqual(response.status, 200, result.get('message'))
            self.assertEqual(result['result'], 'ok')
            return result.get('data')

    async def panel(self, app, role, status):
        from supervisor.api.const import COOKIE_INGRESS
        from supervisor.const import HomeAssistantUser, IngressSessionData

        cookies = {}
        if role:
            user = HomeAssistantUser(role, is_active=True, is_owner=role == 'owner')
            ingress = self.core.ingress
            ingress.users[user.id] = user
            cookies[COOKIE_INGRESS] = ingress.create_session(IngressSessionData(user))
        url = f'http://127.0.0.1/ingress/{app.ingress_token}/'
        async with self.browser.get(url, cookies=cookies, allow_redirects=False) as response:
            print('Ingress', role, response.status)
            self.assertEqual(response.status, status)
            if status == 200:
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
                html = await response.text()
                self.assertNotIn(app.ingress_token, html)
                self.assertIn('Минимум</dt><dd>9</dd>', html)
                self.assertIn('Не хватало</dt><dd>7</dd>', html)

    async def check_stop(self, route, body):
        app = self.core.apps.local[SLUG]
        container = await self.core.docker.containers.get(app.instance.name)
        result, _ = await asyncio.wait_for(
            asyncio.gather(container.wait(), self.request(route, body)), timeout=60)
        print('Previous container exit', result['StatusCode'])
        self.assertEqual(result['StatusCode'], 0)

    async def test_install_upgrade_and_ingress(self):
        for events, name in enumerate(('app.zip', 'events.zip')):
            with ZipFile(CASES / name) as archive:
                archive.extractall(self.core.config.path_apps_local)
            await self.core.store.update_repositories({'local'}, issue_on_error=True)
            self.assertEqual(list(self.core.apps.store), [SLUG])
            route = f'/addons/{SLUG}'
            if events:
                await self.check_stop('/store' + route + '/update', {'backup': False})
            else:
                await self.request('/store' + route + '/install', {})
                await self.request(route + '/options', {'options': {'minimum': 9, 'port': 8765}})
                app = self.core.apps.local[SLUG]
                # Set the persisted sidebar preference without notifying an absent Core.
                app.ingress_panel = True
                await app.save_persist()
                await self.request(route + '/start', {})
                snapshot = dict(status='snapshot', sampled_at=int(time.time()), available=2, depth=7, capacity=40)
                (app.path_config / 'snapshot.json').write_text(json.dumps(snapshot))
            app = self.core.apps.local[SLUG]
            self.assertEqual(str(app.version), '0.5.3' if events else '0.5.2')
            self.assertEqual(app.access_homeassistant_api, bool(events))
            panel = (await self.request('/ingress/panels'))['panels'][SLUG]
            self.assertEqual(panel, dict(title='Proxy Workbench', icon='mdi:chart-box-outline',
                                         admin=True, enable=True))
            container = await self.core.docker.containers.get(app.instance.name)
            info = await container.show()
            health = info['State']['Health']['Status']
            print(SLUG, app.version, app.state, health, panel)
            self.assertEqual(health, 'healthy')
            self.assertFalse(info['HostConfig']['PortBindings'])
            self.assertFalse(next(m['RW'] for m in info['Mounts'] if m['Destination'] == '/config'))
            for role, status in ((None, 401), ('member', 403), ('owner', 200)):
                await self.panel(app, role, status)
        await self.check_stop(route + '/stop', {})


if __name__ == '__main__':
    logging.basicConfig(level=logging.INFO)
    logging.getLogger('aiohttp.access').setLevel(logging.WARNING)
    unittest.main(verbosity=2)
