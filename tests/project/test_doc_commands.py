"""Every command, address and code block of the guides fits the present program.

The commands go to the real parsers in a process of their own that can neither connect, nor start a program,
nor write outside a temporary folder (tests/support/doc_commands.py). Nothing of a command is carried out.
"""
from __future__ import annotations

import ast
import functools
import importlib
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import namedtuple
from pathlib import Path
from urllib.parse import parse_qs

from tests.support.doc_blocks import UNKNOWN, blocks, commands, spans

ROOT = Path(__file__).resolve().parents[2]
SHELLS = {'sh', 'bash', 'zsh', 'shell', 'console', 'powershell'}
#: Names, options and pieces in the prose are checked here as well.
MAIN = ('README.md', 'docs/program/all-tools*.md', 'docs/automation/*.md', 'docs/gateway/*.md', 'examples/**/*.md')
#: Here the code blocks are checked. Pages for the work on the program itself (docs/development) stay out.
ALL = (*MAIN, 'docs/*.md', 'docs/start/*.md', 'docs/vpn/*.md', 'docs/proxies/*.md', 'docs/program/*.md', 'docs/phone/*.md',
       'integrations/**/*.md')
#: Scripts of the separate gallery repository, which our repository keeps as a template.
ELSEWHERE = {'packaging/review_pr.py': 'packaging/gallery_repository/review_pr.py',
             'packaging/gitea_review.py': 'packaging/gallery_repository/gitea_review.py'}
#: Options of other programs that our guides name in the prose.
FOREIGN = set('''
    --all-proxy --all-proxy-passwd --conf-path --build --data-urlencode --force-recreate --proxy-password
'''.split())
#: These say nothing about their words before the settings of the reader are there: the word has to be in the source.
SILENT = {('proxy_workbench.vpn_udp', '--serve-once'): 'proxy_workbench/vpn/udp.py'}
#: The guide of the completion shows words that are typed only by half.
HALF = {'docs/automation/completion.md'}

Job = namedtuple('Job', 'place words prose borrowed')


def pages(patterns):
    return sorted({path for pattern in patterns for path in ROOT.glob(pattern)})


def text_of(path):
    return path.read_text(encoding='utf-8')


@functools.cache
def page_blocks(patterns):
    """(place, block, commands) for every different block. A translation repeats the block of the first page."""
    found, seen = [], set()
    for path in pages(patterns):
        name, known = path.relative_to(ROOT).as_posix(), {}
        for block in blocks(text_of(path), name):
            parts = commands(block.text, first=block.line, powershell=block.lang == 'powershell',
                             known=known) if block.lang in SHELLS else []
            if (block.lang, block.text) not in seen:
                seen.add((block.lang, block.text))
                found.append((f'{name}:{block.line}', block, parts))
    return found


def ours(words):
    """The words of our program, module or script as [kind, name, ...], or None for another program."""
    words = list(words)
    while words and (words[0] == 'env' or re.match(r'\w+=', words[0])):
        words.pop(0)
    if not words:
        return None
    first = words[0].replace('\\', '/').rsplit('/', 1)[-1].removesuffix('.exe')
    if first in ('proxy-workbench', 'run.sh') and not words[0].startswith('/etc/'):
        return ['program', 'proxy-workbench', *words[1:]]
    for index, word in enumerate(words[:-1]):
        if word == '-m' and re.fullmatch(r'proxy_workbench(\.\w+)*', words[index + 1]):
            name, rest = words[index + 1], words[index + 2:]
            return ['program', 'proxy-workbench', *rest] if name == 'proxy_workbench' else ['module', name, *rest]
    if re.fullmatch(r'python[\d.]*|py', first) or first.startswith(UNKNOWN):
        index = 1
        while index < len(words) and re.fullmatch(r'-(?:[A-Za-z]|\d[\d.]*)+', words[index]) and words[index] != '-c':
            index += 1
        if index < len(words) and words[index].endswith('.py'):
            return ['script', words[index].replace('\\', '/'), *words[index + 1:]]
    return None


