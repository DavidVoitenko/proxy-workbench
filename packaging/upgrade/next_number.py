"""Give a build for the update check a higher number than the newest release, as long as it does not have one by itself.

    python packaging/upgrade/next_number.py

An update to the same number is none: neither the program nor the setup would do anything.
"""
import json
from pathlib import Path
import re
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
LATEST = 'https://github.com/DavidVoitenko/proxy-workbench/releases/latest'


def numbers(version):
    return tuple(int(part) for part in version.split('.'))


def main():
    branding = ROOT / 'proxy_workbench/base/branding.py'
    text = branding.read_text(encoding='utf-8')
    now = re.search(r'^PRODUCT_VERSION = "([0-9.]+)"$', text, re.M)[1]
    with urllib.request.urlopen(LATEST, timeout=60) as reply:          # It leads to /releases/tag/vX.Y.Z.
        latest = reply.geturl().rpartition('/v')[2]
    if numbers(now) <= numbers(latest):
        major, minor, _ = numbers(latest)
        new = f'{major}.{minor + 1}.0'
        branding.write_text(text.replace(f'PRODUCT_VERSION = "{now}"', f'PRODUCT_VERSION = "{new}"'), encoding='utf-8')
        project = ROOT / 'pyproject.toml'
        project.write_text(project.read_text(encoding='utf-8').replace(f'version = "{now}"', f'version = "{new}"', 1), encoding='utf-8')
        people = ROOT / 'proxy_workbench/contributors.json'
        people.write_text(people.read_text(encoding='utf-8').replace(json.dumps(now), json.dumps(new), 1), encoding='utf-8')
        now = new
    print(now)


if __name__ == '__main__':
    main()
