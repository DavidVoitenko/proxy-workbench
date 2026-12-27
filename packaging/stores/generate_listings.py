"""Generate 24-language store listings from existing repository translations.

Reads (read-only):
  - extensions/browser/_locales/<code>/messages.json
  - packaging/readme/<lang>.yml
  - docs/_data/site/<lang>.yml

Writes:
  - packaging/stores/chrome-web-store/listings.json
  - packaging/stores/firefox-addons/listings.json
  - packaging/stores/edge-addons/listings.json
  - packaging/stores/microsoft-store/listings.json
  - packaging/stores/google-play/listings.json
  - packaging/stores/fdroid/listings.json
  - packaging/stores/fdroid/fastlane/metadata/android/<bcp47>/{title,short_description,full_description}.txt
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from proxy_workbench.base import branding  # noqa: E402

# (readme_code, ext_locale_code, fastlane_bcp47)
LOCALES: tuple[tuple[str, str, str], ...] = (
    ('en', 'en', 'en-US'),
    ('ru', 'ru', 'ru-RU'),
    ('uk', 'uk', 'uk'),
    ('pl', 'pl', 'pl-PL'),
    ('de', 'de', 'de-DE'),
    ('fr', 'fr', 'fr-FR'),
    ('es', 'es', 'es-ES'),
    ('pt', 'pt_BR', 'pt-BR'),
    ('it', 'it', 'it-IT'),
    ('tr', 'tr', 'tr-TR'),
    ('ja', 'ja', 'ja-JP'),
    ('zh-CN', 'zh_CN', 'zh-CN'),
    ('fa', 'fa', 'fa-IR'),
    ('ar', 'ar', 'ar'),
    ('hi', 'hi', 'hi-IN'),
    ('id', 'id', 'id'),
    ('vi', 'vi', 'vi'),
    ('ko', 'ko', 'ko-KR'),
    ('ur', 'ur', 'ur'),
    ('bn', 'bn', 'bn-BD'),
    ('uz', 'uz', 'uz'),
    ('kk', 'kk', 'kk'),
    ('az', 'az', 'az-AZ'),
    ('my', 'my', 'my-MM'),
)

LIMITS: dict[str, dict[str, int]] = {
    'chrome-web-store': {'title': 75, 'short_description': 132, 'description': 16000},
    'firefox-addons': {'title': 50, 'summary': 250, 'description': 10000},
    'edge-addons': {'title': 75, 'short_description': 132, 'description': 10000},
    'microsoft-store': {
        'title': 200,
        'short_description': 1000,
        'description': 10000,
        'feature_item': 200,
        'features_max': 20,
        'keyword_item': 40,
        'keywords_max': 7,
        'keyword_words_max': 21,
    },
    'google-play': {'title': 30, 'short_description': 80, 'full_description': 4000},
    'fdroid': {'title': 50, 'short_description': 80, 'full_description': 4000},
}

_SENTENCE_SPLIT_RE = re.compile(r'(?<=[.。।۔။])\s*')
_LINK_RE = re.compile(r'\[([^\]]+)\]\([^)]+\)')
_BOLD_RE = re.compile(r'\*\*([^*]+)\*\*')
_CODE_RE = re.compile(r'`([^`]+)`')
_SPACE_RE = re.compile(r'[ \t]{2,}')

_DESKTOP_CAN_KEYS = (
    'can.button', 'can.country', 'can.speed', 'can.proxy', 'can.ai',
    'can.why', 'can.bank', 'can.double', 'can.guard', 'can.ads',
    'can.find', 'can.site', 'can.clean', 'can.telegram',
)
_DESKTOP_VPN_KEYS = (
    'vpn.button', 'vpn.country', 'vpn.proxy', 'vpn.whole',
    'vpn.sites', 'vpn.guard', 'vpn.double', 'vpn.offline',
)
_ANDROID_KEYS = (
    'android.button', 'android.countries', 'android.check', 'android.opens',
    'android.ai', 'android.proxies', 'android.apps', 'android.own',
    'android.double', 'android.guard', 'android.ads', 'android.calls',
    'android.tv',
)


def _clean(text: str) -> str:
    """Convert README/site markdown snippets into clean plain store prose."""
    out = text.replace('{version}', branding.PRODUCT_VERSION)
    out = _LINK_RE.sub(r'\1', out)
    out = _BOLD_RE.sub(r'\1', out)
    out = _CODE_RE.sub(r'\1', out)
    out = out.replace('\u2014', ': ').replace('!', '.')
    out = out.replace(' .', '.').replace('..', '.')
    out = _SPACE_RE.sub(' ', out).strip()
    return out


def _first_sentence(text: str) -> str:
    parts = [p.strip() for p in _SENTENCE_SPLIT_RE.split(text.strip()) if p.strip()]
    return parts[0] if parts else text.strip()


def _end_sentence(text: str, mark: str = '.') -> str:
    t = text.strip()
    if not t:
        return t
    if t[-1] in '.。।۔။؟?':
        return t
    return t + mark


def _script_mark(text: str) -> str:
    for ch in reversed(text.strip()):
        if ch in '。।۔။':
            return ch
    return '.'


def _android_short(readme: dict, site: dict) -> str:
    """Build a complete, natural Android short description strictly <= 80 chars."""
    intro_first = _clean(_first_sentence(readme['intro.line']))
    mark = _script_mark(intro_first)
    sep = '' if mark == '。' else ' '
    can_button = _clean(readme['can.button'])
    jobs_open = _clean(site['jobs']['open'])
    candidates = [
        f'{_end_sentence(intro_first, mark)}{sep}{_end_sentence(can_button, mark)}',
        f'{_end_sentence(jobs_open, mark)}{sep}{_end_sentence(can_button, mark)}',
        _end_sentence(intro_first, mark),
        _end_sentence(can_button, mark),
    ]
    for item in candidates:
        if 1 <= len(item) <= 80:
            return item
    return intro_first[:80].rstrip()


def _trim_paragraphs_to_limit(header: list[str], bullets: list[str], footer: list[str], limit: int) -> str:
    """Include as many complete bullet lines as fit under `limit` without cutting mid-sentence."""
    base_parts = header + footer
    chosen: list[str] = []
    for bullet in bullets:
        trial = '\n\n'.join(header + ['\n'.join(chosen + [bullet])] + footer)
        if len(trial) <= limit:
            chosen.append(bullet)
    parts = list(header)
    if chosen:
        parts.append('\n'.join(chosen))
    parts.extend(footer)
    text = '\n\n'.join(p for p in parts if p)
    if len(text) <= limit:
        return text
    return '\n\n'.join(p for p in base_parts if p)[:limit].rstrip()


def _load_locale_sources(readme_code: str, ext_code: str) -> tuple[dict, dict, dict]:
    # Only regenerating listings needs PyYAML. Validating shipped JSON does not.
    import yaml

    ext_path = ROOT / 'extensions' / 'browser' / '_locales' / ext_code / 'messages.json'
    readme_path = ROOT / 'packaging' / 'readme' / f'{readme_code}.yml'
    site_path = ROOT / 'docs' / '_data' / 'site' / f'{readme_code}.yml'
    ext_raw = json.loads(ext_path.read_text(encoding='utf-8'))
    ext = {k: v['message'] for k, v in ext_raw.items() if isinstance(v, dict) and 'message' in v}
    readme = yaml.safe_load(readme_path.read_text(encoding='utf-8'))
    site = yaml.safe_load(site_path.read_text(encoding='utf-8'))
    return ext, readme, site


def _build_ext_description(ext: dict, readme: dict, site: dict, *, include_tab: bool) -> str:
    lines = [
        _clean(ext['ext_description']),
        '',
        _clean(readme['intro.what']),
        '',
        f"- {_clean(ext['source_free'])}",
        f"- {_clean(ext['source_own'])}",
        f"- {_clean(ext['source_gateway'])}: {_clean(ext['gateway_hint'])}",
        f"- {_clean(ext['mode_all'])} / {_clean(ext['mode_sites'])}",
        f"- {_clean(ext['only_site'])}",
    ]
    if include_tab:
        lines.append(f"- {_clean(ext['only_tab'])}")
    lines.extend([
        f"- {_clean(ext['import_rules'])} (SwitchyOmega / ZeroOmega / AutoProxy)",
        f"- {_clean(ext['rtc_limit'])}",
        f"- {_clean(ext['visibility'])}",
        '',
        _clean(ext['consent_body']),
        _clean(ext['consent_https_note']),
        '',
        _clean(ext['honest_browser_only']),
        _clean(ext['honest_webrtc_on']),
        _clean(ext['honest_nothing_sent']),
        '',
        _clean(site['footer']['about']),
    ])
    return '\n'.join(lines)


def _build_ms_keywords(site: dict) -> list[str]:
    base = [
        'VPN',
        'proxy',
        'proxy checker',
        'open source',
        'Proxy Workbench',
    ]
    for raw in (site['jobs']['open'], site['jobs']['proxies']):
        val = _clean(raw)
        if val and len(val) <= 40 and val.lower() not in {k.lower() for k in base}:
            base.append(val)
    result: list[str] = []
    words = 0
    for item in base[:7]:
        item_words = len(item.split())
        if len(item) <= 40 and words + item_words <= 21:
            result.append(item)
            words += item_words
    return result


def build_all_listings() -> dict[str, dict[str, dict]]:
    stores: dict[str, dict[str, dict]] = {name: {} for name in LIMITS}

    for readme_code, ext_code, bcp47 in LOCALES:
        ext, readme, site = _load_locale_sources(readme_code, ext_code)
        ext_title = _clean(ext['ext_name'])
        ext_desc_short = _clean(ext['ext_description'])

        stores['chrome-web-store'][ext_code] = {
            'bcp47': bcp47,
            'title': ext_title,
            'short_description': ext_desc_short,
            'description': _build_ext_description(ext, readme, site, include_tab=False),
        }

        stores['firefox-addons'][ext_code] = {
            'bcp47': bcp47,
            'title': ext_title,
            'summary': ext_desc_short,
            'description': _build_ext_description(ext, readme, site, include_tab=True),
        }

        stores['edge-addons'][ext_code] = {
            'bcp47': bcp47,
            'title': ext_title,
            'short_description': ext_desc_short,
            'description': _build_ext_description(ext, readme, site, include_tab=False),
        }

        ms_short = _clean(site['home']['description'])
        ms_header = [
            _clean(readme['intro.line']),
            _clean(readme['intro.what']),
            _clean(readme['intro.vpn']),
            _clean(readme['intro.proxies']),
        ]
        ms_bullets = [f'- {_clean(readme[k])}' for k in _DESKTOP_VPN_KEYS if k in readme]
        ms_footer = [
            _clean(readme['intro.free']),
            _clean(site['footer']['about']),
        ]
        ms_features = [_clean(readme[k]) for k in _DESKTOP_CAN_KEYS if k in readme][:20]
        stores['microsoft-store'][readme_code] = {
            'bcp47': bcp47,
            'title': 'Proxy Workbench',
            'short_description': ms_short,
            'description': _trim_paragraphs_to_limit(ms_header, ms_bullets, ms_footer, 10000),
            'features': ms_features,
            'keywords': _build_ms_keywords(site),
        }

        android_title = 'Workbench VPN'
        android_short = _android_short(readme, site)
        android_header = [
            _clean(readme['intro.line']),
            _clean(readme['intro.what']),
        ]
        android_bullets = [f'- {_clean(readme[k])}' for k in _ANDROID_KEYS if k in readme]
        android_footer = [
            _clean(readme['intro.free']),
            'Android VpnService: creates an encrypted VPN tunnel when you press Connect. No account, no usage tracking, GPL-3.0-only.',
            'https://proxyworkbench.com',
        ]
        android_full = _trim_paragraphs_to_limit(android_header, android_bullets, android_footer, 4000)

        stores['google-play'][bcp47] = {
            'readme_code': readme_code,
            'title': android_title,
            'short_description': android_short,
            'full_description': android_full,
        }
        stores['fdroid'][bcp47] = {
            'readme_code': readme_code,
            'title': android_title,
            'short_description': android_short,
            'full_description': android_full,
        }

    return stores


def validate_listings(store_name: str, listings: dict[str, dict]) -> list[str]:
    """Validate locale completeness and exact store character limits. Returns list of errors."""
    errors: list[str] = []
    if store_name not in LIMITS:
        return [f'Unknown store: {store_name}']
    lim = LIMITS[store_name]

    expected_keys = {
        ext_code if store_name in ('chrome-web-store', 'firefox-addons', 'edge-addons')
        else readme_code if store_name == 'microsoft-store'
        else bcp47
        for readme_code, ext_code, bcp47 in LOCALES
    }
    if set(listings) != expected_keys:
        missing = sorted(expected_keys - set(listings))
        extra = sorted(set(listings) - expected_keys)
        if missing:
            errors.append(f'{store_name}: missing locales {missing}')
        if extra:
            errors.append(f'{store_name}: unexpected locales {extra}')

    for loc, entry in sorted(listings.items()):
        for field, value in entry.items():
            if isinstance(value, str) and '\u2014' in value:
                errors.append(f'{store_name}/{loc}/{field}: contains forbidden em-dash')

        if 'title' in lim:
            title = entry.get('title')
            if not isinstance(title, str) or not 1 <= len(title) <= lim['title']:
                errors.append(f'{store_name}/{loc}/title: length must be 1..{lim["title"]}')

        for field in ('short_description', 'summary', 'description', 'full_description'):
            if field in lim:
                val = entry.get(field)
                if not isinstance(val, str) or not 1 <= len(val) <= lim[field]:
                    got = len(val) if isinstance(val, str) else None
                    errors.append(f'{store_name}/{loc}/{field}: length must be 1..{lim[field]}, got {got}')

        if store_name == 'microsoft-store':
            features = entry.get('features', [])
            if not isinstance(features, list) or not 1 <= len(features) <= lim['features_max']:
                errors.append(f'{store_name}/{loc}/features: count out of range')
            else:
                for idx, feat in enumerate(features):
                    if not isinstance(feat, str) or not 1 <= len(feat) <= lim['feature_item']:
                        errors.append(f'{store_name}/{loc}/features[{idx}]: length out of range')
            keywords = entry.get('keywords', [])
            if not isinstance(keywords, list) or not 1 <= len(keywords) <= lim['keywords_max']:
                errors.append(f'{store_name}/{loc}/keywords: count out of range')
            else:
                words = 0
                for idx, kw in enumerate(keywords):
                    if not isinstance(kw, str) or not 1 <= len(kw) <= lim['keyword_item']:
                        errors.append(f'{store_name}/{loc}/keywords[{idx}]: length out of range')
                    else:
                        words += len(kw.split())
                if words > lim['keyword_words_max']:
                    errors.append(f'{store_name}/{loc}/keywords: total words {words} > {lim["keyword_words_max"]}')

    return errors


def write_all(base_dir: Path = HERE) -> dict[str, int]:
    all_stores = build_all_listings()
    counts: dict[str, int] = {}
    for store_name, listings in all_stores.items():
        errs = validate_listings(store_name, listings)
        if errs:
            raise ValueError('Listing validation failed:\n' + '\n'.join(errs))
        store_dir = base_dir / store_name
        store_dir.mkdir(parents=True, exist_ok=True)
        out_file = store_dir / 'listings.json'
        out_file.write_text(json.dumps(listings, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        counts[store_name] = len(listings)

    # Write F-Droid Fastlane metadata directory for all 24 locales.
    fastlane_root = base_dir / 'fdroid' / 'fastlane' / 'metadata' / 'android'
    for bcp47, entry in sorted(all_stores['fdroid'].items()):
        loc_dir = fastlane_root / bcp47
        loc_dir.mkdir(parents=True, exist_ok=True)
        (loc_dir / 'title.txt').write_text(entry['title'] + '\n', encoding='utf-8')
        (loc_dir / 'short_description.txt').write_text(entry['short_description'] + '\n', encoding='utf-8')
        (loc_dir / 'full_description.txt').write_text(entry['full_description'] + '\n', encoding='utf-8')

    return counts


def main() -> int:
    counts = write_all()
    sys.stdout.write(json.dumps({'ok': True, 'locales_per_store': counts}, ensure_ascii=False, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
