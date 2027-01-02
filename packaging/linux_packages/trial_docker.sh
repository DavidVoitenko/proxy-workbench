#!/bin/bash
# Trial only: the start of the Docker image before and after, and of a portable copy from the sources.
set -euo pipefail
before=$(mktemp -d)
cp -r . "$before/tree"
python3 - "$before/tree/Dockerfile" <<'P'
import re, sys
text = open(sys.argv[1]).read()
plain = re.sub(r'# The base image comes.*?&& groupadd', 'RUN groupadd', text, flags=re.S)
assert 'compileall' not in plain and plain != text
open(sys.argv[1], 'w').write(plain)
P
docker build --quiet --tag pwb:before "$before/tree"
docker build --quiet --tag pwb:after .
docker images pwb
python3 - <<'P'
import statistics, subprocess, time
def run(image, *words, n=9):
    base = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--tmpfs', '/tmp', *words]
    rows = []
    for _ in range(n + 1):
        at = time.perf_counter(); subprocess.run(base, check=True, capture_output=True); rows.append(time.perf_counter() - at)
    return statistics.median(rows[1:])
import platform
for name, words in (('--version', lambda i: (i, '--version')), ('unblock --help', lambda i: (i, 'unblock', '--help')),
                    ('import the window', lambda i: ('--entrypoint', 'python', i, '-c', 'import proxy_workbench.web.app')),
                    ('nothing at all', lambda i: ('--entrypoint', 'true', i))):
    a, b = (run(None, *words('pwb:' + kind)) for kind in ('before', 'after'))
    print(f'DOCKER {platform.machine()} {name}: {a:.2f} s before, {b:.2f} s after', flush=True)
P
