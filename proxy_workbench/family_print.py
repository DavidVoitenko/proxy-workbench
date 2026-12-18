"""Self-contained offline print sheet for one sealed family kit."""
from __future__ import annotations

import base64
import hashlib
from importlib.resources import files
import re

from .vpn_exits import VpnError


FILENAME = 'PRINT.html'
PREFIX = 'PWBFAMILY1-'
PLACEHOLDER = PREFIX + '0' * 64


def scan_digest(scan):
    """Only accept the public receipt. Never interpret a URL, path or command."""
    if not isinstance(scan, str) or not re.fullmatch(PREFIX + '[0-9a-f]{64}', scan):
        raise VpnError('invalid_family_scan')
    return scan[len(PREFIX):]


def _encoder():
    # Use the same packaged browser encoder as telegram_profile. No remote scripts.
    try:
        app = files('proxy_workbench').joinpath('ui', 'app.js').read_text(encoding='utf-8')
        start = app.index('function makeQR(')
        return app[start:app.index('\n}', start) + 2]
    except (OSError, ValueError):
        raise VpnError('qr_unavailable') from None


def template(apk_digest):
    # Only public, fixed-length digests go into the HTML. The profile, source
    # paths, client metadata and passphrase must never reach the renderer.
    if not re.fullmatch('[0-9a-f]{64}', apk_digest):
        raise VpnError('invalid_manifest')
    script = _encoder() + """
const code = document.getElementById('ticket').textContent;
const svg = makeQR(code);
if (svg) document.getElementById('qr').innerHTML = svg;
"""
    digest = base64.b64encode(hashlib.sha256(script.encode('utf-8')).digest()).decode('ascii')
    return f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Proxy Workbench · Импорт профиля / Profile import</title>
<style>
@page {{size: A4; margin: 15mm}}
body {{max-width: 175mm; margin: auto; font: 11pt/1.35 sans-serif}}
h1 {{font-size: 17pt}}
h2 {{font-size: 12pt; margin-bottom: 0}}
p {{margin: 2mm 0}}
code {{font: 9pt/1.4 monospace; overflow-wrap: anywhere}}
#qr {{text-align: center; padding: 3mm}}
#qr svg {{width: 57mm; height: 57mm; display: block; margin: auto}}
#ticket {{display: block; text-align: center}}
@media print {{aside {{display: none}}}}
</style></head><body>
<aside>Проверьте, что виден QR. Печать → Сохранить как PDF вне папки комплекта.
<br>Check that the QR is visible. Print → Save as PDF outside the kit folder.</aside>
<h1>Proxy Workbench · Импорт профиля / Profile import</h1>
<p>Принимайте этот лист отдельно от флешки лично от отправителя.
Если лист взят с флешки, сначала сверьте код с отправителем.</p>
<p lang="en">Obtain this sheet separately from the sender. If it came with the files,
confirm the full code with the sender before using it.</p>
<div id="qr">QR отсутствует. Разрешите локальный JavaScript перед печатью.
<br>QR missing. Enable local JavaScript before printing.</div>
<code id="ticket">{PLACEHOLDER}</code>
<h2>1. Проверка / Verification</h2>
<p>Сверьте SHA-256 файла mobile/client.apk и сертификат подписи с издателем.
См. лицензию в mobile/LICENSE.txt и ссылку на исходники в mobile/READ-ME.txt.</p>
<p lang="en">Check the APK hash and signing certificate with the publisher.
See mobile/LICENSE.txt for terms and mobile/READ-ME.txt for the source link.</p>
<code>APK SHA-256 &nbsp; {apk_digest}</code>
<h2>2. Открытие / Unlock</h2>
<p>Сканируйте в текстовый редактор. Допустимы только {PREFIX} и 64 знака 0–9, a–f.
На компьютере с доверенной копией Workbench замените
CODE полным кодом, APK_HASH суммой от издателя, FOLDER путём к комплекту,
NEW_DIR новой личной папкой вне флешки.</p>
<p lang="en">Scan into a text editor. Expect only {PREFIX} and 64 digits 0–9, a–f.
On a trusted computer replace CODE with the entire scan,
APK_HASH with the publisher’s hash, FOLDER with the kit path and NEW_DIR with
a new private folder off the transfer medium.</p>
<code>proxy-workbench family-kit receive --kit FOLDER --apk-sha256 APK_HASH
--scan CODE --profile-into NEW_DIR --confirm-plaintext</code>
<h2>3. Импорт / Import</h2>
<p>Введите отдельно полученный пароль. При ошибке остановитесь. После успеха
передайте файл из NEW_DIR на своё устройство по кабелю и импортируйте
в выбранный клиент. Файл содержит открытые данные. Не пересылайте его.</p>
<p lang="en">Enter the separately received passphrase. Stop on any error.
On success, transfer the file in NEW_DIR to your own device by cable and
import it into the intended client. Keep this plaintext file private.</p>
<script>{script}</script></body></html>
""".encode('utf-8')


def fill(page, manifest_digest):
    ticket = PREFIX + manifest_digest
    scan_digest(ticket)
    if page.count(PLACEHOLDER.encode('ascii')) != 1:
        raise VpnError('invalid_print_template')
    return page.replace(PLACEHOLDER.encode('ascii'), ticket.encode('ascii'))


def render_pdf(apk_digest, manifest_digest):
    """Render a trusted, regenerated document. Never open HTML from the transferred folder."""
    page_bytes = fill(template(apk_digest), manifest_digest)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise VpnError('pdf_renderer_unavailable') from None
    try:
        with sync_playwright() as driver:
            browser = driver.chromium.launch(
                headless=True, timeout=15000, chromium_sandbox=True,
                args=['--disable-background-networking', '--disable-sync', '--disable-component-update',
                      '--no-first-run', '--host-resolver-rules=MAP * ~NOTFOUND'])
            try:
                context = browser.new_context(offline=True, accept_downloads=False, service_workers='block')
                context.route('**/*', lambda route: route.abort())
                page = context.new_page()
                page.set_default_timeout(5000)
                page.emulate_media(media='print')
                page.set_content(page_bytes.decode('utf-8'), wait_until='load')
                if (page.locator('#qr svg').count() != 1
                        or page.locator('#ticket').text_content() != PREFIX + manifest_digest):
                    raise VpnError('qr_unavailable')
                # Keep the command's deliberate line break between arguments. Otherwise
                # A4 can wrap after the two hyphens of --profile-into. Leave the v2
                # HTML bytes unchanged so earlier kits still verify.
                page.add_style_tag(content='body > code:last-of-type { white-space: pre-line }')
                pdf = page.pdf(format='A4', prefer_css_page_size=True, print_background=True)
            finally:
                browser.close()
    except VpnError:
        raise
    except Exception:
        raise VpnError('pdf_renderer_unavailable') from None
    if not pdf.startswith(b'%PDF-') or len(pdf) > 4 * 1024 * 1024 or not pdf.rstrip().endswith(b'%%EOF'):
        raise VpnError('print_guide_mismatch')
    return pdf
