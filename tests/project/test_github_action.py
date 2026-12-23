"""action.yml checks a list with the program of this repository. Proxy and page are on the loopback interface."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.request import ProxyHandler, build_opener


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'packaging' / 'action' / 'check_list.py'
ACTION = (ROOT / 'action.yml').read_text(encoding='utf-8')
EXAMPLES = ROOT / 'examples' / 'github-action'


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        self.answer(b'the right page')

    def answer(self, body):
        self.send_response(200)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Proxy(Page):
    def do_GET(self):
        with build_opener(ProxyHandler({})).open(self.path, timeout=5) as response:
            self.answer(response.read())


class Forger(Page):
    def do_GET(self):
        self.answer(b'an advertisement')


class CheckList(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.page, self.proxy, self.forger = (self.serve(kind) for kind in (Page, Proxy, Forger))

    def serve(self, kind):
        server = ThreadingHTTPServer(('127.0.0.1', 0), kind)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server.server_port

    def run_script(self, text, **settings):
        (self.folder / 'list.txt').write_text(text, encoding='utf-8')
        values = dict(LIST='list.txt', URL=f'http://127.0.0.1:{self.page}/', CONTAINS='right', PROTOCOL='http', SAMPLE='500',
                      WORKERS='4', TIMEOUT='3', MINUTES='1', MIN_WORKING='1', ALLOW_PRIVATE='true',
                      WORKING_FILE='out/working.txt', BADGE_FILE='out/badge.json') | settings
        for name in ('output', 'summary'):
            (self.folder / name).unlink(missing_ok=True)
        done = subprocess.run([sys.executable, str(SCRIPT)], cwd=self.folder, capture_output=True, text=True, encoding='utf-8',
                              timeout=90, env=os.environ | {f'PW_{name}': value for name, value in values.items()}
                              | dict(GITHUB_OUTPUT=str(self.folder / 'output'), GITHUB_STEP_SUMMARY=str(self.folder / 'summary')))
        return done

    def outputs(self):
        return dict(line.split('=', 1) for line in (self.folder / 'output').read_text(encoding='utf-8').splitlines())

    def test_a_list_is_counted_and_the_working_ones_are_written(self):
        text = (f'\ufeff# my list\n127.0.0.1:{self.proxy}\nhttp://127.0.0.1:{self.forger}\nhttp://127.0.0.1:1 # dead\n'
                f'127.0.0.1:{self.proxy} NL\n\nname:secret@127.0.0.1:80\nnot an address\n')
        done = self.run_script(text)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.outputs(), dict(total='3', checked='3', working='1', share='33.3'))
        self.assertEqual((self.folder / 'out/working.txt').read_text(), f'http://127.0.0.1:{self.proxy}\n')
        badge = json.loads((self.folder / 'out/badge.json').read_text(encoding='utf-8'))
        self.assertEqual(badge.keys(), {'schemaVersion', 'label', 'message', 'color'})
        self.assertRegex(badge['message'], r'^1 of 3 answered · \d{4}-\d\d-\d\d$')
        summary = (self.folder / 'summary').read_text(encoding='utf-8')
        self.assertIn('| Lines that are not an address | 2 |', summary)
        # A public log shows numbers only: no address, no password.
        self.assertNotRegex(done.stdout + done.stderr + summary, r'127\.0\.0\.1|secret')

    def test_too_few_working_ones_fail_the_step_and_still_leave_the_numbers(self):
        done = self.run_script(f'127.0.0.1:{self.forger}\n', MIN_WORKING='1')
        self.assertEqual(done.returncode, 1)
        self.assertIn('::error::0 proxies answered, the workflow asks for 1.', done.stdout)
        self.assertEqual(self.outputs()['working'], '0')
        self.assertEqual(self.run_script(f'127.0.0.1:{self.forger}\n', MIN_WORKING='0').returncode, 0)

    def test_a_long_list_is_sampled_and_the_summary_says_so(self):
        text = ''.join(f'127.0.0.1:{port}\n' for port in range(1, 9))
        self.assertEqual(self.run_script(text, SAMPLE='3', MIN_WORKING='0').returncode, 0)
        self.assertEqual((self.outputs()['total'], self.outputs()['checked']), ('8', '3'))
        self.assertIn('3 addresses were chosen at random', (self.folder / 'summary').read_text(encoding='utf-8'))

    def test_wrong_settings_are_named_and_nothing_is_reported(self):
        good = f'127.0.0.1:{self.proxy}\n'
        for text, settings, words in (
                (good, dict(PROTOCOL='ftp'), 'protocol must be one of'), (good, dict(LIST='missing.txt'), 'cannot be read'),
                (good, dict(LIST=' '), 'names no file'), ('nothing\n', {}, 'no addresses'),
                (good, dict(WORKERS='900'), 'workers must be a number from 1 to 128'), (good, dict(ALLOW_PRIVATE='maybe'), 'allow-private'),
                (good, dict(URL='ftp://example.com/'), '::error::'), (good, dict(ALLOW_PRIVATE='false'), 'set allow-private to true')):
            with self.subTest(settings=settings, text=text):
                done = self.run_script(text, **settings)
                self.assertNotEqual(done.returncode, 0)
                self.assertIn(words, done.stdout + done.stderr)
                self.assertFalse((self.folder / 'output').exists())


class Description(unittest.TestCase):
    def test_every_input_reaches_the_script_and_every_output_comes_from_it(self):
        inputs = set(re.findall(r'^  ([a-z-]+):$', ACTION[ACTION.index('inputs:'):ACTION.index('outputs:')], re.MULTILINE))
        passed = dict(re.findall(r'^        PW_([A-Z_]+): \$\{\{ inputs\.([a-z-]+) \}\}$', ACTION, re.MULTILINE))
        self.assertEqual(set(passed.values()), inputs)
        self.assertEqual({name.lower().replace('_', '-') for name in passed}, inputs)
        script = SCRIPT.read_text(encoding='utf-8')
        for name in passed:
            self.assertRegex(script, rf"'(?:PW_)?{name}'")
        self.assertEqual(set(re.findall(r'steps\.check\.outputs\.(\w+)', ACTION)), {'total', 'checked', 'working', 'share'})
        # An expression inside a command would let the text of an input run as a command.
        self.assertNotIn('${{', ACTION[ACTION.index('      run: |'):])

    def test_the_guides_name_every_input_and_the_examples_only_real_ones(self):
        inputs = set(re.findall(r'^  ([a-z-]+):$', ACTION[ACTION.index('inputs:'):ACTION.index('outputs:')], re.MULTILINE))
        for page in ('github-action.md', 'github-action.ru.md'):
            text = (ROOT / 'docs' / 'automation' / page).read_text(encoding='utf-8')
            self.assertEqual(set(re.findall(r'^\| `([a-z-]+)` \|', text, re.MULTILINE)), inputs, page)
        for path in EXAMPLES.glob('*.yml'):
            block = re.search(r'uses: DavidVoitenko/proxy-workbench@\S+\n +with:\n((?: {10}.+\n?)+)', path.read_text(encoding='utf-8'))
            self.assertLessEqual(set(re.findall(r'^ {10}([a-z-]+):', block[1], re.MULTILINE)), inputs, path.name)


if __name__ == '__main__':
    unittest.main()
