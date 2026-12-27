"""Parse new automation examples and verify bilingual doc rules."""
import ast
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[3]
DOC_BASES = (
    'browsers-and-scrapers',
    'shells-winhttp-excel',
    'windows-proxy-407',
    'watch-ai-traffic',
    'android-emulator',
    'free-proxy-list-api',
)
HELP_EN = 'Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).'
HELP_RU = 'Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).'


class DevExamplesAndDocsTests(unittest.TestCase):
    def test_python_and_mjs_automation_examples_parse(self):
        folder = ROOT / 'examples' / 'automation-clients'
        py_files = sorted(folder.glob('*.py'))
        self.assertGreaterEqual(len(py_files), 3)
        for path in py_files:
            with self.subTest(file=path.name):
                source = path.read_text(encoding='utf-8')
                tree = ast.parse(source, filename=path.name)
                self.assertGreater(len(tree.body), 0)
                self.assertNotIn('password123', source.lower())
        mjs = (folder / 'playwright_proxy.mjs').read_text(encoding='utf-8')
        self.assertIn('from "playwright"', mjs)
        self.assertIn('PROXY_WORKBENCH_GATEWAY_TOKEN', mjs)
        self.assertIn('browser.close()', mjs)

    def test_scrapy_retry_flag_is_request_metadata(self):
        source = (ROOT / 'examples/automation-clients/scrapy_socks5_bridge.py').read_text(encoding='utf-8')
        call = next(n for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Call)
                    and any(k.arg == 'meta' for k in n.keywords))
        meta = next(k.value for k in call.keywords if k.arg == 'meta')
        self.assertNotIn('dont_retry', [k.arg for k in call.keywords])
        self.assertIn('dont_retry', [key.value for key in meta.keys])

    def test_new_bilingual_guides_frontmatter_style_and_unique_orders(self):
        orders = []
        for base in DOC_BASES:
            en_path = ROOT / 'docs' / 'automation' / f'{base}.md'
            ru_path = ROOT / 'docs' / 'automation' / f'{base}.ru.md'
            en_text = en_path.read_text(encoding='utf-8')
            ru_text = ru_path.read_text(encoding='utf-8')
            self.assertNotIn('—', en_text, en_path.name)
            self.assertNotIn('—', ru_text, ru_path.name)
            self.assertTrue(en_text.rstrip().endswith(HELP_EN), en_path.name)
            self.assertTrue(ru_text.rstrip().endswith(HELP_RU), ru_path.name)
            self.assertIn('entrance: proxies', en_text, en_path.name)
            self.assertIn('entrance: proxies', ru_text, ru_path.name)
            m_en = re.search(r'^order:\s*(\d+)$', en_text, re.MULTILINE)
            m_ru = re.search(r'^order:\s*(\d+)$', ru_text, re.MULTILINE)
            self.assertIsNotNone(m_en, en_path.name)
            self.assertIsNotNone(m_ru, ru_path.name)
            self.assertEqual(m_en.group(1), m_ru.group(1), base)
            orders.append(int(m_en.group(1)))
        self.assertEqual(len(orders), len(set(orders)), orders)

    def test_edited_doc_sections_have_no_em_dash(self):
        for name, marker in (
            ('developer-tools.md', '## See also'),
            ('developer-tools.ru.md', '## Смотрите также'),
            ('docker.md', '## Route another container through VPN or the host proxy'),
            ('docker.ru.md', '## Выход своего контейнера через VPN или локальный прокси'),
            ('github-action.md', '## Check a page from several countries'),
            ('github-action.ru.md', '## Проверка сайта из нескольких стран'),
        ):
            text = (ROOT / 'docs' / 'automation' / name).read_text(encoding='utf-8')
            self.assertIn(marker, text, name)
            section = text.split(marker, 1)[1].split('\n## ', 1)[0]
            self.assertNotIn('—', section, name)

    def test_github_action_country_example_matrix(self):
        path = ROOT / 'examples' / 'github-action' / 'check-by-country.yml'
        text = path.read_text(encoding='utf-8')
        self.assertIn('matrix:', text)
        self.assertIn('country: [DE, NL, JP]', text)
        self.assertIn('uses: DavidVoitenko/proxy-workbench@', text)
        self.assertIn('steps.check.outputs.working', text)

    def test_windows_407_docs_do_not_claim_passwordless_kerberos_port(self):
        en_text = (ROOT / 'docs' / 'automation' / 'windows-proxy-407.md').read_text(encoding='utf-8').lower()
        ru_text = (ROOT / 'docs' / 'automation' / 'windows-proxy-407.ru.md').read_text(encoding='utf-8').lower()
        self.assertNotIn('local passwordless port', en_text)
        self.assertNotIn('локальный порт без пароля', ru_text.split('- **basic.**', 1)[0])
        self.assertIn('local_key', en_text)
        self.assertIn('local_key', ru_text)


if __name__ == '__main__':
    unittest.main()