def script_of(name, page):
    """The file of our repository behind python some/where/name.py, '' for a file of the reader."""
    name = ELSEWHERE.get(name.removeprefix('./'), name.removeprefix('./'))
    if not name.startswith('/') and (ROOT / page).parent.joinpath(name).is_file():
        return os.path.relpath((ROOT / page).parent / name, ROOT)
    parts = name.split('/')
    # A place from the root is on the computer of the reader. Nobody looks for it on this one: /root/ is closed on Linux.
    for start in range(name.startswith('/'), len(parts)):
        rest = '/'.join(parts[start:])
        if (ROOT / rest).is_file():
            return rest
    same = [path for path in scripts() if path.rsplit('/', 1)[-1] == parts[-1]]
    if len(parts) > 1 and same and UNKNOWN not in name and not name.startswith('/'):
        raise AssertionError(f'{name} is not in the repository, there is {", ".join(same)}')
    return same[0] if len(same) == 1 and len(parts) == 1 else ''


@functools.cache
def scripts():
    return [path.relative_to(ROOT).as_posix() for top in ('packaging', 'integrations', 'examples', 'proxy_workbench')
            for path in (ROOT / top).rglob('*.py')]


GAP = re.compile('\x00([^\x00]*)\x00')
CAPITALS = re.compile(r'\b(?:[A-Z][A-Z0-9]*_)*(?:SHA256|SHA|DIGEST|HEX|REVISION|ID|REVIEW|IPV4|IPS|PORT|TOKEN\d?)\b')
#: What stands for <port>, "$PORT" or PORT_ID, by the name of the gap and of the option before it.
SAMPLES = (('sha|digest|hash|hex|review|approval|nonce|confirm', 'a' * 64), ('utc|deadline', '2099-01-01T00:00:00Z'),
           ('until|since', '4102444800'), ('port|revision|second|count|want|limit', '1'), ('ipv4|ips', '192.0.2.1'),
           ('url|origin', 'https://example.com'))
#: If the name does not help, every gap gets one of these. The parser needs to accept only one of them.
GUESSES = (None, 'x', '1', 'a' * 64, 'a' * 32, 'job-0123456789abcdef', '2099-01-01', 'http://127.0.0.1:1', '/tmp/x')


def filled(words, guess=None, capitals=False):
    out = []
    for index, word in enumerate(words):
        before = words[index - 1] if index > 2 else ''

        def fill(match):
            name = (match[match.lastindex or 0] + ' ' + before).lower()
            return guess or next((value for names, value in SAMPLES if re.search(names, name)), 'x1')
        word = GAP.sub(fill, word) if index > 1 else word
        out.append(CAPITALS.sub(fill, word) if capitals and index > 1 else word)
    return out


def plain(words):
    """[--option VALUE ...] of a usage line means the option with its value. In --title "..." the dots are the value."""
    out = []
    for index, word in enumerate(words):
        if word.strip('[]') in ('...', '…') and not words[index - 1].startswith('--') or word in ('[', ']'):
            continue
        word = re.sub(r'^\[(?=.)|(?<=[^\[\]])\]$', '', word)
        out.append(UNKNOWN * 2 if word in ('...', '…') else word)
    return out


def ask(jobs):
    """The answers of the parsers, in the order of the jobs."""
    with tempfile.TemporaryDirectory() as folder:
        done = subprocess.run([sys.executable, '-B', '-m', 'tests.support.doc_commands', folder], cwd=ROOT, text=True,
                              encoding='utf-8', capture_output=True, input=''.join(json.dumps(words) + '\n' for words in jobs))
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    if len(answers) != len(jobs):
        raise AssertionError(f'the checker stopped at {jobs[len(answers)]}: {done.stderr[-2000:]}')
    return answers


def refused(jobs):
    """The commands that no parser takes, with its words."""
    first = [filled(plain(job.words)) for job in jobs]
    second, bad = [], []
    for job, words, answer in zip(jobs, first, ask(first)):
        if answer['state'] != 'wrong' or job.borrowed:
            continue
        tries = [filled(plain(job.words), guess, capitals) for capitals in (False, True) for guess in GUESSES]
        tries = [words for index, words in enumerate(tries) if words != first and words not in tries[:index]]
        if job.prose:
            # A piece of prose may leave out what is required. Its command and its options have to be in the help.
            bare = plain(job.words)
            cut = next((index for index, word in enumerate(bare) if index > 1 and word.startswith('-')), len(bare))
            tries.append([*bare[:cut], '--help'])
            while cut > 2 and not re.fullmatch('[a-z-]+', bare[cut - 1]):
                cut -= 1  # a file or a value, not a command
                tries.append([*bare[:cut], '--help'])
        second.append((job, answer, tries))
    answers = iter(ask([words for *_, tries in second for words in tries]))
    for job, answer, tries in second:
        given = [next(answers) for _ in tries]
        options = {word.partition('=')[0] for word in plain(job.words)[2:] if re.match('--?[A-Za-z]', word)}
        if not any(item['state'] != 'wrong' and options <= set(item['options']) if '--help' in words else item['state'] != 'wrong'
                   for item, words in zip(given, tries)):
            words = ' '.join(job.words[1:]).replace(UNKNOWN, '%')
            bad.append(f'{job.place} {words}\n    {answer["text"]} {answer["said"][-300:]}')
    return bad


