"""Offline store linter for Chrome Web Store, Edge Add-ons, and Firefox AMO ZIP archives.

    python3 packaging/stores/lint_extension.py packaging/stores/packages/proxy-workbench-extension-chrome-store.zip

Covers core web-ext / addons-linter, Chrome Web Store MV3 remote-code, minimal
permissions (each one is used, none is missing, none covers another), CSP, locale
completeness, icon integrity, and source-readability checks using only the Python
standard library. The official linter of Mozilla runs in .github/workflows/extension-try.yml.
"""
from __future__ import annotations

import argparse
import importlib.util
import io
import json
from pathlib import Path
import re
import stat
import sys
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f'Cannot load {path}')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


EXPECTED_LOCALES = _load_module('_pwb_build_extension', ROOT / 'packaging' / 'build_extension.py').EXPECTED_LOCALES
inspect_png = _load_module('_pwb_png_check', HERE / 'png_check.py').inspect_png

MAX_ARCHIVE_BYTES = 200 * 1024 * 1024  # AMO 200 MB limit
MAX_EXT_NAME_LEN = 50                  # fits AMO (50), Chrome (75), Edge (75)
MAX_EXT_DESC_LEN = 132                 # fits Chrome (132), Edge (132), AMO (250)
MAX_JS_LINE_LEN = 4000                 # reject minified/obfuscated blobs for AMO review

CHROME_PERMISSIONS = ('proxy', 'activeTab', 'storage', 'alarms', 'privacy')
CHROME_OPTIONAL_PERMISSIONS = ('webRequest', 'webRequestAuthProvider')
# The three addresses of the public list answer every origin (Access-Control-Allow-Origin: *), so they need no permission.
CHROME_HOST_PERMISSIONS = ('https://www.gstatic.com/generate_204',)
CHROME_OPTIONAL_HOST_PERMISSIONS = ('<all_urls>',)

# <all_urls> already covers every address that the extension opens.
FIREFOX_PERMISSIONS = ('proxy', 'storage', 'alarms', 'privacy', '<all_urls>')
FIREFOX_OPTIONAL_PERMISSIONS = ('webRequest', 'webRequestBlocking')

FORBIDDEN_REQUIRED_PERMS = frozenset({
    'tabs', 'cookies', 'history', 'bookmarks', 'downloads', 'debugger',
    'management', 'nativeMessaging', 'scripting', 'webNavigation',
    'clipboardRead', 'clipboardWrite', 'topSites', 'browsingData',
    'geolocation', 'identity', 'webRequest', 'webRequestBlocking',
    'webRequestAuthProvider',
})

# What in the code shows that a permission is really used. A permission without it is one too many.
_API = r'\b(?:chrome|browser|ext|api)\.'
PERMISSION_USE = {
    'proxy': re.compile(_API + r'proxy\.(?:settings\.set|onRequest)\b'),
    'activeTab': re.compile(_API + r'tabs\.query\b'),
    'storage': re.compile(_API + r'storage\.local\b'),
    'alarms': re.compile(_API + r'alarms\.create\b'),
    'privacy': re.compile(_API + r'privacy\??\.network\b'),
    'webRequest': re.compile(_API + r'webRequest\??\.onAuthRequired\b'),
    'webRequestAuthProvider': re.compile(r"\['asyncBlocking'\]"),
    'webRequestBlocking': re.compile(r"\['blocking'\]"),
}
# Interfaces that work only with a permission of the same name. The browser fails at once without it.
_NEEDS_PERMISSION_RE = re.compile(_API + r'(bookmarks|browsingData|contextMenus|cookies|debugger|declarativeNetRequest|downloads|'
                                  r'history|identity|idle|management|notifications|proxy|privacy|alarms|scripting|sessions|storage|'
                                  r'topSites|webNavigation|webRequest)\b')
# A new key in the manifest gives the extension new powers, so somebody has to add it here on purpose.
COMMON_KEYS = frozenset({'manifest_version', 'name', 'short_name', 'version', 'description', 'default_locale', 'homepage_url',
                         'permissions', 'optional_permissions', 'icons', 'background', 'content_security_policy'})
MANIFEST_KEYS = {
    'chrome': COMMON_KEYS | {'version_name', 'minimum_chrome_version', 'host_permissions', 'optional_host_permissions', 'action'},
    'firefox': COMMON_KEYS | {'browser_specific_settings', 'browser_action'},
}
ALLOWED_SUFFIXES = ('.js', '.json', '.html', '.css', '.png')

