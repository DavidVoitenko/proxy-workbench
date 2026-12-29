"""Both Telegram entry points, with an in-memory password store and fake Bot APIs."""
import base64
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
import runpy
import struct
import subprocess
import time
import unittest
from unittest.mock import patch
from urllib import error, request
import zlib

from proxy_workbench.integrations import telegram_bot as bot
from proxy_workbench.unblock.nodes.links import parse_link
from proxy_workbench.unblock.nodes.model import UnblockError
from proxy_workbench.unblock.sharing import iphone_profiles
from tests.support import web_support


ROOT = Path(__file__).resolve().parents[2]
CODE = 'TestOnly-' + 'a' * 16
TOKEN = '123456:' + 'T' * 35


def server(host='relay.example.org'):
    return bot.family_links.encode(parse_link(f'trojan://synthetic@{host}:443?sni={host}#MyLabel'))


def event(number, text, actor=101, language='ru'):
    sender = dict(id=actor, is_bot=False, language_code=language, first_name='<no-name>')
    message = {'from': sender, 'chat': dict(id=actor, type='private'), 'text': text, 'date': int(time.time())}
    if text.startswith('/'):
        return dict(update_id=number, message=message)
    return dict(update_id=number, callback_query={'id': f'cb_{number}', 'from': sender, 'message': message, 'data': text})


def qr_grid(case, png):
    case.assertEqual(png[:8], b'\x89PNG\r\n\x1a\n')
    offset, blocks = 8, {}
    while offset < len(png):
        size, kind = struct.unpack_from('>I4s', png, offset)
        body = png[offset + 8:offset + 8 + size]
        case.assertEqual(zlib.crc32(kind + body), struct.unpack_from('>I', png, offset + 8 + size)[0])
        blocks[kind] = body
        offset += size + 12
    w, h, depth, colour, *_ = struct.unpack('>IIBBBBB', blocks[b'IHDR'])
    case.assertEqual((w, depth, colour), (h, 1, 0))
    data = zlib.decompress(blocks[b'IDAT'])
    stride = w // 8 + 1
    case.assertEqual(len(data), stride * h)
    rows = []
    for y in range(0, h, 8):
        line = data[stride * y:stride * (y + 1)]
        case.assertEqual(data[stride * y:stride * (y + 8)], line * 8)
        case.assertEqual(line[:5], b'\0' + b'\xff' * 4)
        case.assertEqual(line[-4:], b'\xff' * 4)
        if 32 <= y < h - 32:
            rows.append([b == 0 for b in line[5:-4]])
        else:
            case.assertFalse(any(b != 255 for b in line[1:]))
    return rows


