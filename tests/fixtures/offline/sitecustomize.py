"""Install the runner's socket guard in Python children, before user imports."""
import os
from pathlib import Path
import runpy

if 'WORKBENCH_TEST_OFFLINE_LOG' in os.environ:
    _log = Path(os.environ['WORKBENCH_TEST_OFFLINE_LOG'])
    _case = os.environ.get('WORKBENCH_TEST_OFFLINE_CASE', 'discovery')

    def _record(operation):
        with _log.open('a', encoding='utf-8') as stream:
            stream.write(f'{_case} {operation}\n')

    try:
        # Do not import the application. Tests measure the child import graph.
        _module = runpy.run_path(str(Path(__file__).resolve().parents[2] / 'support/offline_guard.py'))
        _guard = _module['guard_sockets'](_record, no_route=True)
        _guard.__enter__()
    except BaseException:
        # Python normally logs and ignores errors from sitecustomize.
        _record('guard initialization failed')
        raise SystemExit(1)
