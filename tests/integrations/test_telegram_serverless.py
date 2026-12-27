"""Integration contracts for the hosted bot, with no network or Telegram account."""
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
BOT = ROOT / 'packaging/telegram-bot'


class TelegramServerless(unittest.TestCase):
    def test_generated_sources_and_app_budget(self):
        subprocess.run([sys.executable, str(BOT / 'serverless.py'), '--check'], cwd=ROOT, timeout=30, check=True)
        static = BOT / 'serverless/static'
        sizes = [p.stat().st_size for p in static.iterdir() if p.suffix not in {'.webp', '.png', '.jpg'}]
        self.assertLess(sum(sizes), 200000)
        html = (static / 'index.html').read_text(encoding='utf-8')
        self.assertEqual(html.count('https://'), 1)
        self.assertIn('https://telegram.org/js/telegram-web-app.js', html)
        self.assertNotIn('sing-box://', (static / 'app.js').read_text(encoding='utf-8'))

    def test_handlers_settings_and_endpoints(self):
        script = Path(__file__).with_name('telegram_serverless.mjs')
        subprocess.run(['node', '--experimental-vm-modules', '--no-warnings', str(script)], cwd=ROOT,
                       timeout=40, check=True)
