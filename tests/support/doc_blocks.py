"""Read the code blocks and the shell commands out of our Markdown pages."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

FENCE = re.compile(r'^(?P<indent>[ >]*)(?P<mark>`{3,}|~{3,})[ ]*(?P<lang>[^\n`]*)$')
SPAN = re.compile(r'(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)', re.S)
#: Stands around the name of a part that only the reader knows, such as $port or <name>.
UNKNOWN = '\x00'
#: Stands for "$@" until the arguments of the function are known.
ARGUMENTS = '\x00@\x00'


@dataclass
class Block:
    path: str
    line: int       # the first line of the code
    lang: str
    text: str


@dataclass
class Command:
    line: int
    words: list = field(default_factory=list)
    stdin: str = ''     # the text of a here-document
    function: str = ''  # the shell function that holds this command
    borrowed: bool = False  # "$@" was filled in an earlier block, maybe for something else


def _fences(lines):
    """(first line of the code, line after it, opening fence) of every fenced block."""
    index = 0
    while index < len(lines):
        opening = FENCE.match(lines[index])
        index += 1
        if not opening:
            continue
        first = index
        while index < len(lines):
            closing = FENCE.match(lines[index])
            if closing and closing['mark'].startswith(opening['mark']) and not closing['lang'].strip():
                break
            index += 1
        yield first, index, opening
        index += 1


def blocks(text, path=''):
    """Every fenced block, also one that stands in a list or in a quotation."""
    found, lines = [], text.splitlines()
    for first, after, opening in _fences(lines):
        indent = len(opening['indent'])
        body = [line[indent:] if not line[:indent].strip(' >') else line for line in lines[first:after]]
        found.append(Block(path, first + 1, opening['lang'].strip().split(' ')[0].lower(), '\n'.join(body) + '\n'))
    return found


def spans(text):
    """Every `piece of code` of the prose with its line."""
    lines = text.splitlines()
    for first, after, _ in list(_fences(lines)):
        lines[first - 1:after + 1] = [''] * len(lines[first - 1:after + 1])
    text = '\n'.join(lines)
    return [(text.count('\n', 0, match.start()) + 1, re.sub(r'\s+', ' ', match[2]).strip())
            for match in SPAN.finditer(text)]


def _expansion(text, at, powershell):
    """The end of the $name, ${name} or $(command) that begins at `at`, and the command."""
    if text[at + 1:at + 2] in ('(', '{'):
        closing = ')' if text[at + 1] == '(' else '}'
        end = _closing(text, at + 1, closing, powershell)
        inner = text[at + 2:end - 1]
        return end, inner if closing == ')' and not inner.startswith('(') else ''
    name = re.compile(r'\$(?:env:)?(?:\w+|[@*#?$!-])').match(text, at)
    return (name.end() if name else at + 1), ''


def _closing(text, at, closing, powershell):
    """The place after the bracket that closes the one at `at`."""
    opening, depth, end, quote = text[at], 1, at + 1, ''
    while end < len(text) and depth:
        char = text[end]
        if char == '\\' and not powershell:
            end += 1
        elif quote:
            quote = '' if char == quote else quote
        elif char in '\'"':
            quote = char
        elif char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
        end += 1
    return end


class _Script:
    """One pass over a script. `known` keeps the variables, also for the next block of the page."""

    def __init__(self, text, first, powershell, known):
        self.text, self.powershell, self.known = text, powershell, known
        self.escape = '`' if powershell else '\\'
        self.at, self.line, self.word, self.function = 0, first, None, ''
        self.current, self.out, self.waiting = Command(first), [], []
        self.fresh = set()  # what this block itself has filled

    def words(self, text):
        """The words of a list such as args=(a b) or $args = @('a', 'b')."""
        found = commands(text.replace('\n', ' '), first=self.line, powershell=self.powershell, known=self.known)
        return [word.rstrip(',') if self.powershell else word for item in found for word in item.words]

    def value(self, name):
        plain = re.fullmatch(r'\$\{?(?:env:)?(\w+)(?::?[-?+=][^}]*)?\}?', name)
        value = self.known.get(plain[1]) if plain else None
        return value if isinstance(value, str) else UNKNOWN + (plain[1] if plain else '') + UNKNOWN

    def close_word(self):
        if self.word is not None:
            if not self.current.words:
                self.current.line = self.line
            self.current.words.append(self.word)
            self.word = None

    def close_command(self):
        self.close_word()
        words = self.current.words
        while words and re.fullmatch(r'\w+\+?=.*', words[0], re.S) and not self.powershell:
            name, _, content = words.pop(0).partition('=')
            self.known[name.rstrip('+')] = content
        while words and words[0] in BEFORE:
            words.pop(0)
        if self.powershell and len(words) == 3 and words[1] == '=' and self.assigned:
            self.known[self.assigned] = UNKNOWN + self.assigned + UNKNOWN if words[2].startswith('[') else words[2]
        elif words[:2] == ['set', '--']:
            self.known['@'] = words[2:]
            if not self.current.borrowed:
                self.fresh.add('@')
        elif words:
            self.current.function = self.function
            self.out.append(self.current)
        self.current, self.assigned = Command(self.line), ''

    assigned = ''

    def expand(self, alone):
        end, command = _expansion(self.text, self.at, self.powershell)
        name = self.text[self.at:end]
        if self.powershell and self.word is None and not self.current.words and name[1:].isidentifier():
            self.assigned = name[1:]
        if command:
            self.out.extend(commands(command, first=self.line, powershell=self.powershell, known=self.known))
        many = re.fullmatch(r'\$\{(\w+)\[[@*]\]\}', name)
        if name == '$@' and alone and not self.powershell:
            if self.function:
                self.current.words.append(ARGUMENTS)
            else:
                self.current.words.extend(self.known.get('@', []))
                self.current.borrowed = '@' not in self.fresh
            self.word = None
        elif many and alone and isinstance(self.known.get(many[1]), list):
            self.current.words.extend(self.known[many[1]])
            self.word = None
        else:
            self.word = (self.word or '') + self.value(name)
        self.line += name.count('\n')
        self.at = end

    def quoted(self):
        text, alone = self.text, self.word is None
        self.at += 1
        if alone and (whole := re.compile(r'(\$@|\$\{\w+\[@\]\})"').match(text, self.at)):
            self.expand(True)
            self.at = whole.end()
            return
        self.word = self.word or ''
        while self.at < len(text) and text[self.at] != '"':
            char = text[self.at]
            if char == self.escape and text[self.at + 1:self.at + 2] in ('"', '$', '`', '\\', '\n'):
                self.word += text[self.at + 1].strip('\n')
                self.line += text[self.at + 1] == '\n'
                self.at += 2
            elif char == '$' and re.match(r'\$[\w({@*#?!-]', text[self.at:]):
                self.expand(False)
            else:
                self.word, self.line, self.at = self.word + char, self.line + (char == '\n'), self.at + 1
        self.at += 1

    def newline(self):
        text = self.text
        self.close_command()
        self.at, self.line = self.at + 1, self.line + 1
        for name, command in self.waiting:
            end = re.compile(rf'^\s*{name}\s*$', re.M).search(text, self.at)
            stop, after = (end.start(), end.end()) if end else (len(text), len(text))
            command.stdin = text[self.at:stop]
            self.line, self.at = self.line + text.count('\n', self.at, after), after
        self.waiting = []
        self.current.line = self.line

    def skip_to(self, end):
        self.line += self.text.count('\n', self.at, end)
        self.at = end

    def step(self):
        text, at, char = self.text, self.at, self.text[self.at]
        fresh = self.word is None and not self.current.words
        if char == self.escape and text[at + 1:at + 2] == '\n':
            self.skip_to(at + 2)
        elif self.powershell and text[at:at + 2] in ("@'", '@"'):
            end = text.find('\n' + text[at + 1] + '@', at)
            end = len(text) if end < 0 else end + 3
            self.word = (self.word or '') + text[at + 2:end - 3]
            self.skip_to(end)
        elif self.powershell and fresh and (array := re.compile(r'\$(\w+)\s*=\s*@\(').match(text, at)):
            end = _closing(text, array.end() - 1, ')', True)
            self.known[array[1]] = self.words(text[array.end():end - 1])
            self.skip_to(end)
        elif self.powershell and self.word is None and (splat := re.compile(r'@(\w+)').match(text, at)):
            given = self.known.get(splat[1])
            self.current.words.extend(given if isinstance(given, list) else [UNKNOWN + splat[1] + UNKNOWN])
            self.at = splat.end()
        elif not self.powershell and fresh and (named := re.compile(r'([\w-]+)\s*\(\)\s*[{(]').match(text, at)):
            self.function = named[1]
            self.skip_to(named.end())
        elif not self.powershell and char == '(' and re.fullmatch(r'\w+=', self.word or ''):
            end = _closing(text, at, ')', False)
            self.known[self.word[:-1]], self.word = self.words(text[at + 1:end - 1]), None
            self.skip_to(end)
        elif self.powershell and char == '(' and self.current.words and self.current.words[-1] != '=':
            # An argument such as (Join-Path $folder 'name') is one word that only PowerShell knows.
            self.word = (self.word or '') + UNKNOWN + UNKNOWN
            self.skip_to(_closing(text, at, ')', True))
        elif char == self.escape:
            self.word, self.at = (self.word or '') + text[at + 1:at + 2], at + 2
        elif char == "'":
            end = text.find("'", at + 1)
            end = len(text) if end < 0 else end
            self.word = (self.word or '') + text[at + 1:end]
            self.skip_to(end + 1)
        elif char == '"':
            self.quoted()
        elif char == '$':
            self.expand(self.word is None)
        elif char == '#' and self.word is None:
            end = text.find('\n', at)
            self.at = len(text) if end < 0 else end
        elif not self.powershell and (here := re.compile(r"<<-?\s*(['\"]?)(\w+)\1").match(text, at)):
            self.close_word()
            self.waiting.append((here[2], self.current))
            self.at = here.end()
        elif char == '\n':
            self.newline()
        elif char in '{}' and self.word is not None:
            self.word, self.at = self.word + char, at + 1
        elif char in ';|&(){}':
            self.close_command()
            if char in '})' and text[at - 1:at] == '\n':
                self.function = ''
            self.at += 1
        elif char == '<' and (gap := GAP.match(text, at)):
            self.word, self.at = (self.word or '') + UNKNOWN + gap[0][1:-1] + UNKNOWN, gap.end()
        elif char in '<>':
            # The name of a file after > is not a word of the command.
            if self.word and self.word.isdigit():
                self.word = None
            self.close_word()
            self.at = re.compile(r'(?:>>|>&|<&|>\||<<<|[<>])\s*(?:"[^"\n]*"|\'[^\'\n]*\'|[^\s;|&()]+)?').match(text, at).end()
        elif char.isspace():
            self.close_word()
            self.at += 1
        else:
            self.word, self.at = (self.word or '') + char, at + 1

    def run(self):
        while self.at < len(self.text):
            self.step()
        self.close_command()
        functions = self.known.setdefault('()', {})
        for item in self.out:
            if item.function:
                functions.setdefault(item.function, []).append(item)
        called = []
        for item in self.out:
            if not item.function:
                called.append(item)
            called.extend(self.call(item))
        return sorted(called, key=lambda item: item.line)

    def call(self, item):
        """The commands of a shell function with the words of this call."""
        given = item.words[1:]
        for inner in self.known['()'].get(item.words[0], ()) if not item.function else ():
            if inner.words[0] == 'shift':
                given = given[int((inner.words + ['1'])[1]):]
                continue
            words = [word for one in inner.words for word in (given if one == ARGUMENTS else [one])]
            yield Command(item.line, words, inner.stdin)


#: A gap for the reader: <name>, but not the < in.txt > out.txt of the shell.
GAP = re.compile(r'<(?=\w)[^<>\n]*(?<! )>')
#: Words that stand before the command itself.
BEFORE = {'if', 'then', 'else', 'elif', 'do', 'while', 'until', '!', 'time', 'exec', 'command', 'sudo'}


def commands(text, *, first=1, powershell=False, known=None):
    """Split a script into commands. Text in quotes stays one word, unknown parts stand between two UNKNOWN."""
    return _Script(text, first, powershell, {} if known is None else known).run()