TEST_CSP_TOKENS = ('127.0.0.1', 'localhost', '.test')

ALLOWED_URL_HOSTS = frozenset({
    'raw.githubusercontent.com',
    'raw.githack.com',
    'cdn.jsdelivr.net',
    'www.gstatic.com',
    'api64.ipify.org',
})
#: Only a link in the popup that the person opens by a click, never an address that the extension fetches: no script can use it.
ALLOWED_LINK_HOSTS = frozenset({'proxyworkbench.com', 't.me'})
ALLOWED_URL_PREFIXES = (
    'http://user:pass@host:8080',
    'http://[',
)

_FORBIDDEN_JS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ('eval', re.compile(r'\beval\s*\(')),
    ('new_Function', re.compile(r'\bnew\s+Function\b')),
    ('string_timer', re.compile(r'\b(?:setTimeout|setInterval)\s*\(\s*[\'"`]')),
    ('document_write', re.compile(r'\bdocument\.write(?:ln)?\s*\(')),
    ('inner_html', re.compile(r'\.(?:innerHTML|outerHTML)\b')),
    ('insert_adjacent_html', re.compile(r'\binsertAdjacentHTML\s*\(')),
    ('create_contextual_fragment', re.compile(r'\bcreateContextualFragment\s*\(')),
    ('remote_import_scripts', re.compile(r'\bimportScripts\s*\(\s*[\'"`]https?://', re.IGNORECASE)),
)
_INLINE_SCRIPT_RE = re.compile(r'<script\b(?![^>]*\bsrc=)[^>]*>.*?</script>', re.IGNORECASE | re.DOTALL)
_SCRIPT_SRC_RE = re.compile(r'<script\b[^>]*\bsrc=["\']([^"\']+)["\']', re.IGNORECASE)
_LINK_HREF_RE = re.compile(r'<link\b[^>]*\bhref=["\']([^"\']+)["\']', re.IGNORECASE)
_INLINE_EVENT_RE = re.compile(r'\bon(?:click|load|error|change|submit|input|mouseover|focus|blur|keydown|keyup)\s*=', re.IGNORECASE)
_ANCHOR_HREF_RE = re.compile(r'<a\b(?=[^>]*\btarget="_blank")(?=[^>]*\brel="noopener noreferrer")[^>]*\bhref="(https://[^"\s]+)"', re.IGNORECASE)
_URL_LITERAL_RE = re.compile(r'https?://[^\s\'"`<>)]+')
_MSG_REF_RE = re.compile(r'^__MSG_([A-Za-z0-9_]+)__$')
_GECKO_ID_RE = re.compile(r'^(?:[A-Za-z0-9._-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|\{[0-9a-fA-F-]{36}\})$')
_MIN_VER_RE = re.compile(r'^\d+(?:\.\d+)*\*?$')


