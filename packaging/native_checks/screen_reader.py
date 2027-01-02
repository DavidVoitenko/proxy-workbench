"""What a blind person hears on the way open, connect, choose a country, break, try again, disconnect.

NVDA on Windows and VoiceOver on macOS go the same way with real keys in a real browser. The page and its server are the
real ones, the connection is made up, see tests/support/spoken_way.py. Every announcement has to be heard once: silence
and a repetition are both faults. The words come from the dictionaries of the program, so a changed sentence needs no
change here. The complete record of both languages is kept with the run.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

LANGUAGES = ('en', 'ru')
COUNTRIES = dict(en=('Netherlands', 'Japan'), ru=('Нидерланды', 'Япония'))         # The first one is the fastest, see spoken_way.py.
BUTTON = dict(en='button', ru='кнопка')
MOST_TABS = 25


def words(language):
    """The texts of the page in this language, without the prefix that all of them have."""
    found = dict(re.findall(r"^\s*'workspace\.unblock\.([\w.]+)': \"((?:[^\"\\]|\\.)*)\"", (
        ROOT / f'frontend/app/{language}.mjs').read_text('utf-8'), re.M))
    return {key: json.loads(f'"{text}"') for key, text in found.items()}


def plain(text):
    """Readers add pauses and cut long texts at other places. Compare letters and digits only."""
    return ' '.join(re.findall(r'\w+', text.casefold()))


def count(spoken, phrase):
    """How often a whole phrase was said in a row of utterances."""
    return len(re.findall(rf'(?<!\S){re.escape(plain(phrase))}(?!\S)', ' '.join(map(plain, spoken))))


def named(spoken, name, role):
    """Whether an element with this name and role was read. NVDA says the description after the role, VoiceOver before it."""
    return any(plain(text).startswith(plain(name) + ' ') and role in plain(text).split() for text in spoken)


class Record:
    """Everything that was heard, step by step, and what was wrong with it."""

    def __init__(self, reader, way, language):
        self.reader, self.way, self.language = reader, way, language
        self.texts, self.steps, self.wrong = words(language), [], []

    def step(self, name, press=None, *, hear=(), once=(), phase=None):
        """Press a key, wait for the connection and for silence, and compare. `hear` may come again, `once` may not."""
        self.reader.heard(.5)                   # What was still said about the step before does not count here.
        before = self.way.searches() if phase == 'connected' else None
        if callable(press):
            press()
        elif press:
            self.reader.press(press)
        try:
            if phase:
                self.way.loaded() if phase == 'loaded' else self.way.phase(phase, after=before)
        except TimeoutError as exc:
            self.wrong.append(f'{self.language}, {name}: {exc}')
        # The page looks at the state every two seconds, so the answer may come a moment later.
        self.judge(name, self.reader.heard(3 if phase else 1.5), hear, once)

    def judge(self, name, spoken, hear=(), once=()):
        self.steps.append(dict(step=name, heard=spoken))
        for phrase in (*hear, *once):
            times = count(spoken, phrase)
            if not times:
                self.wrong.append(f'{self.language}, {name}: silent about "{phrase}"')
            elif times > 1 and phrase in once:
                self.wrong.append(f'{self.language}, {name}: "{phrase}" is said {times} times')

    def find(self, name, phrase, key, *, role=None, hear=()):
        """Go on with the key for the next element until the reader names this one. A lost place is a fault too."""
        spoken = []
        for _ in range(MOST_TABS):
            self.reader.press(key)
            now = self.reader.heard(1)
            spoken += now
            if named(now, phrase, role) if role else count(now, phrase):
                break
        self.judge(name, spoken, hear=(phrase, *hear))


def go(reader, way, language, *, tab='tab', enter='enter'):
    """The whole way. `reader` has its word for a button in `button`, `press(key)` and `heard(seconds of silence)`, and the browser is open and in front."""
    record = Record(reader, way, language)
    texts, (fastest, other) = record.texts, COUNTRIES[language]
    start = []
    for _ in range(10):                         # A slow machine needs a while until the page is there.
        start += reader.heard(3)
        if count(start, texts['first.title']):
            break
    record.judge('the first start', start, hear=(texts['first.title'],))
    record.find('the first answer', texts['first.open'], tab)
    record.step('the page Internet', enter, hear=(way_title(language),), phase='loaded')
    record.find('the button', texts['connect'], tab, role=reader.button, hear=(texts['phase.stopped'], texts['home.helloHint']))
    record.step('connect', enter, once=(texts['phase.auto'], texts['phase.connected']), phase='connected')
    record.find('the country', fastest, tab)
    record.step('the countries', enter, hear=(texts['countries.title'],))
    record.find('a country', other, tab)
    # When the list closes, the place goes back to the button that opened it, so the old state may be read once more.
    record.step('another country', enter, hear=(texts['phase.connected'], other), phase='connected')
    record.step('the network closes every server', way.cut, once=(texts['phase.stopped'], texts['home.troubleWhy'], texts['home.again']),
                phase='stopped')
    way.repair()
    # Without a search for the button: after a break the place of the person is at the way out of it.
    record.step('try again', enter, once=(texts['phase.connected'],), phase='connected')
    record.step('disconnect', enter, once=(texts['phase.stopped'],), phase='stopped')
    return record


def way_title(language):
    return dict(re.findall(r"^\s*'(nav\.unblock)': \"([^\"]+)\"", (ROOT / f'frontend/app/{language}.mjs').read_text('utf-8'), re.M))['nav.unblock']


def quiet(read, seconds=1.5, limit=25):
    """Collect `read()` until nothing new was said for so long."""
    found, began = [], time.monotonic()
    last = began
    while time.monotonic() - last < seconds and time.monotonic() - began < limit:
        new = read()
        if new:
            found += new
            last = time.monotonic()
        time.sleep(.05)
    return found


def report(records, out):
    """The record for the run, and the faults."""
    out.mkdir(parents=True, exist_ok=True)
    lines = []
    for record in records:
        lines += [f'## {record.language}', '']
        for step in record.steps:
            lines += [f'**{step["step"]}**', '', *(f'- {text}' for text in step['heard'] or ['(nothing)']), '']
    (out / 'heard.md').write_text('\n'.join(lines), 'utf-8')
    (out / 'heard.json').write_text(json.dumps({record.language: record.steps for record in records}, ensure_ascii=False, indent=1), 'utf-8')
    return [fault for record in records for fault in record.wrong]
