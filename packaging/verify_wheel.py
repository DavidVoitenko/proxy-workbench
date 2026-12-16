"""Verify runtime resources in the wheel, without importing the source checkout."""
import json
from pathlib import Path
import sys
import zipfile


def verify(path):
    with zipfile.ZipFile(path) as wheel:
        names = set(wheel.namelist())
        for filename in ('sources.json', 'source-catalog.json', 'openapi.json', 'vpn-cores.json'):
            value = json.loads(wheel.read(f'proxy_workbench/{filename}'))
            if not value:
                raise ValueError(f'{filename} is empty')
        catalog = json.loads(wheel.read('proxy_workbench/source-catalog.json'))
        if not catalog.get('sources'):
            raise ValueError('the wheel has no built-in source catalog')
        for profile in ('demo-public-api', 'demo-status-page', 'service-basic', 'service-search'):
            if not json.loads(wheel.read(f'proxy_workbench/gallery/{profile}.json')):
                raise ValueError('missing profile gallery entry')
        regions = json.loads(wheel.read('proxy_workbench/data/exit-regions.json'))
        if regions.get('regions', {}).get('DE', [])[:2] != ['de-DE', 'Europe/Berlin']:
            raise ValueError('the wheel has no valid exit-region reference')
        services = json.loads(wheel.read('proxy_workbench/data/service_sets.json'))
        if not services.get('presets') or not services.get('service_sets'):
            raise ValueError('the wheel has no service presets or service sets')
        for name in ('demo.html', 'demo.js', 'demo.css', 'privacy.md', 'privacy.ru.md', 'assets/social-preview.png'):
            if not wheel.read(f'proxy_workbench/demo/{name}'):
                raise ValueError(f'demo/{name} is empty')
        for filename in ('index.html', 'app.js', 'style.css', 'start-guide.js', 'quality-report.js', 'quality.js',
                         'compare.js', 'selection.js', 'quality-changes.js', 'check-plan.js', 'thresholds.js',
                         'share-report.js', 'alerts.js', 'bootstrap.js', 'source-compare.js', 'personal.js',
                         'providers.js', 'gateway-traffic.js', 'gateway-connections.js', 'local-failures.js', 'gateway-lan.js', 'client-examples.js', 'issue-report.js',
                         'group-ports.js', 'profile-gallery.js', 'provider-comparison.js', 'encrypted-views.js', 'provider-trial.js', 'region-report.js', 'redirect-review.js', 'eco.js', 'vpn-preview.js',
                         'version-notice.js', 'quick-start.js', 'glossary.js'):
            if not wheel.read(f'proxy_workbench/ui/{filename}'):
                raise ValueError(f'ui/{filename} is empty')
        for language in ('de', 'es', 'fr', 'it', 'ja', 'pl', 'pt', 'tr', 'uk', 'zh'):
            path = f'proxy_workbench/ui/i18n/{language}.js'
            if path not in names or not wheel.read(path):
                raise ValueError(f'{path} is absent or empty')
    return True


if __name__ == '__main__':
    for argument in sys.argv[1:]:
        verify(argument)
        print(f'wheel resources verified: {Path(argument).name}')