def none_of(case, bad, what='the page and the program differ'):
    if bad:
        case.fail(f'{what}:\n' + '\n'.join(bad))


def is_container(words):
    """The entry points of the containers are never started, not even for a look at their words."""
    return any(re.search(r'container', word) for word in words[1:2])


class Reader(unittest.TestCase):
    def words(self, text, **options):
        return [item.words for item in commands(text, **options)]

    def test_shell(self):
        self.assertEqual(self.words('a "b c" \\\n  d # no\nx=1; e "$x" \'$x\' > out.txt 2>&1 | f <name> && g\n'),
                         [['a', 'b c', 'd'], ['e', '1', '$x'], ['f', '\x00name\x00'], ['g']])
        self.assertEqual(self.words('id=$(ask "$URL" | jq .id)\nset -- --id "$id" b\nrun "$@" c\nl=(x \'y z\')\nrun "${l[@]}"\n'),
                         [['ask', '\x00URL\x00'], ['jq', '.id'], ['run', '--id', '\x00\x00', 'b', 'c'], ['run', 'x', 'y z']])
        self.assertEqual(self.words('both() {\n  run --fast "$@"\n}\nboth --a\n'), [['both', '--a'], ['run', '--fast', '--a']])
        here, after = commands("python - <<'PY'\nprint('a; b')\nPY\nnext\n")
        self.assertEqual((here.words, here.stdin, after.words, after.line), (['python', '-'], "print('a; b')\n", ['next'], 4))

    def test_powershell(self):
        self.assertEqual(self.words("$p = 'C:\\a b'\n$all = @(\n '--x', $p,\n '--y'\n)\nrun @all `\n --z (Join-Path $p 'c')\n",
                                    powershell=True), [['run', '--x', 'C:\\a b', '--y', '--z', '\x00\x00']])

    def test_blocks_and_pieces(self):
        text = 'Use `run --a` now.\n\n1. Then\n   ```sh\n   run\n     b\n   ```\n\n~~~\n```\n~~~\nand `b\nc`\n'
        self.assertEqual([(item.line, item.lang, item.text) for item in blocks(text)], [(5, 'sh', 'run\n  b\n'), (10, '', '```\n')])
        self.assertEqual(spans(text), [(1, 'run --a'), (12, 'b c')])

    @unittest.skipIf(os.name == 'nt', 'the guard of the checker is written for POSIX')
    def test_wrong_words_are_found_and_nothing_is_done(self):
        program = ['program', 'proxy-workbench']
        answers = ask([[*program, *words] for words in (
            ['run', '--want', '5'], ['run', '--wannt', '5'], ['source', 'list'], ['source', 'lst'], ['tools', 'on', 'git'],
            ['tools', 'onn'], ['serve', '--port', '1'], ['gui', '--port', '1'], ['run', '--lan'])])
        self.assertEqual([item['state'] for item in answers],
                         ['ok', 'wrong', 'ok', 'wrong', 'ok', 'wrong', 'ok', 'ok', 'wrong'])


