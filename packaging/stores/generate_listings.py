"""Generate 24-language store listings from existing repository translations.

Reads (read-only):
  - copy.yml
  - extensions/browser/_locales/<code>/messages.json and shared/country-text.js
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

_LINK_RE = re.compile(r'\[([^\]]+)\]\([^)]+\)')
_BOLD_RE = re.compile(r'\*\*([^*]+)\*\*')
_CODE_RE = re.compile(r'`([^`]+)`')
_SPACE_RE = re.compile(r'[ \t]{2,}')

SITE = 'https://proxyworkbench.com'
BOT = 'https://t.me/ProxyWorkbenchBot'
CHANNEL = 'https://t.me/ProxyWorkbench'


def _links(readme: dict) -> str:
    """The site, the bot that sets things up and the channel with the news, each with its own words. F-Droid gets none of
    them but the site: it marks an app that leads to a service outside the free software."""
    return '\n'.join([SITE, f"{readme['links.bot']}: {BOT}", f"{readme['links.channel']}: {CHANNEL}"])


_DESKTOP_CAN_KEYS = ('can.proxy', 'can.why', 'can.avoid', 'can.find', 'can.site', 'can.clean')
_ANDROID_KEYS = ('can.proxy', 'can.find', 'android.tv')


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


def _country_labels() -> dict[str, dict[str, str]]:
    """Read the actual popup labels without executing the extension."""
    path = ROOT / 'extensions/browser/shared/country-text.js'
    groups = re.findall(r"^  (\w+): \{\n(.*?)^  \},?", path.read_text(encoding='utf-8'), re.M | re.S)
    return {code: dict(re.findall(r"^    (extplus_sites|extplus_tab): '([^'\n]+)',", block, re.M))
            for code, block in groups}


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


def _build_ext_description(ext: dict, copy: dict, readme: dict, *, include_tab: bool) -> str:
    countries = ext['extplus_sites']
    if include_tab:
        countries += ' / ' + ext['extplus_tab']
    return '\n'.join([
        _clean(ext['ext_description']),
        _clean(ext['honest_browser_only']),
        '',
        f"- {ext['mode_all']} / {ext['mode_sites']}",
        f"- {ext['only_site']}" + (f" / {ext['only_tab']}" if include_tab else ''),
        f"- {ext['source_free']}: {countries}",
        f"- {ext['import_rules']} (SwitchyOmega / ZeroOmega / AutoProxy)",
        f"- {ext['rtc_limit']}",
        '',
        f"{ext['source_gateway']}: {_clean(ext['gateway_hint'])}",
        _clean(ext['honest_nothing_sent']),
        _clean(ext['honest_webrtc_off']),
        f"{ext['check_ip']}: {_clean(ext['check_note'])}",
        '',
        copy['warning'],
        '',
        _links(readme),
    ])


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

    import yaml

    texts = yaml.safe_load((HERE / 'copy.yml').read_text(encoding='utf-8'))
    labels = _country_labels()
    for readme_code, ext_code, bcp47 in LOCALES:
        copy = texts[readme_code]
        ext, readme, site = _load_locale_sources(readme_code, ext_code)
        ext.update(labels[ext_code])
        ext_title = _clean(ext['ext_name'])
        ext_desc_short = _clean(ext['ext_description'])

        stores['chrome-web-store'][ext_code] = {
            'bcp47': bcp47,
            'title': ext_title,
            'short_description': ext_desc_short,
            'description': _build_ext_description(ext, copy, readme, include_tab=False),
        }

        stores['firefox-addons'][ext_code] = {
            'bcp47': bcp47,
            'title': ext_title,
            'summary': ext_desc_short,
            'description': _build_ext_description(ext, copy, readme, include_tab=True),
        }

        stores['edge-addons'][ext_code] = {
            'bcp47': bcp47,
            'title': ext_title,
            'short_description': ext_desc_short,
            'description': _build_ext_description(ext, copy, readme, include_tab=False),
        }

        ms_features = [_clean(readme[k]) for k in _DESKTOP_CAN_KEYS]
        stores['microsoft-store'][readme_code] = {
            'bcp47': bcp47,
            'title': 'Proxy Workbench',
            'short_description': copy['short'],
            'description': '\n\n'.join([copy['intro'], copy['desktop'], copy['warning'], _links(readme)]),
            'features': ms_features,
            'keywords': _build_ms_keywords(site),
        }

        android_title = 'Workbench VPN'
        android_full = '\n\n'.join([
            copy['intro'],
            copy['android'],
            '\n'.join(f'- {_clean(readme[k])}' for k in _ANDROID_KEYS),
            copy['warning'],
            'GPL-3.0-only · https://proxyworkbench.com',
        ])

        stores['google-play'][bcp47] = {
            'readme_code': readme_code,
            'title': android_title,
            'short_description': copy['short'],
            'full_description': android_full + '\n\n' + '\n'.join(_links(readme).split('\n')[1:]),
        }
        stores['fdroid'][bcp47] = {
            'readme_code': readme_code,
            'title': android_title,
            'short_description': copy['short'],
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