class WorkerTests(unittest.TestCase):
    def test_public_setup_in_five_steps_and_button_names(self):
        setup = (ROOT / 'packaging/community/telegram-bot.md').read_text(encoding='utf-8')
        sections = setup.split('\n## ')
        self.assertTrue(sections[2].startswith('English setup'))
        for quick in sections[1:3]:
            self.assertEqual(re.findall(r'^(\d)\. ', quick, re.M), list('12345'))
            for term in ('/newbot', 'worker.js', '/enable', '200', '/start', 'WEBHOOK_SECRET', 'BOT_TOKEN'):
                self.assertIn(term, quick)
        for suffix, labels in (('', ('Install the app', 'Add our VPN', 'Choose a country', 'Tell a friend')),
                               ('.ru', ('Установить приложение', 'Добавить наш VPN', 'Выбрать страну',
                                        'Рассказать другу'))):
            page = (ROOT / f'docs/start/iphone-telegram{suffix}.md').read_text(encoding='utf-8')
            for label in labels:
                self.assertIn(label, page)

    def test_store_matches_iphone_page_and_worker_strings(self):
        from proxy_workbench.unblock.sharing import ios_profile
        store = 'https://apps.apple.com/app/id' + str(ios_profile.app_number('sing-box'))
        self.assertIn('href="' + store + '"', (ROOT / 'docs/_layouts/iphone.html').read_text(encoding='utf-8'))
        worker = (ROOT / 'packaging/telegram-bot/worker.js').read_text(encoding='utf-8')
        self.assertTrue(store in worker, 'Worker must link to the same app as the iPhone page')
        texts = json.loads((ROOT / 'packaging/telegram-bot/dialog.json').read_text(encoding='utf-8'))
        self.assertEqual(texts['en'].keys(), texts['ru'].keys())
        for key, original in texts['en'].items():
            self.assertTrue(original and texts['ru'][key], key)
            self.assertEqual(sorted(re.findall(r'{\w+}', original)),
                             sorted(re.findall(r'{\w+}', texts['ru'][key])), key)

    def test_owner_and_phone_guides_cover_launch_and_stop(self):
        setup = (ROOT / 'packaging/community/telegram-bot.md').read_text(encoding='utf-8')
        for action in ('save', 'run', 'forget'):
            self.assertIn('python -m proxy_workbench.integrations.telegram_bot ' + action, setup)
        for setting in ('BOT_TOKEN', 'WEBHOOK_SECRET', 'WORKER_URL', '/enable', '/disable'):
            self.assertIn(setting, setup)
        for suffix in ('', '.ru'):
            page = (ROOT / f'docs/start/iphone-telegram{suffix}.md').read_text(encoding='utf-8')
            for term in ('/start', '/stop', 'Safari', 'iphone.json', 'servers/CC.json', 'UTC', 'QR',
                         '../../packaging/community/telegram-bot.md', *('/' + verb for verb in bot.GUIDES)):
                self.assertIn(term, page)

    def test_dialog_languages_and_guide_targets(self):
        site = {p.stem.split('-')[0] for p in (ROOT / 'docs/_data/site').glob('*.yml')}
        self.assertEqual(set(bot.WORDS), site)
        self.assertEqual(len(site), 24)
        for lang in site:
            ui = bot.dialog(lang.upper() + '-XX')
            self.assertEqual(ui['lang'], lang)
            self.assertEqual(len(ui['guides']), 6)
            for item in ui['guides'].values():
                path = item['url'].removeprefix(bot.SITE).replace('.html', '.md')
                self.assertTrue((ROOT / 'docs' / path).is_file(), path)
        for unknown in (None, {}, '?', 'zz'):
            self.assertEqual(bot.dialog(unknown), bot.dialog('en'))

    def test_worker_is_current(self):
        build = runpy.run_path(str(ROOT / 'packaging/telegram-bot/build.py'))
        self.assertTrue(build['build']() == build['WORKER'].read_text(encoding='utf-8'),
                        'run python packaging/telegram-bot/build.py')

    def test_webhook_buttons_forgery_limits_errors_and_actual_qr(self):
        result = subprocess.run(['node', str(Path(__file__).with_name('telegram_bot_worker.mjs'))],
                                input=json.dumps({lang: bot.dialog(lang) for lang in bot.WORDS}),
                                text=True, capture_output=True, timeout=60, cwd=ROOT)
        self.assertEqual(result.returncode, 0, result.stderr[-1400:])
        pictures = json.loads(result.stdout)
        self.assertEqual(len(pictures), 2)
        for png, path in zip(pictures, ('iphone.json', 'servers/AA.json')):
            rows = qr_grid(self, base64.b64decode(png))
            with patch.object(web_support, 'qr_grid', return_value=rows):
                decoded = web_support.decode_qr('')
            # The scanner of sing-box takes only its import link: a bare address gives an empty profile.
            self.assertEqual(decoded, iphone_profiles.singbox_import_url(
                'https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/' + path, 'Workbench'))


