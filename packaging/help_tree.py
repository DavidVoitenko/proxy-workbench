"""Write the help tree and the list of all messages into the guides, in every language.

The tree lives in frontend/app/help-tree-data.js: which device, what do you see, which network, one step. The program
draws it on "How it works". This tool writes the same tree into docs/start/it-does-not-work.*.md, as links and
<details> that need no JavaScript, and every message into docs/start/messages.*.md. The app for Android shows it without
internet from native/android-vpn/help_tree.json, which this tool writes too.

The words of a message come from the program itself (frontend/app, proxy_workbench/ui/i18n, native/android-vpn/res), so a
guide cannot name a button or a message differently. Without an option the tool only compares, --write brings the pages up to date.
"""
import argparse
import ast
import html
import json
from pathlib import Path
import re
from runpy import run_path
import sys


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'frontend' / 'app' / 'help-tree-data.js'
#: Which messages of the phone belong to a step, and under "open" the screen of the phone app that the step leads to.
ANDROID = ROOT / 'packaging' / 'help_tree_android.json'
PHONE = ROOT / 'native' / 'android-vpn' / 'help_tree.json'
IPHONE = ROOT / 'packaging' / 'help_tree_iphone.json'
STARTUP = ROOT / 'proxy_workbench' / 'base' / 'startup_help.py'
RES = ROOT / 'native' / 'android-vpn' / 'res'
START = ROOT / 'docs' / 'start'
BEGIN = '<!-- help-tree: written by packaging/help_tree.py -->'
END = '<!-- /help-tree -->'
STRING = re.compile(r'<string name="([^"]+)"[^>]*>(.*?)</string>', re.S)
FAILURE = re.compile(r'workspace\.failure\.(\w+)\.title')
#: What a message of the program is, by its name. Everything of this kind needs a step or a place among the calm states.
COMPUTER_MESSAGES = re.compile(r'(?:workspace\.unblock\.(?:err|cable\.err|entry\.c|phase|ev|why)\.\w+|error\.\w+|tray\.notice\w+)')
ANDROID_MESSAGES = re.compile(r'(?:trouble|error|apk)_\w+|\w+_err_\w+|health_msg_\w+')


def escape_md(text):
    return re.sub(r'([\\`*_\[\]|~])', r'\\\1', html.escape(text, quote=False))


def full(key):
    return 'workspace.unblock.' + key[1:] if key.startswith('~') else key


def tree():
    text = DATA.read_text(encoding='utf-8')
    return json.loads(text[text.index('const HELP_TREE = ') + len('const HELP_TREE = '):text.rindex(';')])


def page(stem, language):
    return START / (stem + ('' if language == 'en' else '.' + language) + '.md')


def head(path, field):
    front = path.read_text(encoding='utf-8').split('---', 2)[1]
    return json.loads(re.search(rf'^{field}: *(".*")$', front, re.M)[1])


def android_strings(language):
    folder = RES / ('values' + {'en': '', 'id': '-in', 'zh-CN': '-zh'}.get(language, '-' + language))
    found = {}
    for path in sorted(folder.glob('*.xml')):
        for name, value in STRING.findall(path.read_text(encoding='utf-8')):
            value = re.sub(r'\s+', ' ', html.unescape(value)).strip().strip('"')
            found[name] = re.sub(r'\\(.)', lambda match: ' ' if match[1] == 'n' else match[1], value)
    return found


def startup_messages(language):
    """What the program says when it cannot even start. These few messages speak Russian or English."""
    place = 0 if language == 'ru' else 1

    def said(call):
        text = call.args[place]
        parts = text.values if isinstance(text, ast.JoinedStr) else [text]
        return ''.join(part.value if isinstance(part, ast.Constant) else '…' for part in parts)

    calls = [node for node in ast.walk(ast.parse(STARTUP.read_text(encoding='utf-8')))
             if isinstance(node, ast.Call) and getattr(node.func, 'id', '') == 'Advice']
    return [(said(call.args[1]), said(call.args[2])) for call in sorted(calls, key=lambda node: node.lineno)]


class Words:
    """Every word of the tree in one language."""

    def __init__(self, language, catalogs, data):
        self.language, self.own = language, data['words'][language]
        self.program = catalogs[{'zh-CN': 'zh'}.get(language, language)]
        self.phone, self.phone_english = android_strings(language), android_strings('en')

    def say(self, key, said=''):
        """The text of a message as the program shows it. A changing part becomes three dots."""
        if key.startswith('#'):
            return head(page(key[1:], self.language), 'title')
        if key.startswith('@'):
            return self.own[key[1:]].replace('{said}', self.say(said) if said else '')
        text = self.phone.get(key[1:]) or self.phone_english[key[1:]] if key.startswith('%') else self.program[full(key)]
        return re.sub(r'\{\w+\}|%(?:\d+\$)?[sd]', '…', text)

    def text(self, key):
        return escape_md(self.say(key))

    def guide(self, stem):
        return f'[{self.text("#" + stem)}]({page(stem, self.language).name})'