@unittest.skipIf(os.name == 'nt', 'the guard of the checker is written for POSIX')
class Commands(unittest.TestCase):
    def test_the_parsers_take_every_command(self):
        jobs, wrong, seen = [], [], set()

        def add(place, page, words, prose, borrowed=False):
            found = ours(words)
            if not found or is_container(found) or (prose, *found) in seen:
                return
            if tuple(found[1:]) in SILENT:
                self.assertIn(repr(found[2]), text_of(ROOT / SILENT[tuple(found[1:])]))
                return
            seen.add((prose, *found))
            if found[0] == 'script':
                try:
                    found[1] = script_of(found[1], page)
                except AssertionError as exc:
                    wrong.append(f'{place} {exc}')
                    return
                if not found[1]:
                    return
            jobs.append(Job(place, found, prose, borrowed))

        for _, block, parts in page_blocks(ALL):
            for item in parts:
                add(f'{block.path}:{item.line}', block.path, item.words, False, item.borrowed)
        for path in pages(MAIN):
            page = path.relative_to(ROOT).as_posix()
            for line, piece in spans(text_of(path)) if page not in HALF else ():
                if re.search(r'proxy-workbench |-m proxy_workbench|\.py ', piece):
                    for item in commands(piece):
                        if not any(word.startswith('@') for word in item.words):
                            add(f'{page}:{line}', page, item.words, True)
        self.assertGreater(len(jobs), 700)
        none_of(self, wrong + refused(jobs))

    def test_the_words_in_the_settings_of_an_assistant(self):
        """{"command": ..., "args": [...]} of MCP and similar JSON."""
        jobs = []

        def walk(value, place):
            if isinstance(value, dict):
                if isinstance(value.get('command'), str) and isinstance(value.get('args'), list):
                    found = ours([value['command'], *value['args']])
                    if found:
                        jobs.append(Job(place, found, False, False))
                value = list(value.values())
            for item in value if isinstance(value, list) else ():
                walk(item, place)

        for place, block, _ in page_blocks(ALL):
            if block.lang == 'json':
                walk(json.loads(block.text), place)
        self.assertGreater(len(jobs), 2)
        none_of(self, refused(jobs))


class Blocks(unittest.TestCase):
    def test_json_yaml_and_python_can_be_read(self):
        try:
            import yaml
        except ImportError:
            yaml = None
        bad = []
        for place, block, parts in page_blocks(ALL):
            try:
                if block.lang == 'json':
                    json.loads(block.text)
                elif block.lang in ('yaml', 'yml') and yaml:
                    list(yaml.compose_all(block.text))
                for line, code in self.python(block, parts):
                    bad += [f'{block.path}:{line} {problem}' for problem in problems_of(code)]
            except (ValueError, SyntaxError) as exc:
                bad.append(f'{place} {exc}')
            except Exception as exc:
                if yaml is None or not isinstance(exc, yaml.YAMLError):
                    raise
                bad.append(f'{place} {exc}')
        none_of(self, bad)

    @staticmethod
    def python(block, parts):
        if block.lang in ('python', 'py'):
            yield block.line, block.text
        for item in parts:
            if item.words and re.fullmatch(r'(?:.*/)?(?:python[\d.]*|py)', item.words[0]):
                if '-c' in item.words[:-1]:
                    yield item.line, item.words[item.words.index('-c') + 1]
                if item.stdin:
                    yield item.line, item.stdin

    @unittest.skipUnless(shutil.which('bash') and os.name != 'nt', 'needs bash')
    def test_shell_blocks_can_be_read(self):
        def bash(text):
            return subprocess.run(['bash', '-n'], input=text, text=True, capture_output=True, encoding='utf-8')

        # A <gap> is for the reader, the shell would take it for a file.
        found = [(place, re.sub(r'<(?=\w)[^<>\n]*(?<! )>', 'gap', block.text)) for place, block, _ in page_blocks(ALL)
                 if block.lang in ('sh', 'bash')]
        self.assertGreater(len(found), 300)
        # All at once first: one start of bash instead of hundreds.
        if bash(''.join(f'page() {{\n:\n{text}\n}}\n' for _, text in found)).returncode:
            none_of(self, [f'{place} {done.stderr.strip()}' for place, text in found if (done := bash(text)).returncode])

    @unittest.skipUnless(shutil.which('node'), 'needs Node.js')
    def test_javascript_can_be_read(self):
        found = [(place, block.text, True) for place, block, _ in page_blocks(ALL) if block.lang in ('js', 'javascript')]
        found += [(path.name, text_of(path), path.suffix == '.mjs') for path in pages(('examples/**/*.mjs', 'examples/**/*.cjs'))]
        self.assertGreater(len(found), 8)
        reader = '''const vm = require('node:vm'); const bad = [];
            for (const [place, text, module] of JSON.parse(require('node:fs').readFileSync(0, 'utf8'))) {
              try { module ? new vm.SourceTextModule(text) : new vm.Script('(async () => {' + text + '\\n})'); }
              catch (error) { bad.push(place + ' ' + error); }
            }
            console.log(JSON.stringify(bad));'''
        done = subprocess.run(['node', '--no-warnings', '--experimental-vm-modules', '-e', reader], input=json.dumps(found), text=True,
                              capture_output=True, encoding='utf-8')
        self.assertEqual(done.returncode, 0, done.stderr[-1000:])
        none_of(self, json.loads(done.stdout))

    def test_files_of_the_examples_can_be_read(self):
        try:
            import yaml
        except ImportError:
            yaml = None
        for path in pages(('examples/**/*',)):
            with self.subTest(path.name):
                if path.suffix in ('.json', '.ipynb'):
                    json.loads(text_of(path))
                elif path.suffix in ('.yml', '.yaml') and yaml:
                    list(yaml.compose_all(text_of(path)))
                elif path.suffix == '.py':
                    self.assertEqual(list(problems_of(text_of(path))), [])