class FamilyTests(unittest.TestCase):
    def setUp(self):
        self.now = 1
        self.links = {'AA': server(), 'BB': server('other.example.org')}
        self.bot = bot.FamilyBot(self.links, [CODE], clock=lambda: self.now)
        self.calls = []

    def send(self, *args):
        self.bot.handle(event(*args), lambda method, fields, **files: self.calls.append((method, fields, files)))

    def test_first_code_only_private_chat_and_all_buttons(self):
        self.send(1, '/iphone')
        self.send(2, '/start ' + 'x' * 20)
        self.send(3, 'iphone')
        self.assertNotIn('relay.example.org', str(self.calls))
        self.assertNotIn('reply_markup', str(self.calls))
        self.send(4, '/start ' + CODE)
        method, payload, files = self.calls[-1]
        self.assertEqual(method, 'sendPhoto')
        self.assertEqual(qr_grid(self, files['photo']), bot.share.qr_matrix(self.links['AA']))
        self.assertIn(self.links['AA'], payload['caption'])
        self.assertTrue(payload['protect_content'])
        self.assertEqual(payload['caption_entities'][0]['type'], 'code')
        menu = payload['reply_markup']['inline_keyboard'][-4:]
        self.assertEqual(menu, bot.dialog('ru')['menu'])
        for index, key in enumerate([k for row in menu for k in row], 5):
            self.send(index, key['callback_data'])
            self.assertEqual(self.calls[-2][0], 'answerCallbackQuery')
            response, body, _ = self.calls[-1]
            self.assertEqual(response, 'sendPhoto' if key['callback_data'] in ('desktop', 'android', 'iphone')
                             else 'sendMessage')
            if key['callback_data'] == 'country':
                self.assertEqual(body['reply_markup']['inline_keyboard'][0][1]['callback_data'], 'country:BB')
        self.send(11, 'country:BB')
        self.assertEqual(qr_grid(self, self.calls[-1][2]['photo']), bot.share.qr_matrix(self.links['BB']))
        self.assertNotIn(self.links['AA'], str(self.calls[-1]))
        self.assertNotIn('raw.githubusercontent', str(self.calls))
        self.assertNotIn('<no-name>', str(self.calls))
        self.assertNotIn(CODE, str(self.calls))
        self.assertNotIn('parse_mode', str(self.calls))

    def test_expiry_duplicate_and_revocation(self):
        self.send(1, '/start ' + CODE)
        self.send(1, '/start ' + CODE)
        self.assertEqual(len(self.calls), 1)
        self.send(2, '/start ' + CODE, 222)
        self.assertNotIn('reply_markup', self.calls[-1][1])
        self.assertNotIn(CODE, str(vars(self.bot)))
        self.assertTrue(all(isinstance(tag, bytes) for tag in self.bot._rates))
        self.bot.revoke(CODE)
        self.send(3, '/start ' + CODE)
        self.send(4, 'iphone')
        self.assertEqual([x[0] for x in self.calls].count('sendPhoto'), 1)
        self.now += 8 * 3600
        self.send(5, '/start ' + CODE)
        self.assertFalse(self.bot._servers)
        self.assertFalse(self.bot._rates)

    def test_limit_has_no_reset_at_minute_boundary(self):
        self.now += 59
        for number in range(bot.LIMIT):
            self.send(number + 1, '/help')
        self.now += 1
        self.send(100, '/help')
        self.assertEqual(len(self.calls), bot.LIMIT)
        self.send(101, '/help', 222)
        self.assertEqual(len(self.calls), bot.LIMIT + 1)
        self.now += 59
        self.send(102, '/help')
        self.assertEqual(len(self.calls), bot.LIMIT + 2)

    def test_poll_stops_on_a_stuck_offset(self):
        calls = []
        def api(method, fields):
            calls.append(method)
            if len(calls) > 1:
                self.fail('polling the same malformed batch')
            return [{'update_id': False}]
        with self.assertRaises(bot.BotError):
            self.bot.poll(api)
        self.assertFalse(self.bot._servers)

    def test_stop_even_when_rate_limited(self):
        self.send(1, '/start ' + CODE)
        for n in range(2, 20):
            self.send(n, '/help')
        self.assertEqual(len(self.calls), bot.LIMIT)
        self.send(20, '/help', 222)
        self.assertEqual(len(self.calls), bot.LIMIT + 1)
        self.send(21, '/stop')
        self.now += 60
        self.send(22, '/start ' + CODE)
        self.assertNotIn('reply_markup', self.calls[-1][1])

    def test_old_code_queued_before_session_cannot_claim_an_invitation(self):
        queued = event(1, '/start ' + CODE)
        queued['message']['date'] -= 3600
        self.bot.handle(queued, lambda method, *_a, **_kw: self.calls.append(method))
        self.assertNotIn('sendPhoto', self.calls)
        self.send(2, '/start ' + CODE, 222)
        self.assertEqual(self.calls[-1][0], 'sendPhoto')

    def test_revoke_or_expire_during_button_ack_blocks_delivery(self):
        for action in ('revoke', 'expire'):
            session = bot.FamilyBot(self.links, [CODE], clock=lambda: self.now)
            session.handle(event(1, '/start ' + CODE), lambda *a, **kw: None)
            def acknowledge(method, *args, **kwargs):
                self.assertEqual(method, 'answerCallbackQuery')
                if action == 'revoke':
                    session.revoke(CODE)
                else:
                    self.now += 8 * 3600
            session.handle(event(2, 'iphone'), acknowledge)

    def test_a_long_link_is_still_scannable_without_overflowing_the_caption(self):
        long_link = bot.family_links.encode(parse_link(
            'trojan://' + 'x' * 940 + '@relay.example.org:443?sni=relay.example.org'))
        self.bot = bot.FamilyBot({'AA': long_link}, [CODE])
        self.send(1, '/start ' + CODE)
        method, payload, files = self.calls[-1]
        self.assertEqual(method, 'sendPhoto')
        self.assertLessEqual(len(payload['caption']), 1024)
        self.assertEqual(qr_grid(self, files['photo']), bot.share.qr_matrix(long_link))

    def test_malformed_forwarded_groups_and_mismatched_sender(self):
        group = event(2, '/start ' + CODE)
        group['message']['chat']['type'] = 'supergroup'
        forwarded = event(3, '/start ' + CODE)
        forwarded['message']['forward_origin'] = {}
        forged = event(4, 'country:AA')
        forged['callback_query']['message']['chat']['id'] = 9999
        for item in [None, [], {'update_id': True}, group, forwarded, forged, event(5, '/start ' + 'a' * 200),
                     event(6, '/start ' + CODE, True), event(7, 'country:../'), event(8, '<b>unsafe</b>')]:
            self.bot.handle(item, lambda *a, **kw: self.fail('unexpected Telegram request'))
        self.send(9, '/iphone')
        self.assertNotIn('reply_markup', self.calls[-1][1])

    def test_only_user_selected_family_links_and_unique_codes(self):
        for nodes, codes in [({}, [CODE]), (self.links, []), (self.links, ['12345']), (self.links, [CODE, CODE]),
                             ({'AA': 'https://example.org/'}, [CODE]), ({'AA': server() + '\n'}, [CODE]),
                             ({'..': server()}, [CODE]), ({'AA': server() + 'x' * 3000}, [CODE])]:
            with self.assertRaises((ValueError, UnblockError)):
                bot.FamilyBot(nodes, codes)

    def test_poll_offsets_cleanup_and_no_cross_session_grant(self):
        offsets = []

        def api(method, fields, **files):
            if method == 'getUpdates':
                offsets.append(fields['offset'])
                self.assertEqual(fields['allowed_updates'], ['message', 'callback_query'])
                self.assertEqual(fields['timeout'], 20)
                if len(offsets) == 1:
                    return [event(5, '/start ' + CODE), event(5, '/start ' + CODE), event(6, 'android')]
                raise KeyboardInterrupt
            self.calls.append(method)

        with self.assertRaises(KeyboardInterrupt):
            self.bot.poll(api)
        self.assertEqual(offsets, [0, 7])
        self.assertEqual(self.calls, ['sendPhoto', 'answerCallbackQuery', 'sendPhoto'])
        self.assertFalse(self.bot._invites)
        self.assertFalse(self.bot._servers)
        self.send(7, '/iphone')
        self.assertEqual(len(self.calls), 3)


