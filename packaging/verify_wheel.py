"""Verify the files in the wheel against the checkout that built it, without importing the application."""
import json
from pathlib import Path
import sys
import zipfile

# python -I leaves out the folder of the script.
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import package_files
finally:
    sys.path.pop(0)


def verify(path):
    expected = package_files.files()
    with zipfile.ZipFile(path) as wheel:
        def resource(name):
            try:
                return wheel.read(name)
            except KeyError as error:
                raise ValueError(f'{name} is absent') from error

        # This includes the modules that only a GUI session, a subcommand or a lazy import loads.
        for name in expected:
            content = resource(name)
            if not content or name.endswith('.json') and not json.loads(content):
                raise ValueError(f'{name} is empty')
        catalog = json.loads(resource('proxy_workbench/source-catalog.json'))
        if not catalog.get('sources'):
            raise ValueError('the wheel has no built-in source catalog')
        regions = json.loads(resource('proxy_workbench/data/exit-regions.json'))
        if regions.get('regions', {}).get('DE', [])[:2] != ['de-DE', 'Europe/Berlin']:
            raise ValueError('the wheel has no valid exit-region reference')
        services = json.loads(resource('proxy_workbench/data/service_sets.json'))
        if not services.get('presets') or not services.get('service_sets'):
            raise ValueError('the wheel has no service presets or service sets')

        # A stale build directory can still reintroduce files excluded by setuptools.
        for entry in wheel.infolist():
            name = entry.filename
            if name.startswith('proxy_workbench/') and not entry.is_dir() and name not in expected:
                raise ValueError(f'unexpected wheel resource: {name}')
    return True


if __name__ == '__main__':
    for argument in sys.argv[1:]:
        verify(argument)
        print(f'wheel resources verified: {Path(argument).name}')
