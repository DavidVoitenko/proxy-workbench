"""Schema checks for every n8n workflow file we ship (idea 203).

n8n itself is not installed here, so these rules encode what the current n8n
import accepts for the built-in nodes the files use: required node fields, the
node versions, the number of outputs per node, valid connections, and the
safety settings the guides promise. A negative case per rule proves the
checker can fail.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
import re
import unittest
from uuid import UUID

ROOT = Path(__file__).resolve().parents[2]
DOCS_AUTO = ROOT / 'docs' / 'automation'
WORKFLOWS = (
    DOCS_AUTO / 'n8n-proxy-workflow.json',
    ROOT / 'integrations' / 'n8n' / 'examples' / 'private-check.json',
    ROOT / 'integrations' / 'n8n' / 'examples' / 'private-find.json',
)
COMMUNITY = 'n8n-nodes-proxy-workbench.'

# type: (allowed typeVersion values, number of outputs)
KNOWN = {
    'n8n-nodes-base.manualTrigger': ({1}, 1),
    'n8n-nodes-base.httpRequest': ({4.2}, 1),
    'n8n-nodes-base.if': ({2.2}, 2),
    'n8n-nodes-base.set': ({3.4}, 1),
    'n8n-nodes-base.noOp': ({1}, 1),
    'n8n-nodes-base.wait': ({1.1}, 1),
    'n8n-nodes-base.stopAndError': ({1}, 0),
    'n8n-nodes-base.stickyNote': ({1}, 0),
    COMMUNITY + 'proxyWorkbenchChecks': ({1}, 1),
}
TRIGGERS = {'n8n-nodes-base.manualTrigger'}
NOTES = {'n8n-nodes-base.stickyNote'}
TOP_KEYS = {'name', 'active', 'settings', 'nodes', 'connections', 'pinData', 'meta', 'tags', 'id', 'versionId'}
NODE_REQUIRED = {'id', 'name', 'type', 'typeVersion', 'position', 'parameters'}
NODE_OPTIONAL = {'retryOnFail', 'disabled', 'notes', 'onError', 'alwaysOutputData', 'executeOnce'}
LOOPBACK_LITERAL_URL = re.compile(r'^http://127\.0\.0\.1:(\d{1,5})(?:/[\w./-]*)?$')
LOOPBACK_EXPR_URL = re.compile(r"^=\{\{ 'http://127\.0\.0\.1:' \+ [$\w'().]+(?: \+ '/[\w./-]*')? \}\}$")
USERINFO_URL = re.compile(r'://[^/\s:@]+:[^/\s@]+@')


def _is_loopback_url(value):
    if not isinstance(value, str):
        return False
    literal = LOOPBACK_LITERAL_URL.fullmatch(value)
    if literal:
        return 1 <= int(literal.group(1)) <= 65535
    return bool(LOOPBACK_EXPR_URL.fullmatch(value))


def _is_uuid(value):
    try:
        return str(UUID(value)) == value.lower()
    except (AttributeError, ValueError):
        return False


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from _strings(item)


def validate(doc):
    """Return a list of problems. An empty list means the file is acceptable."""
    problems = []
    add = problems.append
    if not isinstance(doc, dict):
        return ['top level is not an object']
    for key in ('name', 'nodes', 'connections', 'settings', 'active'):
        if key not in doc:
            add(f'missing {key}')
    if problems:
        return problems
    if set(doc) - TOP_KEYS:
        add(f'unknown top-level keys {sorted(set(doc) - TOP_KEYS)}')
    if not isinstance(doc['name'], str) or not doc['name'].strip():
        add('empty workflow name')
    if doc['active'] is not False:
        add('workflow must import inactive')
    settings = doc['settings']
    if settings.get('executionOrder') != 'v1':
        add('executionOrder must be v1')
    for key in ('saveDataErrorExecution', 'saveDataSuccessExecution'):
        if settings.get(key) != 'none':
            add(f'{key} must be none')
    for key in ('saveManualExecutions', 'saveExecutionProgress'):
        if settings.get(key) is not False:
            add(f'{key} must be false')

    nodes = doc['nodes']
    if not isinstance(nodes, list) or not nodes:
        return problems + ['nodes must be a non-empty list']
    names, ids, by_name = [], [], {}
    for node in nodes:
        if not isinstance(node, dict) or NODE_REQUIRED - set(node):
            add(f'node misses fields: {node.get("name") if isinstance(node, dict) else node!r}')
            continue
        label = node['name']
        extra = set(node) - NODE_REQUIRED - NODE_OPTIONAL
        if extra:
            add(f'{label}: unexpected fields {sorted(extra)}')
        names.append(label)
        ids.append(node['id'])
        by_name[label] = node
        if not isinstance(label, str) or not label.strip():
            add('node with empty name')
        if not _is_uuid(node['id']):
            add(f'{label}: id is not a UUID')
        position = node['position']
        if (not isinstance(position, list) or len(position) != 2
                or not all(isinstance(p, (int, float)) and not isinstance(p, bool) for p in position)):
            add(f'{label}: position must be two numbers')
        if not isinstance(node['parameters'], dict):
            add(f'{label}: parameters must be an object')
            continue
        if node.get('retryOnFail'):
            add(f'{label}: Retry On Fail must stay off')
        if node['type'] not in KNOWN:
            add(f'{label}: unknown node type {node["type"]}')
            continue
        versions, _ = KNOWN[node['type']]
        if node['typeVersion'] not in versions:
            add(f'{label}: typeVersion {node["typeVersion"]} is not one of {sorted(versions)}')
        _validate_parameters(node, add)
    if len(names) != len(set(names)):
        add('node names are not unique')
    if len(ids) != len(set(ids)):
        add('node ids are not unique')

    conns = doc['connections']
    if not isinstance(conns, dict):
        return problems + ['connections must be an object']
    for source, outputs in conns.items():
        if source not in by_name:
            add(f'connection from unknown node {source}')
            continue
        count = KNOWN.get(by_name[source]['type'], (None, 1))[1]
        if set(outputs) != {'main'}:
            add(f'{source}: only main connections are expected')
            continue
        if len(outputs['main']) > count:
            add(f'{source}: uses output {len(outputs["main"]) - 1} but has {count}')
        for branch in outputs['main']:
            for link in branch:
                if set(link) != {'node', 'type', 'index'} or link['type'] != 'main' or link['index'] != 0:
                    add(f'{source}: malformed connection {link}')
                elif link['node'] not in by_name:
                    add(f'{source}: connects to unknown node {link["node"]}')
                elif by_name[link['node']]['type'] in TRIGGERS | NOTES:
                    add(f'{source}: connects into {link["node"]}, which takes no input')

    triggers = [n['name'] for n in by_name.values() if n['type'] in TRIGGERS]
    if len(triggers) != 1:
        add(f'expected exactly one trigger, found {triggers}')
    else:
        seen, stack = set(), list(triggers)
        while stack:
            current = stack.pop()
            if current in seen:
                continue
            seen.add(current)
            for branch in conns.get(current, {}).get('main', []):
                stack.extend(link['node'] for link in branch if link.get('node') in by_name)
        for name, node in by_name.items():
            if node['type'] not in NOTES and name not in seen:
                add(f'{name}: cannot be reached from the trigger')

    text = json.dumps(doc)
    if USERINFO_URL.search(text):
        add('a URL carries a user name and password')
    if re.search(r'Bearer\s', text):
        add('a bearer token is stored in the file')
    for label, node in by_name.items():
        if 'credentials' in node:
            add(f'{label}: must not carry credentials')
    for string in _strings(doc):
        if string.startswith('=') and string.count('{{') != string.count('}}'):
            add(f'unbalanced expression: {string[:60]}')
        for referenced in re.findall(r"\$\('([^']+)'\)", string):
            if referenced not in by_name:
                add(f'expression points at unknown node {referenced}')
    return problems


def _validate_parameters(node, add):
    label, kind, params = node['name'], node['type'], node['parameters']
    if kind == 'n8n-nodes-base.httpRequest':
        if params.get('method') != 'GET':
            add(f'{label}: only GET is expected')
        if params.get('authentication') != 'none':
            add(f'{label}: authentication must be none')
        url = params.get('url')
        if not isinstance(url, str) or not url.strip():
            add(f'{label}: url is empty')
        options = params.get('options', {})
        if options.get('allowUnauthorizedCerts') is not False:
            add(f'{label}: TLS checks must stay on')
        try:
            follow = options['redirect']['redirect']['followRedirects']
        except (KeyError, TypeError):
            follow = None
        if follow is not False:
            add(f'{label}: redirects must be off, in options.redirect.redirect.followRedirects')
        timeout = options.get('timeout')
        if not isinstance(timeout, int) or not 1000 <= timeout <= 60000:
            add(f'{label}: timeout must be 1000 to 60000 ms')
        if 'proxy' in options and not _is_loopback_url(options['proxy']):
            add(f'{label}: proxy must be a loopback address')
        if 'response' in options:
            response = options['response'].get('response', {})
            if set(response) - {'fullResponse', 'neverError', 'responseFormat'}:
                add(f'{label}: unknown response options')
        if 'proxy' not in options and not _is_loopback_url(url):
            add(f'{label}: a request without a proxy may only call the local gateway')
    elif kind == 'n8n-nodes-base.if':
        block = params.get('conditions', {})
        if block.get('options', {}).get('version') != 2:
            add(f'{label}: IF 2.2 needs conditions.options.version 2')
        if block.get('combinator') not in ('and', 'or') or not block.get('conditions'):
            add(f'{label}: conditions are incomplete')
        for condition in block.get('conditions', []):
            operator = condition.get('operator', {})
            if not _is_uuid(condition.get('id')) or not {'type', 'operation'} <= set(operator):
                add(f'{label}: malformed condition')
            if 'leftValue' not in condition or 'rightValue' not in condition:
                add(f'{label}: condition needs leftValue and rightValue')
    elif kind == 'n8n-nodes-base.set':
        rows = params.get('assignments', {}).get('assignments')
        if not rows:
            add(f'{label}: no assignments')
        for row in rows or ():
            if not _is_uuid(row.get('id')) or not row.get('name') or row.get('type') not in ('string', 'number', 'boolean'):
                add(f'{label}: malformed assignment {row}')
            if 'value' not in row:
                add(f'{label}: assignment without value')
    elif kind == 'n8n-nodes-base.stopAndError':
        if params.get('errorType') != 'errorMessage':
            add(f'{label}: errorType must be errorMessage')
        message = params.get('errorMessage')
        if not isinstance(message, str) or not message.strip():
            add(f'{label}: the error needs a message')
    elif kind == 'n8n-nodes-base.stickyNote':
        if not isinstance(params.get('content'), str) or not params['content'].strip():
            add(f'{label}: the note is empty')
    elif kind == 'n8n-nodes-base.wait':
        if params.get('resume') != 'timeInterval' or not isinstance(params.get('amount'), int):
            add(f'{label}: wait needs a fixed interval')


class WorkflowSchema(unittest.TestCase):
    def load(self, path):
        return json.loads(path.read_text(encoding='utf-8'))

    def test_every_shipped_workflow_passes_the_schema(self):
        for path in WORKFLOWS:
            with self.subTest(path.name):
                self.assertEqual(validate(self.load(path)), [])

    def test_the_example_has_one_settings_node_and_visible_stops(self):
        doc = self.load(WORKFLOWS[0])
        types = [n['type'] for n in doc['nodes']]
        self.assertEqual(types.count('n8n-nodes-base.set'), 1)
        self.assertEqual(types.count('n8n-nodes-base.stopAndError'), 2)
        stop_error = next(n for n in doc['nodes'] if n['name'] == 'Stop: refused or failed')
        self.assertIn("($json.statusCode ?? 'unknown')", stop_error['parameters']['errorMessage'])
        # Neither HTTP node keeps its own copy of the port or the page address.
        for node in doc['nodes']:
            if node['type'] == 'n8n-nodes-base.httpRequest':
                text = json.dumps(node['parameters'])
                self.assertNotIn('8899', text)
                self.assertNotIn('example.org', text)

    def test_the_checker_rejects_broken_files(self):
        good = self.load(WORKFLOWS[0])

        def broken(edit):
            doc = copy.deepcopy(good)
            edit(doc)
            return validate(doc)

        def node(doc, name):
            return next(n for n in doc['nodes'] if n['name'] == name)

        cases = {
            'old if version': lambda d: node(d, 'Response is 2xx').update(typeVersion=1),
            'unknown node type': lambda d: node(d, 'Page fetched').update(type='n8n-nodes-base.noop'),
            'missing parameters': lambda d: node(d, 'Page fetched').pop('parameters'),
            'duplicate name': lambda d: node(d, 'Page fetched').update(name='Settings'),
            'bad id': lambda d: node(d, 'Settings').update(id='not-a-uuid'),
            'third output on IF': lambda d: d['connections']['Response is 2xx']['main'].append([]),
            'dangling connection': lambda d: d['connections']['Settings']['main'][0][0].update(node='Nowhere'),
            'unreachable node': lambda d: d['connections'].pop('Settings'),
            'retries on': lambda d: node(d, 'Fetch page via proxy').update(retryOnFail=True),
            'tls checks off': lambda d: node(d, 'Fetch page via proxy')['parameters']['options'].update(allowUnauthorizedCerts=True),
            'redirects on': lambda d: node(d, 'Fetch page via proxy')['parameters']['options']['redirect']['redirect'].update(followRedirects=True),
            'flat redirect option': lambda d: node(d, 'Fetch page via proxy')['parameters']['options'].update(redirect={'followRedirects': False}),
            'remote proxy': lambda d: node(d, 'Fetch page via proxy')['parameters']['options'].update(proxy='http://203.0.113.5:8899'),
            'password in proxy': lambda d: node(d, 'Fetch page via proxy')['parameters']['options'].update(proxy='http://workbench:secret@127.0.0.1:8899'),
            'credentials attached': lambda d: node(d, 'Fetch page via proxy').update(credentials={'httpBasicAuth': {'id': '1'}}),
            'expression names missing node': lambda d: node(d, 'Fetch page via proxy')['parameters'].update(url="={{ $('Gone').first().json.pageUrl }}"),
            'unbalanced expression': lambda d: node(d, 'Fetch page via proxy')['parameters'].update(url="={{ $json.pageUrl "),
            'stop without errorType': lambda d: node(d, 'Stop: no proxies')['parameters'].pop('errorType'),
            'stop without message': lambda d: node(d, 'Stop: no proxies')['parameters'].update(errorMessage=' '),
            'active workflow': lambda d: d.update(active=True),
            'history saved': lambda d: d['settings'].update(saveDataSuccessExecution='all'),
            'if without version 2': lambda d: node(d, 'Response is 2xx')['parameters']['conditions']['options'].update(version=1),
            'set without type': lambda d: node(d, 'Settings')['parameters']['assignments']['assignments'][0].pop('type'),
            'unproxied remote with response options': lambda d: node(d, 'Fetch page via proxy')['parameters']['options'].pop('proxy'),
            'loopback userinfo bypass': lambda d: node(d, 'Fetch page via proxy')['parameters']['options'].update(proxy='http://127.0.0.1:8899@evil.example'),
            'loopback expression bypass': lambda d: node(d, 'Fetch page via proxy')['parameters']['options'].update(proxy="={{ 'http://127.0.0.1:' + $('Settings').first().json.gatewayPort + '@evil.example' }}"),
        }
        for label, edit in cases.items():
            with self.subTest(label):
                self.assertTrue(broken(edit), f'{label} was accepted')


class WorkflowGuides(unittest.TestCase):
    """The guide is three steps, in both languages, and names what the file has."""

    SECTIONS = (('n8n-proxy-workflow.md', '## Three steps'), ('n8n-proxy-workflow.ru.md', '## Три шага'))

    def section(self, name, heading):
        text = (DOCS_AUTO / name).read_text(encoding='utf-8')
        self.assertEqual(text.count(heading + '\n'), 1, name)
        body = text.split(heading + '\n', 1)[1]
        return text, body.split('\n## ', 1)[0]

    def test_exactly_three_numbered_steps(self):
        for name, heading in self.SECTIONS:
            with self.subTest(name):
                _, body = self.section(name, heading)
                self.assertEqual(re.findall(r'^(\d+)\. ', body, re.M), ['1', '2', '3'])
                self.assertIn('n8n-proxy-workflow.json', body)
                self.assertIn('Settings', body)
                self.assertIn('Import from File', body)

    def test_guide_matches_the_file(self):
        doc = json.loads(WORKFLOWS[0].read_text(encoding='utf-8'))
        node_names = {n['name'] for n in doc['nodes']}
        for name, heading in self.SECTIONS:
            with self.subTest(name):
                text, _ = self.section(name, heading)
                for label in ('Manual start', 'Settings', 'Check gateway status', 'Gateway has proxies',
                              'Fetch page via proxy', 'Response is 2xx', 'Page fetched', 'Stop: no proxies',
                              'Stop: refused or failed'):
                    self.assertIn(label, node_names)
                    self.assertIn(label, text)
                self.assertNotIn('both HTTP Request nodes', text)
                self.assertNotIn('в обоих узлах', text)

    def test_password_advice_matches_n8n_two(self):
        for name, _ in self.SECTIONS:
            with self.subTest(name):
                text = (DOCS_AUTO / name).read_text(encoding='utf-8')
                self.assertIn('N8N_BLOCK_ENV_ACCESS_IN_NODE', text)
                self.assertIn('Proxy Workbench Gateway API', text)
                self.assertNotIn('inject the password privately through n8n environment variables', text)
                self.assertNotIn('через секретные переменные окружения', text)


if __name__ == '__main__':
    unittest.main()