def _parse_csp_directives(csp: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for raw_part in csp.split(';'):
        tokens = raw_part.strip().split()
        if tokens:
            out[tokens[0].lower()] = tokens[1:]
    return out


def _json_once(data: bytes) -> object:
    """Read JSON and refuse a key that is written twice: browsers silently take the last one."""
    def pairs(items):
        seen: dict = {}
        for key, value in items:
            if key in seen:
                raise ValueError(f'key "{key}" is written twice')
            seen[key] = value
        return seen
    return json.loads(data.decode('utf-8'), object_pairs_hook=pairs)


def _check_names(members: dict[str, bytes], errors: list[str]) -> None:
    lowered: dict[str, str] = {}
    for name in members:
        if name.startswith('_') and not name.startswith('_locales/'):
            errors.append(f'Browsers keep names that start with "_" for themselves: {name}')
        if not name.endswith(ALLOWED_SUFFIXES) and name != 'LICENSE.txt':
            errors.append(f'Unexpected type of file: {name}')
        other = lowered.setdefault(name.lower(), name)
        if other != name:
            errors.append(f'Names differ only in capital letters: {other} and {name}')


def _check_permission_use(manifest: dict, members: dict[str, bytes], errors: list[str]) -> None:
    """Every permission is used and every interface that is used has its permission."""
    code = '\n'.join(data.decode('utf-8', 'replace') for name, data in members.items() if name.endswith('.js'))
    wanted = [item for key in ('permissions', 'optional_permissions') for item in manifest.get(key) or [] if isinstance(item, str)]
    names = [item for item in wanted if item != '<all_urls>' and '://' not in item]
    for name in names:
        use = PERMISSION_USE.get(name)
        if use is None or not use.search(code):
            errors.append(f'Permission {name} is not used by the code')
    for name in sorted(set(_NEEDS_PERMISSION_RE.findall(code)) - set(names)):
        errors.append(f'The code uses {name} without its permission')
    for key in ('permissions', 'host_permissions'):
        items = [item for item in manifest.get(key) or [] if isinstance(item, str)]
        covered = [item for item in items if '://' in item]
        if '<all_urls>' in items and covered:
            errors.append(f'{key}: <all_urls> already covers {", ".join(covered)}')


def _check_csp(csp: object, *, store: bool, errors: list[str]) -> None:
    if not isinstance(csp, str) or not csp.strip():
        errors.append('Missing content_security_policy string')
        return
    directives = _parse_csp_directives(csp)
    script_src = directives.get('script-src', [])
    if script_src != ["'self'"]:
        errors.append(f"CSP script-src must be exactly [\"'self'\"], got {script_src}")
    obj_src = directives.get('object-src', [])
    if obj_src != ["'none'"]:
        errors.append(f"CSP object-src must be exactly [\"'none'\"], got {obj_src}")
    lowered = csp.lower()
    for bad in ("'unsafe-eval'", "'unsafe-inline'", 'wasm-unsafe-eval'):
        if bad in lowered:
            errors.append(f'CSP contains forbidden directive value: {bad}')
    if store:
        for tok in TEST_CSP_TOKENS:
            if tok in lowered:
                errors.append(f'Store CSP contains test-only origin: {tok}')


def _check_url_allowed(url: str) -> bool:
    if url in ('http://', 'https://'):
        return True
    if any(url.startswith(prefix) for prefix in ALLOWED_URL_PREFIXES):
        return True
    m = re.match(r'^https?://([^/:?#]+)', url, re.IGNORECASE)
    if not m:
        return False
    host = m.group(1).lower()
    return host in ALLOWED_URL_HOSTS


def _scan_js_and_html(name: str, data: bytes, all_members: set[str], errors: list[str]) -> None:
    if b'\x00' in data:
        errors.append(f'NUL byte in text member {name}')
        return
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError as exc:
        errors.append(f'Invalid UTF-8 in {name}: {exc}')
        return

    if name.endswith('.js'):
        for code, pat in _FORBIDDEN_JS_PATTERNS:
            if pat.search(text):
                errors.append(f'Forbidden pattern ({code}) in {name}')
        for idx, line in enumerate(text.splitlines(), 1):
            if len(line) > MAX_JS_LINE_LEN:
                errors.append(f'Line {idx} in {name} exceeds {MAX_JS_LINE_LEN} chars (possible minification/obfuscation)')
                break
        for url in _URL_LITERAL_RE.findall(text):
            clean = url.rstrip('.,;:')
            if not _check_url_allowed(clean):
                errors.append(f'Unexpected URL literal in {name}: {clean}')

    elif name.endswith('.html'):
        if _INLINE_SCRIPT_RE.search(text):
            errors.append(f'Inline <script> block forbidden in {name}')
        if _INLINE_EVENT_RE.search(text):
            errors.append(f'Inline event handler forbidden in {name}')
        parent = Path(name).parent
        for src in _SCRIPT_SRC_RE.findall(text):
            if re.match(r'^(?:https?:|data:|//)', src, re.IGNORECASE):
                errors.append(f'Remote or data script forbidden in {name}: {src}')
            else:
                resolved = (parent / src).as_posix()
                if resolved not in all_members:
                    errors.append(f'Script referenced by {name} missing from archive: {resolved}')
        for href in _LINK_HREF_RE.findall(text):
            if re.match(r'^(?:https?:|data:|//)', href, re.IGNORECASE):
                errors.append(f'Remote stylesheet/link forbidden in {name}: {href}')
            else:
                resolved = (parent / href).as_posix()
                if resolved not in all_members:
                    errors.append(f'Linked file referenced by {name} missing from archive: {resolved}')
        links = {url for url in _ANCHOR_HREF_RE.findall(text)
                 if (re.match(r'^https://([^/:?#]+)', url) or [None, ''])[1].lower() in ALLOWED_LINK_HOSTS}
        for url in _URL_LITERAL_RE.findall(text):
            clean = url.rstrip('.,;:')
            if clean not in links and not _check_url_allowed(clean):
                errors.append(f'Unexpected URL literal in {name}: {clean}')


def _check_icons(icons: object, members: dict[str, bytes], label: str, errors: list[str]) -> None:
    if not isinstance(icons, dict) or not icons:
        errors.append(f'Missing {label} icons map')
        return
    for size_key, rel_path in icons.items():
        if not str(size_key).isdigit():
            errors.append(f'Non-numeric icon size key in {label}: {size_key!r}')
            continue
        side = int(size_key)
        if not isinstance(rel_path, str) or rel_path not in members:
            errors.append(f'Icon {rel_path!r} ({label} {side}px) missing from archive')
            continue
        try:
            info = inspect_png(members[rel_path])
        except ValueError as exc:
            errors.append(f'Invalid icon PNG {rel_path}: {exc}')
            continue
        if info['width'] != side or info['height'] != side:
            errors.append(
                f'Icon {rel_path} size mismatch: expected {side}x{side}, got {info["width"]}x{info["height"]}'
            )


def _check_update_url(obj: object, path: str, errors: list[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            full = f'{path}.{k}' if path else k
            if k == 'update_url':
                errors.append(f'Forbidden key {full} in manifest.json')
            _check_update_url(v, full, errors)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _check_update_url(v, f'{path}[{i}]', errors)


def lint_archive(
    archive: Path | bytes,
    *,
    target: str | None = None,
    store: bool = True,
) -> dict:
    """Validate an extension ZIP archive against store rules."""
    errors: list[str] = []
    warnings: list[str] = []
    perms_report: dict[str, object] = {}

    if isinstance(archive, Path):
        if archive.is_symlink() or not archive.is_file():
            return {'ok': False, 'target': target, 'errors': [f'Archive missing or symlink: {archive}'], 'warnings': [], 'permissions': {}, 'locales': 0, 'size': 0}
        raw_bytes = archive.read_bytes()
    else:
        raw_bytes = bytes(archive)

    size = len(raw_bytes)
    if size == 0 or size > MAX_ARCHIVE_BYTES:
        errors.append(f'Archive size out of range (1..{MAX_ARCHIVE_BYTES} bytes): {size}')
        return {'ok': False, 'target': target, 'errors': errors, 'warnings': warnings, 'permissions': {}, 'locales': 0, 'size': size}

    members: dict[str, bytes] = {}
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), 'r') as zf:
            corrupt = zf.testzip()
            if corrupt is not None:
                errors.append(f'Corrupt ZIP entry: {corrupt}')
            names = [info.filename for info in zf.infolist()]
            if names != sorted(names):
                warnings.append('ZIP member names are not sorted')
            for info in zf.infolist():
                name = info.filename
                if name.startswith('/') or '\\' in name or '..' in name.split('/') or name in ('', '.', '..'):
                    errors.append(f'Unsafe ZIP path: {name}')
                    continue
                if stat.S_ISLNK(info.external_attr >> 16):
                    errors.append(f'Symlink entry refused: {name}')
                    continue
                base = Path(name).name
                if base.startswith('.') or '.git' in name.split('/') or base == '__MACOSX':
                    errors.append(f'Hidden/junk file refused: {name}')
                    continue
                if name in members:
                    errors.append(f'Duplicate ZIP entry: {name}')
                    continue
                members[name] = zf.read(info)
    except (zipfile.BadZipFile, OSError, RuntimeError, ValueError) as exc:
        return {'ok': False, 'target': target, 'errors': [f'Invalid ZIP archive: {exc}'], 'warnings': warnings, 'permissions': {}, 'locales': 0, 'size': size}

    if 'manifest.json' not in members:
        errors.append('Missing manifest.json')
        return {'ok': False, 'target': target, 'errors': errors, 'warnings': warnings, 'permissions': {}, 'locales': 0, 'size': size}

    try:
        manifest = _json_once(members['manifest.json'])
    except ValueError as exc:
        errors.append(f'Invalid manifest.json: {exc}')
        return {'ok': False, 'target': target, 'errors': errors, 'warnings': warnings, 'permissions': {}, 'locales': 0, 'size': size}

    if not isinstance(manifest, dict):
        errors.append('manifest.json must be an object')
        return {'ok': False, 'target': target, 'errors': errors, 'warnings': warnings, 'permissions': {}, 'locales': 0, 'size': size}

    _check_update_url(manifest, '', errors)

    mv = manifest.get('manifest_version')
    detected = target or ('chrome' if mv == 3 else 'firefox' if mv == 2 else None)
    if detected not in ('chrome', 'firefox'):
        errors.append(f'Unsupported manifest_version: {mv!r}')
        return {'ok': False, 'target': detected, 'errors': errors, 'warnings': warnings, 'permissions': {}, 'locales': 0, 'size': size}

    for key in sorted(set(manifest) - MANIFEST_KEYS[detected]):
        errors.append(f'Unexpected key in manifest.json: {key}')
    _check_names(members, errors)
    _check_permission_use(manifest, members, errors)

    if detected == 'chrome':
        if mv != 3:
            errors.append(f'Chrome/Edge package must be manifest_version 3, got {mv!r}')
        perms = manifest.get('permissions', [])
        opt_perms = manifest.get('optional_permissions', [])
        host_perms = manifest.get('host_permissions', [])
        opt_host_perms = manifest.get('optional_host_permissions', [])
        perms_report = {
            'permissions': perms,
            'optional_permissions': opt_perms,
            'host_permissions': host_perms,
            'optional_host_permissions': opt_host_perms,
        }
        if perms != list(CHROME_PERMISSIONS):
            errors.append(f'Chrome permissions mismatch: expected {list(CHROME_PERMISSIONS)}, got {perms}')
        bad_req = sorted(FORBIDDEN_REQUIRED_PERMS & set(perms if isinstance(perms, list) else []))
        if bad_req:
            errors.append(f'Forbidden required Chrome permission(s): {", ".join(bad_req)}')
        if opt_perms != list(CHROME_OPTIONAL_PERMISSIONS):
            errors.append(f'Chrome optional_permissions mismatch: expected {list(CHROME_OPTIONAL_PERMISSIONS)}, got {opt_perms}')
        if host_perms != list(CHROME_HOST_PERMISSIONS):
            errors.append(f'Chrome host_permissions mismatch: expected {list(CHROME_HOST_PERMISSIONS)}, got {host_perms}')
        if isinstance(host_perms, list) and '<all_urls>' in host_perms:
            errors.append('Chrome required host_permissions must not include <all_urls>')
        if opt_host_perms != list(CHROME_OPTIONAL_HOST_PERMISSIONS):
            errors.append(f'Chrome optional_host_permissions mismatch: expected {list(CHROME_OPTIONAL_HOST_PERMISSIONS)}, got {opt_host_perms}')
        csp_obj = manifest.get('content_security_policy')
        if not isinstance(csp_obj, dict):
            errors.append('Chrome MV3 content_security_policy must be an object')
        else:
            _check_csp(csp_obj.get('extension_pages'), store=store, errors=errors)
        bg = manifest.get('background')
        sw = bg.get('service_worker') if isinstance(bg, dict) else None
        if not isinstance(sw, str) or sw not in members:
            errors.append(f'Chrome background.service_worker missing from archive: {sw!r}')
        action = manifest.get('action')
        if not isinstance(action, dict):
            errors.append('Missing Chrome action object')
        else:
            popup = action.get('default_popup')
            if not isinstance(popup, str) or popup not in members:
                errors.append(f'Action default_popup missing: {popup!r}')
            _check_icons(action.get('default_icon'), members, 'action.default_icon', errors)
        ver = manifest.get('version', '')
        if not isinstance(ver, str) or not re.fullmatch(r'\d+(?:\.\d+){0,3}', ver):
            errors.append(f'Invalid Chrome numeric version: {ver!r}')
    else:
        if mv != 2:
            errors.append(f'Firefox package must be manifest_version 2, got {mv!r}')
        perms = manifest.get('permissions', [])
        opt_perms = manifest.get('optional_permissions', [])
        perms_report = {
            'permissions': perms,
            'optional_permissions': opt_perms,
        }
        if perms != list(FIREFOX_PERMISSIONS):
            errors.append(f'Firefox permissions mismatch: expected {list(FIREFOX_PERMISSIONS)}, got {perms}')
        bad_req = sorted(FORBIDDEN_REQUIRED_PERMS & set(perms if isinstance(perms, list) else []))
        if bad_req:
            errors.append(f'Forbidden required Firefox permission(s): {", ".join(bad_req)}')
        if opt_perms != list(FIREFOX_OPTIONAL_PERMISSIONS):
            errors.append(f'Firefox optional_permissions mismatch: expected {list(FIREFOX_OPTIONAL_PERMISSIONS)}, got {opt_perms}')
        _check_csp(manifest.get('content_security_policy'), store=store, errors=errors)
        bss = manifest.get('browser_specific_settings')
        gecko = bss.get('gecko') if isinstance(bss, dict) else None
        if not isinstance(gecko, dict):
            errors.append('Missing browser_specific_settings.gecko')
        else:
            gid = gecko.get('id', '')
            if not isinstance(gid, str) or not _GECKO_ID_RE.fullmatch(gid):
                errors.append(f'Invalid gecko.id: {gid!r}')
            min_ver = gecko.get('strict_min_version', '')
            if not isinstance(min_ver, str) or not _MIN_VER_RE.fullmatch(min_ver):
                errors.append(f'Invalid gecko.strict_min_version: {min_ver!r}')
            if store:
                dcp = gecko.get('data_collection_permissions')
                if dcp != {'required': ['none']}:
                    errors.append(
                        f'Firefox store build must declare data_collection_permissions {{"required": ["none"]}}, got {dcp!r}'
                    )
        bg = manifest.get('background')
        scripts = bg.get('scripts') if isinstance(bg, dict) else None
        if not isinstance(scripts, list) or not scripts:
            errors.append('Missing Firefox background.scripts')
        else:
            for script in scripts:
                if not isinstance(script, str) or script not in members:
                    errors.append(f'Firefox background script missing from archive: {script!r}')
        action = manifest.get('browser_action')
        if not isinstance(action, dict):
            errors.append('Missing Firefox browser_action object')
        else:
            popup = action.get('default_popup')
            if not isinstance(popup, str) or popup not in members:
                errors.append(f'browser_action default_popup missing: {popup!r}')
            _check_icons(action.get('default_icon'), members, 'browser_action.default_icon', errors)

    _check_icons(manifest.get('icons'), members, 'icons', errors)

    # Locales
    if manifest.get('default_locale') != 'en':
        errors.append('manifest.default_locale must be "en"')
    locale_count = 0
    en_doc: dict = {}
    for code in EXPECTED_LOCALES:
        lpath = f'_locales/{code}/messages.json'
        if lpath not in members:
            errors.append(f'Missing locale file: {lpath}')
            continue
        try:
            doc = _json_once(members[lpath])
        except ValueError as exc:
            errors.append(f'Invalid JSON in {lpath}: {exc}')
            continue
        if not isinstance(doc, dict):
            errors.append(f'Locale {lpath} must be a JSON object')
            continue
        locale_count += 1
        if code == 'en':
            en_doc = doc
        ext_name = doc.get('ext_name', {}).get('message') if isinstance(doc.get('ext_name'), dict) else None
        ext_desc = doc.get('ext_description', {}).get('message') if isinstance(doc.get('ext_description'), dict) else None
        if not isinstance(ext_name, str) or not 1 <= len(ext_name) <= MAX_EXT_NAME_LEN:
            errors.append(f'{lpath} ext_name length must be 1..{MAX_EXT_NAME_LEN}, got {len(ext_name) if isinstance(ext_name, str) else None}')
        if not isinstance(ext_desc, str) or not 1 <= len(ext_desc) <= MAX_EXT_DESC_LEN:
            errors.append(f'{lpath} ext_description length must be 1..{MAX_EXT_DESC_LEN}, got {len(ext_desc) if isinstance(ext_desc, str) else None}')

    for field in (manifest.get('name'), manifest.get('description'), (manifest.get('action') or manifest.get('browser_action') or {}).get('default_title')):
        if isinstance(field, str):
            m = _MSG_REF_RE.fullmatch(field)
            if m and m.group(1) not in en_doc:
                errors.append(f'Manifest message key missing from en locale: {m.group(1)}')

    # Static JS & HTML scan
    all_names = set(members)
    for name in sorted(members):
        if name.endswith(('.js', '.html')):
            _scan_js_and_html(name, members[name], all_names, errors)

    return {
        'ok': not errors,
        'target': detected,
        'errors': errors,
        'warnings': warnings,
        'permissions': perms_report,
        'locales': locale_count,
        'size': size,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description='Lint browser extension ZIP archive for store rules.')
    parser.add_argument('archive', type=Path)
    parser.add_argument('--target', choices=('chrome', 'firefox'), default=None)
    parser.add_argument('--no-store', action='store_true', help='Skip store-only CSP and data_collection_permissions checks.')
    args = parser.parse_args(argv)
    report = lint_archive(args.archive, target=args.target, store=not args.no_store)
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