def fold(words, name, anchor, body):
    return [f'<a id="{anchor}"></a>', '', '<details markdown="1">', f'<summary>{html.escape(name, quote=False)}</summary>', '',
            *body, '', '</details>', '']


def tree_lines(language, words, data, rest):
    """The three questions. `rest` is the part of the page below them, written by hand: two answers stand there."""
    section = lambda anchor: re.search(rf'<a id="{anchor}"></a>.*?^## ([^\n]+)', rest, re.M | re.S)[1].strip()
    step = lambda found: f'{words.text(found["do"])}<br>{words.guide(found["guide"])}'
    lines = [BEGIN, '<a id="tree"></a>', '', f'## {words.text("@title")}', '', f'**{words.text("@device")}**', '']
    for device in data['tree']:
        body = []
        if 'see' in device:
            body = [f'**{words.text("@see")}**', '']
        for seen in device.get('see', ()):
            if seen.get('site'):
                # The bullet about a system that does not open the program says it with the right link.
                name, answer = re.search(r'^- \*\*(.+?)\*\* (.+download-warnings.+)$', rest, re.M).groups()
                body += fold(words, name, seen['id'], [answer])
            elif 'here' in seen:
                body += [f'[{words.text(seen["say"])}](#{seen["here"]})', '']
            elif 'net' in seen:
                answers = [f'- **{words.text(data["nets"][net])}**<br>{step(found)}' for net, found in seen['net'].items()]
                body += fold(words, words.say(seen['say'], seen.get('said')), seen['id'], [f'**{words.text("@net")}**', '', *answers])
            else:
                answer = step(seen['step'])
                if seen['id'] == 'after-vpn':
                    answer += f'<br>[{section("gone")}](#gone)'
                body += fold(words, words.say(seen['say'], seen.get('said')), seen['id'], [answer])
        if device['id'] == 'iphone':
            body = [json.loads(IPHONE.read_text(encoding='utf-8'))[language]]
        body += [f'- {words.guide(stem)}' for stem in device.get('guides', ())]
        if device['id'] in ('computer', 'android'):
            body.append(f'[{words.text("@all")}]({page("messages", language).name}#{device["id"]})')
        while body and not body[-1]:
            body.pop()
        lines += fold(words, words.say(device['name']), device['id'], body)
    return '\n'.join(lines).rstrip('\n') + '\n' + END


def tree_page(language, words, data):
    """The page with the tree brought up to date."""
    text = page('it-does-not-work', language).read_text(encoding='utf-8')
    before, after = text.split(BEGIN, 1)[0], text.split(END, 1)[1]
    return before + tree_lines(language, words, data, after) + after


def messages_page(language, words, data):
    android = json.loads(ANDROID.read_text(encoding='utf-8'))
    other = f'[Русский]({page("messages", "ru").name})' if language == 'en' else f'[English]({page("messages", "en").name})'
    quoted = lambda key: json.dumps(words.say(key), ensure_ascii=False)
    lines = ['---', 'layout: guide', f'lang: {language}', f'title: {quoted("@all")}', f'description: {quoted("@find")}',
             'entrance: both', 'order: 1.7', '---', '', BEGIN, f'# {words.text("@all")}', '', other, '', words.text('@find'), '',
             f'[{words.text("@title")}]({page("it-does-not-work", language).name}#tree)', '']

    def group(anchor, name, answer, rows):
        rows = list(dict.fromkeys(rows))      # Two codes can say the same words.
        return [f'<a id="{anchor}"></a>', '', f'### {name}', '', answer, '', *(f'- {row}' for row in rows), '']

    lines += ['<a id="computer"></a>', '', f'## {words.text("~phone.computer")}', '']
    for entry in data['messages']:
        lines += group(entry['id'], words.text(entry['name']), words.guide(entry['guide']), map(words.text, entry['keys'].split()))
    pair = lambda title, answer: f'**{title}**<br>{answer}'
    codes = [match[0][:-len('.title')] for match in map(FAILURE.fullmatch, words.program) if match]
    lines += group('checks', words.text('alltools.list.title'), words.guide('check-my-list'),
                   [pair(words.text(code + '.title'), words.text(code + '.action')) for code in codes])
    lines += group('window', words.text('workspace.helpErrors.title'), words.guide('it-does-not-work'),
                   [pair(words.text(title), words.text(answer)) for title, answer in data['pairs']])
    lines += group('start', 'Proxy Workbench не запустился' if language == 'ru' else 'Proxy Workbench did not start',
                   words.guide('it-does-not-work'), [pair(*map(escape_md, row)) for row in startup_messages(language)])
    lines += ['<a id="android"></a>', '', f'## {words.text("~devices.android")}', '']
    for entry in data['messages']:
        if entry['id'] in android:
            lines += group('android-' + entry['id'], words.text(entry['name']), words.guide(entry['guide']),
                           [words.text('%' + key) for key in android[entry['id']]])
    return '\n'.join(lines).rstrip('\n') + '\n' + END + '\n'


