"""Build a portable local Home Assistant app from a fixed set of release files."""
import argparse
import hashlib
from io import BytesIO
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


HERE = Path(__file__).resolve().parent
SLUG = 'proxy_workbench'
FILES = ('config.yaml', 'Dockerfile', '.dockerignore', 'panel.py', 'LICENSE', 'README.md',
         'DOCS.md', 'CHANGELOG.md', 'translations/en.yaml', 'translations/ru.yaml',
         'translations/uk.yaml', 'translations/de.yaml', 'translations/es.yaml',
         'translations/fr.yaml', 'translations/pt.yaml', 'translations/it.yaml',
         'translations/pl.yaml', 'translations/tr.yaml', 'translations/zh-Hans.yaml',
         'translations/zh-Hant.yaml', 'translations/ja.yaml', 'translations/fa.yaml',
         'translations/ar.yaml', 'translations/hi.yaml', 'translations/id.yaml',
         'translations/vi.yaml', 'translations/ko.yaml', 'translations/ur.yaml',
         'translations/bn.yaml', 'translations/uz.yaml', 'translations/kk.yaml',
         'translations/az.yaml', 'translations/my.yaml')


def package(events):
    app = HERE / SLUG
    if app.is_symlink() or (app / 'translations').is_symlink():
        raise ValueError('Expected a local app source tree without symbolic links')
    buffer = BytesIO()
    with ZipFile(buffer, 'w') as archive:
        for name in FILES:
            source = HERE / 'config-events.yaml.example' if events and name == 'config.yaml' else app / name
            if source.is_symlink() or not source.is_file():
                raise ValueError(f'Expected a regular release file: {source}')
            # All release files are text. Keep the ZIP stable across Git checkouts.
            data = source.read_bytes().replace(b'\r\n', b'\n')
            if name == 'config.yaml':
                manifest = data.decode('utf-8')
                version, = re.findall(r'^version: "([0-9]+\.[0-9]+\.[0-9]+)"$', manifest, re.M)
                if (f'slug: {SLUG}' not in manifest.splitlines()
                        or ('homeassistant_api: true' in manifest.splitlines()) != events):
                    raise ValueError('App ID or Core access does not match the selected profile')
            # No local filenames, filesystem timestamps or owner information.
            info = ZipInfo(f'{SLUG}/{name}')
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=ZIP_DEFLATED)
    profile = '-events' if events else ''
    return f'{SLUG}{profile}-{version}.zip', buffer.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=Path.cwd(), help='Existing destination directory')
    parser.add_argument('--events', action='store_true', help='Enable Home Assistant Core access and automatic startup')
    args = parser.parse_args()
    try:
        name, data = package(args.events)
        destination = args.output_dir / name
        with destination.open('xb') as output:
            output.write(data)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f'{hashlib.sha256(data).hexdigest()}  {destination}')


if __name__ == '__main__':
    main()
