"""What a screen reader says on the way open, connect, country, break, again, disconnect. Chrome stands in for the reader.

NVDA and VoiceOver go the same way on real systems, see packaging/native_checks/screen_reader.py.
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
with patch.object(sys, 'path', [str(ROOT / 'packaging/native_checks'), *sys.path]):
    import screen_reader
    import screen_reader_macos
    import screen_reader_windows

#: As NVDA does it: the name, the role and the description of an element that gets the focus, the new name or description of
#: the one that has it, and every change inside of a live region.
SPEAK = """(() => {
  const said = window.said = [], before = new Map(), clean = text => (text || '').replace(/\\s+/g, ' ').trim();
  const shown = node => { for (let at = node; at instanceof Element; at = at.parentElement)
    if (at.hidden || at.getAttribute('aria-hidden') === 'true' || getComputedStyle(at).display === 'none') return false; return true; };
  const name = node => clean(node.getAttribute('aria-label') || node.innerText);
  const about = node => clean((node.getAttribute('aria-describedby') || '').split(' ').map(id => document.getElementById(id)?.textContent).join(' '));
  const pressed = node => node.hasAttribute('aria-pressed') ? 'pressed ' + node.getAttribute('aria-pressed') : '';
  let focused = null, words = '', more = '';
  const look = () => {
    for (const region of document.querySelectorAll('[aria-live], [role=status], [role=alert]')) {
      const text = shown(region) ? clean(region.innerText) : '';
      if (before.get(region) !== text && text && region.getAttribute('aria-live') !== 'off') said.push(text);
      before.set(region, text);
    }
    if (focused && focused === document.activeElement) {
      if (name(focused) !== words) said.push(words = name(focused));
      if (about(focused) !== more) said.push(more = about(focused));
    }
  };
  new MutationObserver(() => requestAnimationFrame(look)).observe(document, {subtree: true, childList: true, attributes: true, characterData: true});
  document.addEventListener('focusin', event => {
    [focused, words, more] = [event.target, name(event.target), about(event.target)];
    said.push(clean([words, focused.tagName === 'BUTTON' ? BUTTON : '', pressed(focused), more].join(' ')));
  });
})()"""


class ChromeReader:
    def __init__(self, page, language):
        self.page, self.button = page, screen_reader.BUTTON[language]

    def press(self, key):
        self.page.keyboard.press(key.capitalize())

    def heard(self, seconds):
        return screen_reader.quiet(lambda: self.page.evaluate('window.said.splice(0)'), seconds)


class Scripted:
    """A reader that says what was written down for it."""

    def __init__(self, *rows):
        self.rows = list(rows)

    def press(self, key):
        pass

    def heard(self, seconds):
        return self.rows.pop(0) if self.rows else []


class Compare(unittest.TestCase):
    def test_pauses_and_cuts_do_not_matter_and_half_words_do(self):
        self.assertEqual(screen_reader.count(['Connected.', 'You can, open sites'], 'Connected. You can open sites'), 1)
        self.assertEqual(screen_reader.count(['Not connected'], 'Connect'), 0)
        self.assertEqual(screen_reader.count(['Connect button', 'Connect'], 'Connect'), 2)

    def test_silence_and_a_repetition_are_both_faults(self):
        record = screen_reader.Record(Scripted([], ['Connected', 'Connected']), None, 'en')
        record.step('one', 'enter', hear=('Connected',), once=('Country',))
        self.assertEqual(record.wrong, ['en, one: silent about "Country"'])
        record = screen_reader.Record(Scripted([], ['Connected', 'Connected']), None, 'en')
        record.step('one', 'enter', once=('Connected',))
        self.assertEqual(record.wrong, ['en, one: "Connected" is said 2 times'])

    def test_a_search_ends_at_the_element_or_is_a_fault(self):
        record = screen_reader.Record(Scripted(['First'], ['Second'], ['Third']), None, 'en')
        record.find('two', 'Second', 'tab')
        self.assertEqual((record.wrong, record.steps[0]['heard']), ([], ['First', 'Second']))
        record.reader.rows = [['Third, said by others'], ['Third it does this button']]
        record.find('role', 'Third', 'tab', role='button')
        self.assertEqual((record.wrong, len(record.steps[-1]['heard'])), ([], 2))
        self.assertTrue(screen_reader.named(['Third button it does this'], 'Third', 'button'))
        record.find('none', 'Fourth', 'tab')
        self.assertEqual(record.wrong, ['en, none: silent about "Fourth"'])

    def test_the_log_of_nvda_gives_only_the_words(self):
        read = screen_reader_windows.utterance
        self.assertEqual(read("Speaking [LangChangeCommand ('ru_RU'), 'Подключить  кнопка', CancellableSpeech (still valid)]"), 'Подключить  кнопка')
        self.assertEqual(read("Speaking ['it\\'s', \"don't\", PitchCommand(offset=30), 'a, b']"), "it's don't a, b")
        for line in ('Speaking []', 'IO - inputCore.InputManager.executeGesture', "Input: kb(desktop):tab"):
            self.assertEqual(read(line), '')

    def test_the_record_shows_silence_too(self):
        record = screen_reader.Record(Scripted([], []), None, 'ru')
        record.step('tihо', 'enter', hear=('слово',))
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(screen_reader.report([record], Path(folder) / 'out'), ['ru, tihо: silent about "слово"'])
            self.assertIn('(nothing)', (Path(folder) / 'out/heard.md').read_text('utf-8'))

    def test_every_expected_word_is_in_both_dictionaries(self):
        needed = ('first.title', 'first.open', 'phase.stopped', 'connect', 'phase.auto', 'phase.connected', 'countries.title', 'home.troubleWhy',
                  'home.again', 'home.helloHint')
        for language in screen_reader.LANGUAGES:
            texts = screen_reader.words(language)
            self.assertEqual([key for key in needed if not texts.get(key)], [])
            self.assertTrue(screen_reader.way_title(language))

    def test_macos_allow_rolls_back_when_permit_fails(self):
        calls = []

        def fake_run(cmd, *args, **kwargs):
            calls.append(cmd)
            return type('Done', (), {'returncode': 0, 'stdout': '0\n', 'stderr': ''})()

        with patch.object(screen_reader_macos, 'ALLOWED', '/tmp/pwb-missing-allowed-flag'), \
                patch.object(screen_reader_macos.subprocess, 'run', side_effect=fake_run), \
                patch.object(screen_reader_macos, 'permit', side_effect=RuntimeError('tcc failed')), \
                patch.object(screen_reader_macos, 'forbid') as forbid:
            with self.assertRaisesRegex(RuntimeError, 'tcc failed'):
                screen_reader_macos.allow()
        forbid.assert_called_once()
        self.assertTrue(any('/bin/rm' in cmd for cmd in calls), calls)

    def test_macos_voiceover_init_failure_stops_starter_and_close_handles_missing_asker(self):
        voiceover = screen_reader_macos.VoiceOver.__new__(screen_reader_macos.VoiceOver)
        voiceover.asker = None
        with patch.object(screen_reader_macos.subprocess, 'run') as run:
            voiceover.close()
        run.assert_called_once()

        with patch.object(screen_reader_macos.subprocess, 'Popen'), \
                patch.object(screen_reader_macos, 'wait', side_effect=RuntimeError('silent')), \
                patch.object(screen_reader_macos.subprocess, 'run') as run:
            with self.assertRaisesRegex(RuntimeError, 'silent'):
                screen_reader_macos.VoiceOver()
        run.assert_called_once()

    def test_windows_listen_preserves_original_error_without_log_and_escapes_quotes(self):
        from contextlib import nullcontext
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "it's out"
            out.mkdir()
            commands = []

            class FakeNvda:
                def __init__(self, _program, work, _language):
                    self.log = work / 'nvda.log'
                    self.closed = False

                def ready(self):
                    raise screen_reader_windows.CheckFailed('nvda_not_ready')

                def close(self):
                    self.closed = True

            def fake_run(cmd, *args, **kwargs):
                commands.append(cmd)
                return type('Done', (), {'returncode': 0, 'stdout': '', 'stderr': ''})()

            with patch('tests.support.spoken_way.Way', return_value=nullcontext()), \
                    patch.object(screen_reader_windows, 'Nvda', FakeNvda), \
                    patch.object(screen_reader_windows.subprocess, 'run', side_effect=fake_run):
                with self.assertRaises(screen_reader_windows.CheckFailed) as caught:
                    screen_reader_windows.listen(Path('nvda.exe'), 'en', out)
            self.assertEqual(caught.exception.code, 'nvda_not_ready')
            ps = next(cmd for cmd in commands if cmd and cmd[0] == 'powershell.exe')
            self.assertIn("it''s out", ps[-1])


@unittest.skipUnless(os.environ.get('PROXY_WORKBENCH_TEST_CHROME') == '1', 'Chrome tests are opt-in')
class Spoken(unittest.TestCase):
    def test_every_announcement_once_in_both_languages(self):
        from playwright.sync_api import sync_playwright
        from tests.support.spoken_way import Way
        for language in screen_reader.LANGUAGES:
            with self.subTest(language=language), Way(language) as way, sync_playwright() as tool:
                chrome = tool.chromium.launch(channel='chrome', headless=True, args=[
                    '--disable-background-networking', '--disable-sync', '--disable-component-update', '--no-proxy-server',
                    '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
                try:
                    page = chrome.new_page(viewport=dict(width=1280, height=900))
                    page.add_init_script(f'const BUTTON = {json.dumps(screen_reader.BUTTON[language])};{SPEAK}')
                    page.goto(way.url)
                    record = screen_reader.go(ChromeReader(page, language), way, language)
                finally:
                    chrome.close()
                if os.environ.get('SHOW'):
                    for step in record.steps:
                        print('==', step['step'], *step['heard'], sep='\n   ')
                self.assertEqual(record.wrong, [])
                self.assertEqual((way.stub.refused, list(way.attempts)), ([], []))


    def test_the_button_never_keeps_an_old_state_and_a_break_behind_another_window_moves_the_focus(self):
        from playwright.sync_api import sync_playwright
        from tests.support.spoken_way import Way
        with Way('en') as way, sync_playwright() as tool:
            chrome = tool.chromium.launch(channel='chrome', headless=True, args=[
                '--disable-background-networking', '--disable-sync', '--disable-component-update', '--no-proxy-server',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
            try:
                context = chrome.new_context(viewport=dict(width=1280, height=900))
                page = context.new_page()
                page.goto(way.url)
                page.locator('#first-run h1').wait_for()
                button, about = page.locator('#ob-connect'), page.locator('#ob-connect-about')
                page.locator('#first-run-unblock').press('Enter')
                page.locator('#ob-hero[data-phase=stopped]').wait_for()
                button.press('Enter')
                page.locator('#ob-hero[data-phase=connected] #ob-place').focus()
                page.wait_for_function("document.querySelector('#ob-connect-about').textContent.startsWith('Connected')")
                button.focus()

                # The button stays and keeps the focus. Whoever reads it again must not hear "Connected".
                way.stub.state['session'].update(phase='reconnecting', sites='closed', current=None)
                page.locator('#ob-hero[data-phase=reconnecting]').wait_for()
                page.wait_for_function("document.querySelector('#ob-connect-about').textContent === ''")
                self.assertEqual(page.evaluate('document.activeElement.id'), 'ob-connect')

                # The person works in another window. The description is right again when they come back.
                context.new_cdp_session(page).send('Emulation.setFocusEmulationEnabled', dict(enabled=False))
                context.new_page().bring_to_front()
                page.wait_for_function('!document.hasFocus()')
                page.wait_for_function("document.querySelector('#ob-connect-about').textContent.startsWith(document.querySelector('#ob-state').textContent)")
                self.assertNotIn('Connected', about.text_content())

                # And when the internet closes meanwhile, their place is at the way out of it.
                way.stub.state['session'].update(phase='blocked', code='timeout')
                page.locator('#ob-open-anyway').wait_for()
                page.wait_for_function("document.activeElement.id === 'ob-again'", timeout=5000)
                self.assertEqual((way.stub.refused, list(way.attempts)), ([], []))
            finally:
                chrome.close()

    def test_a_repeated_failure_within_ten_seconds_is_spoken_again(self):
        from playwright.sync_api import sync_playwright
        from tests.support.spoken_way import Way
        with Way('en') as way, sync_playwright() as tool:
            chrome = tool.chromium.launch(channel='chrome', headless=True, args=[
                '--disable-background-networking', '--disable-sync', '--disable-component-update', '--no-proxy-server',
                '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])
            try:
                page = chrome.new_page(viewport=dict(width=1280, height=900))
                page.add_init_script(f'const BUTTON = {json.dumps(screen_reader.BUTTON["en"])};{SPEAK}')
                page.goto(way.url)
                reader = ChromeReader(page, 'en')
                page.locator('#first-run h1').wait_for()
                page.locator('#first-run-unblock').press('Enter')
                page.locator('#ob-hero[data-phase=stopped]').wait_for()
                page.locator('#ob-connect').press('Enter')
                page.locator('#ob-hero[data-phase=connected] #ob-place').wait_for()
                way.cut()
                page.locator('#ob-again').wait_for()
                heard_first = reader.heard(1.5)
                self.assertGreaterEqual(screen_reader.count(heard_first, 'Not connected'), 1, heard_first)
                # Retry fails within 700 ms after showing "Looking for a working way…",
                # so #ob-said still holds "Not connected." when the state returns to it.
                way.broken = True
                way.stub.steps = 2
                page.locator('#ob-again').press('Enter')
                page.wait_for_function("() => document.querySelector('#ob-state').textContent.includes('Looking')")
                page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
                page.locator('#ob-again').wait_for()
                heard_again = reader.heard(2.0)
                self.assertGreaterEqual(screen_reader.count(heard_again, 'Not connected'), 1, heard_again)
                self.assertEqual((way.stub.refused, list(way.attempts)), ([], []))
            finally:
                chrome.close()


if __name__ == '__main__':
    unittest.main()