def gaps(data, english, phone):
    """Messages that the program can show and that lead nowhere."""
    android = json.loads(ANDROID.read_text(encoding='utf-8'))
    known = {full(key) for entry in data['messages'] for key in entry['keys'].split()} | {full(key) for key in data['fine'].split()}
    lost = [key for key in english if COMPUTER_MESSAGES.fullmatch(key) and key not in known]
    kept = {key for group, keys in android.items() if group != 'open' for key in keys}
    return lost + ['%' + key for key in phone if ANDROID_MESSAGES.fullmatch(key) and key not in kept]


def phone_tree(data, catalogs):
    """The tree for the phone app. Words of the phone stay names ("%"), because its own texts say them, all others come along."""
    android = json.loads(ANDROID.read_text(encoding='utf-8'))
    wanted = {'@' + key for key in ('see', 'net', 'device', 'all', 'find', 'guide')} | set(data['nets'].values())

    def step(found, target=None):
        wanted.add(found['do'])
        return {'do': found['do'], 'guide': found['guide'], **({'open': target} if target else {})}

    devices = []
    for device in data['tree']:
        wanted.add(device['name'])
        rows = []
        for seen in device.get('see', ()):
            if seen.get('site'):
                continue        # about a file that does not even open, and only the site can say it
            wanted.update(filter(None, (seen['say'], seen.get('said'))))
            row = {'id': seen['id'], 'say': seen['say'], **({'said': seen['said']} if 'said' in seen else {})}
            target = android['open'].get(seen['id']) if device['id'] == 'android' else None     # the ids of a computer are also names of groups
            if 'here' in seen:
                row['open'] = target
            elif 'net' in seen:
                row['net'] = {net: step(found, (target or {}).get(net)) for net, found in seen['net'].items()}
            else:
                row['step'] = step(seen['step'], target)
            rows.append(row)
        devices.append({'id': device['id'], 'name': device['name'], 'guide': (device.get('guides') or ['it-does-not-work'])[0], 'see': rows})
    groups = []
    for entry in data['messages']:
        if entry['id'] in android:
            wanted.add(entry['name'])
            groups.append({'id': entry['id'], 'name': entry['name'], 'guide': entry['guide'], 'open': android['open'][entry['id']],
                           'keys': android[entry['id']]})
    words = {}
    for language in data['words']:
        say = Words(language, catalogs, data).say
        words[{'zh-CN': 'zh', 'id': 'in'}.get(language, language)] = {
            key: data['words'][language][key[1:]] if key.startswith('@') else say(key) for key in sorted(wanted) if not key.startswith('%')}
    tree = {'tree': devices, 'nets': data['nets'], 'groups': groups, 'words': words}
    return json.dumps(tree, ensure_ascii=False, indent=0, separators=(',', ':')) + '\n'


def pages():
    """Every page with what it should hold."""
    data = tree()
    catalogs = {code: found[0] for code, found in run_path(str(ROOT / 'packaging' / 'locale_coverage.py'))['catalogs']().items()}
    for language in data['words']:
        words = Words(language, catalogs, data)
        yield page('it-does-not-work', language), tree_page(language, words, data)
        yield page('messages', language), messages_page(language, words, data)
    yield PHONE, phone_tree(data, catalogs)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true', help='bring the guides and the copy for the phone up to date')
    options = parser.parse_args(argv)
    stale = []
    for path, text in pages():
        if path.is_file() and path.read_text(encoding='utf-8') == text:
            continue
        stale.append(path.relative_to(ROOT).as_posix())
        if options.write:
            path.write_text(text, encoding='utf-8', newline='\n')
    for name in stale:
        print(('written: ' if options.write else 'out of date: ') + name)
    return int(bool(stale) and not options.write)


if __name__ == '__main__':
    sys.exit(main())
