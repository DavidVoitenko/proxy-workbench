"""Build and verify reproducible store packages and 24-language metadata.

    python3 packaging/stores/build.py

Builds:
  - packaging/stores/packages/proxy-workbench-extension-chrome-store.zip
  - packaging/stores/packages/proxy-workbench-extension-firefox-store.zip
  - packaging/stores/packages/SHA256SUMS
  - all 6 listings.json files and the 24-locale F-Droid Fastlane text tree
  - answers.md of the three extension stores from forms.json
Runs lint_extension.py on both archives and exits non-zero on any error or warning.
Screenshots/graphics are captured separately by capture_assets.py using Playwright + Pillow.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f'Cannot load {path}')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_extension = _load_module('_pwb_build_extension', ROOT / 'packaging' / 'build_extension.py')
generate_listings = _load_module('_pwb_generate_listings', HERE / 'generate_listings.py')
lint_extension = _load_module('_pwb_lint_extension', HERE / 'lint_extension.py')
forms = _load_module('_pwb_store_forms', HERE / 'forms.py')

PACKAGES_DIR = HERE / 'packages'


def build_store_packages(out_dir: Path = PACKAGES_DIR) -> list[dict]:
    out_dir.mkdir(parents=True, exist_ok=True)
    artifacts: list[dict] = []
    sums_lines: list[str] = []

    for target in build_extension.TARGETS:
        payloads = build_extension.collect_target_payloads(target, store=True)
        archive_bytes = build_extension.build_zip_bytes(payloads, store=True)
        digest = hashlib.sha256(archive_bytes).hexdigest()
        zip_name = f'proxy-workbench-extension-{target}-store.zip'
        zip_path = out_dir / zip_name
        zip_path.write_bytes(archive_bytes)

        report = lint_extension.lint_archive(zip_path, target=target, store=True)
        if not report['ok'] or report['warnings']:
            raise RuntimeError(
                f'Store lint failed for {zip_name}: errors={report["errors"]} warnings={report["warnings"]}'
            )

        sums_lines.append(f'{digest}  {zip_name}\n')
        artifacts.append({
            'target': target,
            'name': zip_name,
            'size': len(archive_bytes),
            'sha256': digest,
            'locales': report['locales'],
            'lint_ok': report['ok'],
        })

    (out_dir / 'SHA256SUMS').write_text(''.join(sums_lines), encoding='utf-8')
    return artifacts


def main() -> int:
    packages = build_store_packages()
    listings = generate_listings.write_all(HERE)
    if problems := forms.check():
        raise RuntimeError('Store forms: ' + '; '.join(problems))
    report = {
        'ok': True,
        'packages': packages,
        'listings': listings,
        'answers': forms.write_answers(),
    }
    sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
