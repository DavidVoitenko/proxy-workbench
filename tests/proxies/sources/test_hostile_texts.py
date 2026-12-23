"""A megabyte of a hostile text from a stranger is read in seconds, whoever wrote it and wherever it is read.

`re` holds the lock of the interpreter while it searches, so an expression that needs quadratic time stops
the page, the proxies and the watch over the VPN together. The texts are read in a process of its own: with
such an expression they would take hours, and a test cannot interrupt it either.
"""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import time
import unittest

SIZE = 1_000_000
ROOT = Path(__file__).resolve().parents[3]


def repeated(head, unit, tail=''):
    return head + unit * (SIZE // len(unit)) + tail


def subscriptions():
    from proxy_workbench.unblock.nodes import formats

    entry = '- {type: vless, server: a.example, port: 1, uuid: a, network: ws, %s}\n'
    peer = '[Interface]\nPrivateKey=a\nAddress=1.1.1.1\n%s\n[Peer]\nPublicKey=a\nEndpoint=a.example:1\n%s'
    hop = '{"outbounds": [{"type": "hysteria2", "server": "a.example", "password": "a", "hop_interval": "%s"}]}'
    # Ten lists, each with ten copies of the one before: a short text with a number of 100,000,000 parts.
    aliases = 'x:\n  a0: &a0 [1, 1, 1, 1, 1, 1, 1, 1, 1, 1]\n' + ''.join(
        f'  a{n}: &a{n} [{", ".join([f"*a{n - 1}"] * 10)}]\n' for n in range(1, 8))
    shared = {'text': '"' + 'a' * (SIZE // 2) + '"', 'list': '[' + 'a,' * (SIZE // 4) + ']'}
    for name, text in {
            'spaces behind a dash': repeated('- ', ' '), 'spaces behind a brace': repeated('- {', ' '),
            'digits without a unit': hop % ('1' * SIZE), 'colons in brackets': peer % (repeated('DNS=[', ':'), ''),
            'repeated DNS lines': peer % ('DNS=1.1.1.1111111\n' * (SIZE // 18), ''),
            'repeated networks': peer % ('', 'AllowedIPs=1.1.1.1/32\n' * (SIZE // 22)),
            'aliases in a number': aliases + 'proxies:\n' + entry % 'smux: {max-streams: *a7}',
            'one long text for all': f'x: &v {shared["text"]}\nproxies:\n' + entry % 'sni: *v, tls: true' * 9000,
            'one long name for all': f'x: &v {shared["text"]}\nproxies:\n' + entry % 'name: *v' * 9000,
            'one long list for all': f'x: &v {shared["list"]}\nproxies:\n' + entry % 'alpn: *v, tls: true' * 9000,
            'one name for all': '\n'.join(f'vless://a{n}@a.example:1#n' for n in range(5000))}.items():
        yield name, formats.parse, text


def pasted():
    from proxy_workbench.unblock.nodes import formats

    def line(text):
        return (text + '\n') * (SIZE // len(text))
    for name, text in {
            'empty lines': '\n' * SIZE, 'empty rows of a table': repeated('', ';;;;\n'),
            'spaces in a line': line('x' + ' ' * 1000 + 'y'), 'quotes in a line': line('"' * 1000 + 'x'),
            'kinds in a line': line('http:' * 200), 'a line of kinds': repeated('', 'http:', ' x'),
            'kinds before a label': repeated('', 'http:', ';port:80'), 'commas': repeated('port:', ',', 'x')}.items():
        yield name, formats.split_plain, text


def public_lists():
    from proxy_workbench.proxies.sources import (
        collection_inputs, adapters as source_adapters, desk_imports as source_desk_imports,
        literals as source_literals,
    )

    def page(kind):
        return lambda text: source_adapters.parse_page(text.encode(), {'kind': 'line', 'config': {'legacy_kind': kind}})
    yield 'spaces behind an address', collection_inputs.loose_addresses, repeated('1.2.3.4', ' ', 'x')
    yield 'spaces before a note', page('http'), repeated('1.2.3.4:80', ' ', 'x#')
    yield 'open tags', page('text'), repeated('', '<')
    yield 'digits before a letter', source_desk_imports.parse_document, ('- ' + '1' * 60_000 + 'x\n') * 16
    for name, text in {'open scripts': repeated('', '<script>'), 'broken scripts': repeated('', '<script ', '</script>'),
                       'spaces in a script': repeated('<script>Proxy()', ' ', 'x</script>')}.items():
        yield name, source_literals.decode_html_literals, text


class HostileTexts(unittest.TestCase):
    def read(self, group):
        try:
            done = subprocess.run([sys.executable, '-m', 'tests.proxies.sources.test_hostile_texts', group.__name__], cwd=ROOT,
                                  capture_output=True, text=True, timeout=120)
        except subprocess.TimeoutExpired as exc:
            self.fail(f'still reading: {str(exc.stdout)[-60:]}')
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = [line.rpartition(' ') for line in done.stdout.splitlines() if line[-1:].isdigit()]
        self.assertEqual(len(rows), len(list(group())))
        self.assertEqual([name for name, _, seconds in rows if float(seconds) > 8], [])

    def test_subscriptions(self):
        self.read(subscriptions)

    def test_pasted_proxies(self):
        self.read(pasted)

    def test_public_lists(self):
        self.read(public_lists)


if __name__ == '__main__':
    from proxy_workbench.unblock.nodes.model import UnblockError

    for title, parse, body in globals()[sys.argv[1]]():
        print(title, flush=True)
        begin = time.process_time()
        try:
            parse(body)
        except UnblockError as error:
            assert error.code == 'nothing_recognized', error.code
        print(title, round(time.process_time() - begin, 2), flush=True)
