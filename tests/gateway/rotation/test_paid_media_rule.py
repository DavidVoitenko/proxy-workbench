"""Rules keeping images, video, audio and fonts off the paid rotation tier."""
import asyncio
import json

from proxy_workbench.gateway.rotation import settings as rotation_settings
from proxy_workbench.gateway.rotation.automatic import Budget, FixedPool, Policy
from proxy_workbench.unblock.nodes.model import UnblockError
from tests.gateway.rotation.test_rotation_gateway import RotationCase, reply


class PaidMediaRuleTests(RotationCase):
    async def ask_url(self, url, host=b'site.example', method=b'GET'):
        return await self.raw(
            b'%s %s HTTP/1.1\r\nHost: %s\r\nConnection: close\r\n\r\n' % (method, url.encode('ascii'), host)
        )

    async def test_default_off_allows_media_to_reach_paid_tier(self):
        free, paid = await self.exit(reply(403, b'no')), await self.exit(reply(200, b'img'))
        gate = await self.gate(
            [free],
            Policy(tiers=('public', 'paid'), budget=Budget(megabytes=2, requests=10)),
            pools={'paid': FixedPool(self.home, [paid.url])},
        )
        answer = await self.ask_url('http://site.example/banner.jpg')
        self.assertEqual(answer, reply(200, b'img'))
        self.assertEqual(self.used(paid), [1])
        self.assertEqual(gate.rotation.snapshot()['savings']['media_blocked_paid'], 0)
        await self.settled()

    async def test_skip_paid_media_keeps_assets_off_paid_and_allows_html(self):
        free, paid = await self.exit(reply(403, b'free-no')), await self.exit(reply(200, b'paid-ok'))
        policy = Policy(
            tiers=('public', 'paid'),
            budget=Budget(megabytes=2, requests=10),
            skip_paid_media=True,
            media_domains=('cdn.example.org',),
        )
        gate = await self.gate([free], policy, pools={'paid': FixedPool(self.home, [paid.url])})
        for url in (
            'http://site.example/photo.JPG?v=2',
            'http://site.example/a.png',
            'http://site.example/b.webp',
            'http://site.example/clip.mp4',
            'http://site.example/stream.webm',
            'http://site.example/font.woff2',
            'http://site.example/icon.ttf',
            'http://site.example/pic%2Ejp%67',
            'http://cdn.example.org/data.json',
        ):
            host = b'cdn.example.org' if 'cdn.example.org' in url else b'site.example'
            with self.subTest(url=url):
                answer = await self.ask_url(url, host=host)
                self.assertIn(b' 403 ', answer)
        self.assertEqual(self.used(paid), [0])
        self.assertEqual(gate.rotation.snapshot()['budget']['used_bytes'], 0)
        self.assertEqual(gate.rotation.snapshot()['savings']['media_blocked_paid'], 9)

        # Normal HTML page still escalates to paid.
        answer = await self.ask_url('http://site.example/article.html')
        self.assertEqual(answer, reply(200, b'paid-ok'))
        self.assertEqual(self.used(paid), [1])
        await self.settled()

    async def test_paid_only_media_returns_403_and_socks5_refusal_without_dial(self):
        paid = await self.exit(reply(200, b'paid-ok'))
        policy = Policy(
            tiers=('paid',),
            budget=Budget(megabytes=2, requests=10),
            skip_paid_media=True,
            media_domains=('cdn.example.org',),
        )
        gate = await self.gate([], policy, pools={'paid': FixedPool(self.home, [paid.url])})
        self.assertIn(b' 403 ', await self.ask_url('http://site.example/hero.webp'))
        self.assertIn(b' 403 ', await self.raw(b'CONNECT cdn.example.org:443 HTTP/1.1\r\nHost: cdn.example.org:443\r\n\r\n'))
        # SOCKS5 to media domain returns reply code 2 (not allowed by ruleset).
        name, _, port = self.address.rpartition(':')
        reader, writer = await asyncio.open_connection(name, int(port))
        try:
            host = b'cdn.example.org'
            writer.write(b'\x05\x01\x00\x05\x01\x00\x03' + bytes([len(host)]) + host + b'\x01\xbb')
            await writer.drain()
            reply_bytes = await asyncio.wait_for(reader.readexactly(12), 5)
        finally:
            writer.close()
            await writer.wait_closed()
        self.assertEqual(reply_bytes[:4], b'\x05\x00\x05\x02')
        self.assertEqual(self.used(paid), [0])
        self.assertEqual(gate.rotation.snapshot()['savings']['media_blocked_paid'], 3)
        self.assertEqual(gate.rotation.snapshot()['budget']['used_bytes'], 0)
        # Unlisted HTTPS host is allowed because encryption hides path.
        self.assertEqual(await self.ask_url('http://site.example/page'), reply(200, b'paid-ok'))
        self.assertEqual(self.used(paid), [1])
        await self.settled()

    def test_settings_validation_and_backwards_compatibility(self):
        legacy = {k: v for k, v in rotation_settings.DEFAULTS.items() if k not in ('skip_paid_media', 'media_domains')}
        cleaned = rotation_settings.clean(legacy)
        self.assertFalse(cleaned['skip_paid_media'])
        self.assertEqual(cleaned['media_domains'], [])
        self.assertFalse(rotation_settings.policy(cleaned).skip_paid_media)

        enabled = rotation_settings.clean(dict(
            rotation_settings.DEFAULTS,
            enabled=True,
            skip_paid_media=True,
            media_domains=['CDN.Example.Org.'],
        ))
        self.assertEqual(enabled['media_domains'], ['cdn.example.org'])
        pol = rotation_settings.policy(enabled)
        self.assertTrue(pol.skip_paid_media)
        self.assertEqual(pol.media_domains, ('cdn.example.org',))
        self.assertEqual(Policy.from_json(json.dumps(pol.document())), pol)

        with self.assertRaises(UnblockError):
            rotation_settings.clean(dict(rotation_settings.DEFAULTS, skip_paid_media=False, media_domains=['a.example']))
        with self.assertRaises(UnblockError):
            rotation_settings.clean(dict(rotation_settings.DEFAULTS, skip_paid_media=True, media_domains=['*.example']))