def problems_of(code):
    """Names that our package does not have and calls that it does not take."""
    tree = compile(code, '<page>', 'exec', ast.PyCF_ONLY_AST | ast.PyCF_ALLOW_TOP_LEVEL_AWAIT)
    known = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and re.fullmatch(r'proxy_workbench(\..*)?', node.module or ''):
            for name in node.names:
                try:
                    module = importlib.import_module(node.module)
                    value = getattr(module, name.name, None)
                    known[name.asname or name.name] = value if value is not None else importlib.import_module(
                        f'{node.module}.{name.name}')
                except ImportError as exc:
                    yield f'from {node.module} import {name.name}: {exc}'
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        called, value = node.func, None
        if isinstance(called, ast.Name):
            value = known.get(called.id)
        elif isinstance(called, ast.Attribute) and isinstance(called.value, ast.Name) and called.value.id in known:
            value = getattr(known[called.value.id], called.attr, None)
            if value is None:
                yield f'{ast.unparse(called)} is not there'
        if (not callable(value) or any(isinstance(item, ast.Starred) for item in node.args)
                or any(item.arg is None for item in node.keywords)):
            continue
        try:
            shape = inspect.signature(value)
        except (TypeError, ValueError):
            continue
        try:
            shape.bind(*node.args, **{item.arg: item for item in node.keywords})
        except TypeError as exc:
            yield f'{ast.unparse(called)}(): {exc}'