class Response(io.BytesIO):
    def __init__(self, value, code=200):
        super().__init__(value if isinstance(value, bytes) else json.dumps(value).encode())
        self.code = code


class ApiTests(unittest.TestCase):
    def test_no_retry_after_grant_revoked_during_flood_wait(self):
        grants = [True]
        reply = Response(dict(ok=False, parameters=dict(retry_after=2)), 429)
        with patch.object(request.OpenerDirector, 'open', return_value=reply) as post:
            api = bot.BotAPI(TOKEN, opener=request.OpenerDirector(), sleep=lambda _delay: grants.clear())
            api('sendPhoto', dict(chat_id=101), photo=b'PNG', permitted=lambda: bool(grants))
            self.assertEqual(post.call_count, 1)

    def test_http_retry_after_and_bounded_5xx(self):
        delays = []
        replies = [Response(dict(ok=False, parameters=dict(retry_after=3)), 429),
                   Response(b'Bad gateway', 502), Response(dict(ok=True, result=[]))]
        with patch.object(request.OpenerDirector, 'open', side_effect=replies) as post:
            api = bot.BotAPI(TOKEN, opener=request.OpenerDirector(), sleep=delays.append)
            self.assertEqual(api('getUpdates', dict(timeout=20)), [])
            self.assertEqual(post.call_count, 3)
        self.assertEqual(delays, [3, 2])
        self.assertTrue(all(response.closed for response in replies))
        for status, expected in [(503, 3), (401, 1), (403, 1), (429, 1)]:
            responses = [Response(dict(ok=False, parameters=dict(retry_after=999999)), status) for _ in range(expected)]
            with patch.object(request.OpenerDirector, 'open', side_effect=responses) as post:
                with self.assertRaises(bot.BotError):
                    api('sendMessage', {})
                self.assertEqual(post.call_count, expected)
                self.assertTrue(all(response.closed for response in responses))

    def test_error_redaction_size_timeout_and_multipart(self):
        data = Response(b'[' * 600000)
        with patch.object(request.OpenerDirector, 'open', side_effect=[data, TimeoutError(TOKEN),
                          Response(dict(ok=True, result=True))]) as post:
            api = bot.BotAPI(TOKEN, opener=request.OpenerDirector())
            for _ in range(2):
                with self.assertRaises(bot.BotError) as caught:
                    api('sendMessage', {})
                self.assertNotIn(TOKEN, str(caught.exception))
                self.assertIsNone(caught.exception.__context__)
            self.assertTrue(data.closed)
            api('sendPhoto', dict(chat_id=101, caption='Привет', protect_content=True), photo=b'PNG')
            req = post.call_args.args[0]
            self.assertIn('multipart/form-data', req.get_header('Content-type'))
            self.assertIn(b'name="photo"; filename="vpn.png"', req.data)
            self.assertIn('Привет'.encode(), req.data)
            self.assertNotIn(TOKEN.encode(), req.data)

    def test_only_the_configured_local_proxy_and_no_redirects(self):
        for proxy in ['', 'http://remote.example.org:8080']:
            with patch.object(request, 'getproxies', return_value={'https': proxy}), self.assertRaises(bot.BotError):
                bot.BotAPI(TOKEN)
        with (patch.object(request, 'getproxies', return_value={'https': 'http://127.0.0.1:8899'}),
              patch.object(request, 'proxy_bypass', return_value=False) as bypass,
              patch.object(request.HTTPSHandler, 'https_open', return_value=None) as transport):
            api = bot.BotAPI(TOKEN)
            with self.assertRaises((bot.BotError, error.URLError)):
                api('sendMessage', {})
            self.assertEqual(transport.call_args.args[0].host, '127.0.0.1:8899')
            bypass.return_value = True
            transport.reset_mock()
            with self.assertRaises(bot.BotError):
                api('sendMessage', {})
            transport.assert_not_called()
        self.assertIsNone(bot._NoRedirect().redirect_request(None))

    def test_no_default_start_password_storage_and_cli_poll(self):
        out = io.StringIO()
        vault = bot.passwords.MemoryVault()
        with (patch.object(bot.passwords, 'open_vault', return_value=vault) as store,
              patch.object(bot, 'BotAPI') as network, redirect_stdout(out), redirect_stderr(out),
              patch.object(bot.getpass, 'getpass', side_effect=[TOKEN, 'AA ' + server(), '', CODE, ''])):
            self.assertEqual(bot.main([]), 0)
            store.assert_not_called()
            self.assertEqual(bot.main(['save']), 0)
            network.assert_not_called()
            self.assertEqual(store.call_args.args, ('os',))
            self.assertTrue(vault.get(bot.VAULT_REF).matches(TOKEN))
            network.return_value.side_effect = [[event(1, '/start ' + CODE)], True, KeyboardInterrupt]
            self.assertEqual(bot.main(['run']), 0)
            self.assertEqual([c.args[0] for c in network.return_value.call_args_list], ['getUpdates', 'sendPhoto', 'getUpdates'])
            self.assertEqual(bot.main(['forget']), 0)
            self.assertIsNone(vault.state(bot.VAULT_REF))
            self.assertEqual(bot.main(['run']), 1)
        for private in [TOKEN, CODE, 'relay.example.org', '<no-name>']:
            self.assertNotIn(private, out.getvalue())