class Names(unittest.TestCase):
    def test_addresses_and_filters_of_the_api(self):
        from proxy_workbench.web.api import query as old_query
        from proxy_workbench.web.api.legacy import ENDPOINTS
        from proxy_workbench.web.api.v1 import allowed_methods, match_route

        def path_of(text):
            text = re.sub(r'\{\{?[^{}/]*\}\}?|<[^<>/]*>|\$\{[^{}]*\}|\$\w+|:\w+(?=/|$)|\.\.\.|…', 'abc', text)
            return '/'.join('abc' if re.fullmatch('[A-Z][A-Z0-9_]*', part) else part for part in text.split('/')).rstrip('/')

        bad, count = [], 0
        for path in [*pages(ALL), *pages(('examples/**/*.http', 'examples/**/*.mjs', 'examples/**/*.py', 'docs/automation/*.json'))]:
            name, text = path.relative_to(ROOT).as_posix(), text_of(path)
            for match in re.finditer(r'(?:\b(GET|POST|PUT|PATCH|DELETE) `?(?:\{\{host\}\}|https?://[^/\s]+)?)?(?<![\w/.])(?:https?://(?:127'
                                     r'\.0\.0\.1|localhost)(?::\d+)?)?(/v1/[^\s?#`"\'\\)|\]»,;*]+)(?:\?([\w=&%{}$:?.,+-]+))?', text):
                method, address, query = match[1], path_of(match[2].rstrip('.:')), match[3] or ''
                count += 1
                allowed = allowed_methods(address)
                place = f'{name}:{text.count(chr(10), 0, match.start()) + 1} {method or ""} {match[2]}'
                if not allowed or method and method not in allowed:
                    if not address.startswith(('/v1/models', '/v1/chat')):   # the API of an AI service
                        bad.append(f'{place}: {allowed or "no such address"}')
                    continue
                fields = {field.name for way in allowed for field in match_route(way, address)[0].query}
                names = set(parse_qs(re.sub(r'\$\{[^{}]*\}|\$\w+', '1', query), keep_blank_values=True))
                if names - fields:
                    bad.append(f'{place}: no filter {sorted(names - fields)}')
            for match in re.finditer(r'(?:127\.0\.0\.1|localhost):8765(/[\w-]+)(?:\?([\w=&%.,+-]+))?', text):
                if match[1] in ('/v1', '/api'):
                    continue
                count += 1
                place = f'{name}:{text.count(chr(10), 0, match.start()) + 1} {match[1]}'
                if match[1] not in ENDPOINTS:
                    bad.append(f'{place}: no such address')
                elif match[2]:
                    try:
                        old_query.parse_query(match[2].rstrip('.,'))
                    except ValueError as exc:
                        bad.append(f'{place}: {exc}')
        self.assertGreater(count, 150)
        none_of(self, bad)

    def test_addresses_of_the_window(self):
        """/api/... of the program in the browser. /api/v3/... belongs to a provider."""
        source = '\n'.join(text_of(path) for path in (ROOT / 'proxy_workbench').rglob('*.py'))
        bad, count = [], 0
        for path in pages(ALL):
            for name in sorted(set(re.findall(r'(?<![\w.])/api/(?!v\d)[a-z][a-z0-9/-]*[a-z0-9](?![\w.])', text_of(path)))):
                count += 1
                # PersonalDesk.handle() gets the last word of /api/personal/... by itself.
                if name not in source and not (name.startswith('/api/personal/') and f"'{name[14:]}'" in source):
                    bad.append(f'{path.relative_to(ROOT).as_posix()} {name}')
        self.assertGreater(count, 50)
        none_of(self, bad)

    def test_options_in_the_text(self):
        ours_, bad = set(FOREIGN), []
        for top in ('proxy_workbench', 'packaging', 'integrations', 'examples', 'tests'):
            for path in (ROOT / top).rglob('*'):
                if path.suffix in ('.py', '.js', '.cjs', '.mjs', '.sh', '.yml', '.yaml') and path.stat().st_size < 800_000:
                    ours_.update(re.findall(r'--[a-z][a-z0-9-]+', text_of(path)))
        for path in pages(MAIN):
            page = path.relative_to(ROOT).as_posix()
            for line, piece in spans(text_of(path)) if page not in HALF else ():
                if re.match(r'(?:proxy-workbench|python|--)', piece):
                    bad += [f'{page}:{line} {option}' for option in re.findall(r'(?<![\w-])--[a-z][a-z0-9-]+', piece)
                            if option not in ours_ and not option.endswith('-')]
        none_of(self, bad, 'no such option, and an option of another program belongs to FOREIGN')

    def test_all_standalone_converters_are_in_both_guides(self):
        scripts = sorted(path.name for path in (ROOT / 'examples/converters').glob('*.py'))
        for guide in ('export-formats.md', 'export-formats.ru.md'):
            with self.subTest(guide=guide):
                text = text_of(ROOT / 'docs/proxies' / guide)
                names = re.findall(r'^python examples/converters/([\w_]+\.py) proxies\.txt$', text, re.M)
                self.assertCountEqual(names, scripts)

    def test_files_and_tests_in_the_commands(self):
        bad = []
        for _, block, parts in page_blocks(ALL):
            for item in parts:
                place = f'{block.path}:{item.line}'
                for word in item.words[1:]:
                    word = word.removeprefix('./')
                    if re.fullmatch(r'(?:compose[\w.-]*\.yml|(?:examples|packaging|integrations|native)/[\w./-]+\.\w+)', word):
                        if not (ROOT / word).exists() and word not in ELSEWHERE:
                            bad.append(f'{place} no file {word}')
                if 'unittest' in item.words:
                    bad += [f'{place} no test {word}' for word in item.words if word.startswith('tests.') and not test_there(word)]
        none_of(self, bad)

    def test_services_of_docker_compose(self):
        try:
            import yaml
        except ImportError:
            self.skipTest('needs PyYAML')
        bad, count = [], 0
        for _, block, parts in page_blocks(ALL):
            for item in parts:
                words = item.words
                if words[:2] != ['docker', 'compose'] or any(UNKNOWN in word for word in words[:6]):
                    continue
                files = [words[at + 1] for at, word in enumerate(words[:-1]) if word in ('-f', '--file')] or ['compose.yml']
                if not all((ROOT / name).is_file() for name in files):
                    continue
                parsed = [yaml.safe_load(text_of(ROOT / name)) for name in files]
                services = {name: service for doc in parsed for name, service in doc.get('services', {}).items()}
                profiles = {name for service in services.values() for name in service.get('profiles', ())}
                bad += [f'{block.path}:{item.line} no profile {words[at + 1]}' for at, word in enumerate(words[:-1])
                        if word == '--profile' and words[at + 1] not in profiles]
                verb = next((at for at, word in enumerate(words) if word in ('run', 'exec', 'logs', 'stop')), None)
                if verb is not None:
                    name = next((word for word in words[verb + 1:] if not word.startswith('-')), None)
                    count += 1
                    if name not in services:
                        bad.append(f'{block.path}:{item.line} no service {name}')
        self.assertGreater(count, 5)
        none_of(self, bad)

    def test_variables_and_words_of_the_containers(self):
        code = ''.join(text_of(path) for top, end in (('proxy_workbench', '*.py'), ('tests', '*.py'), ('packaging', '*.py'), ('.', '*.yml'),
                                                      ('integrations', '*.py'), ('integrations', '*.y*ml'), ('native', '*.sh'))
                       for path in ((ROOT / top).glob(end) if top == '.' else (ROOT / top).rglob(end)))
        # Settings of one family are put together from a common beginning: _PREFIX + 'CHECK_PORTS'.
        beginnings = set(re.findall(r"'((?:PROXY_WORKBENCH|PW|PWB)_(?:[A-Z0-9]+_)*)'", code))
        bad = []
        for path in pages(ALL):
            for name in sorted(set(re.findall(r'\b(?:PROXY_WORKBENCH|PW|PWB)_[A-Z0-9_]*[A-Z0-9]\b', text_of(path)))):
                if name not in code and not any(name.startswith(start) and f"'{name[len(start):]}'" in code for start in beginnings):
                    bad.append(f'{path.relative_to(ROOT).as_posix()} {name}')
        none_of(self, bad)
        container = text_of(ROOT / 'proxy_workbench/vpn/container.py')
        for _, block, parts in page_blocks(ALL):
            for item in parts:
                if 'proxy_workbench.vpn.container' in item.words:
                    for word in item.words[item.words.index('proxy_workbench.vpn.container') + 1:]:
                        self.assertIn(f"'{word}'", container, f'{block.path}:{item.line}')

    def test_what_is_released_is_not_called_source_only(self):
        """"After 3.2.0, from source" sent people with an installed 4.6 to the sources."""
        from proxy_workbench.base.branding import PRODUCT_VERSION
        major, minor = map(int, PRODUCT_VERSION.split('.')[:2])
        bad = []
        for path in pages((*ALL, 'docs/program/*.md')):
            for number, line in enumerate(text_of(path).splitlines(), 1):
                for found in re.finditer(r'(?:[Aa]fter|[Пп]осле) (\d+)\.(\d+)\.\d+,? (?:\(?from source|in the source|in new|из исх|в исх)'
                                         r'|(?:source|development) checkout after (\d+)\.(\d+)|рабочей ветке после (\d+)\.(\d+)', line):
                    named = tuple(int(part) for part in found.groups() if part)
                    # The line about the last release stays true until the next one is out.
                    if named < (major, minor - 1):
                        bad.append(f'{path.relative_to(ROOT).as_posix()}:{number} {found[0]}')
        none_of(self, bad, 'write "Since <the next version>"')

    def test_tools_of_the_mcp_server(self):
        source = text_of(ROOT / 'proxy_workbench/integrations/mcp/status.py')
        tools = set(re.findall(r'@server\.tool\((?:[^()]|\([^()]*\))*\)\s+(?:async )?def (\w+)', source))
        guide = text_of(ROOT / 'docs/automation/mcp-status.md')
        self.assertGreater(len(tools), 10)
        self.assertEqual(sorted(name for name in tools if f'`{name}' not in guide), [], 'a tool is not in the guide')


@functools.cache
def test_there(name):
    """tests.folder.test_file.Class.test_name is in the tree. The file is read, not imported."""
    parts = name.split('.')
    for length in range(len(parts), 0, -1):
        path = ROOT.joinpath(*parts[:length])
        if path.with_suffix('.py').is_file():
            rest, body = parts[length:], ast.parse(text_of(path.with_suffix('.py'))).body
            if not rest:
                return True
            found = next((node for node in body if getattr(node, 'name', '') == rest[0]), None)
            return found is not None and (len(rest) == 1 or bool(found.bases)
                                          or any(getattr(node, 'name', '') == rest[1] for node in found.body))
    return ROOT.joinpath(*parts).is_dir()


test_there.__test__ = False


if __name__ == '__main__':
    unittest.main()
