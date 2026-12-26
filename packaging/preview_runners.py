"""Find the newest standard GitHub-hosted desktop images in the public runner table."""
import json
import re
import sys

LIMIT = 256 << 10
# No custom labels or larger (paid) runners may be selected by the remote table.
LABEL = re.compile(r'(macos-(?:1[4-9]|2[0-9]|3[0-9])|xcode-(?:1[5-9]|2[0-9]|3[0-9])|windows-20[2-9][0-9](?:-vs20[2-9][0-9])?)(?:-(?:beta|preview))?')


def matrix(raw):
    if len(raw) > LIMIT:
        raise ValueError('Runner list is too large')
    try:
        text = raw.decode('utf-8')
    except UnicodeDecodeError as error:
        raise ValueError('Runner list is not valid UTF-8') from error
    table = text.partition('## Available Images')[2].partition('\n###')[0]
    best = {}
    for line in table.splitlines():
        columns = line.split('|')
        if len(columns) < 6:
            continue
        name, arch, labels = (entry.strip() for entry in columns[1:4])
        for label in re.findall(r'`([a-z0-9-]+)`', labels):
            if not LABEL.fullmatch(label):
                continue
            windows = label.startswith('windows-')
            if arch.lower() != ('x64' if windows else 'arm64'):
                continue
            os_name = 'Windows' if windows else 'macOS'
            preview = bool(re.search(r'\b(beta|preview|rc)\b', name + ' ' + label, re.I))
            priority = (preview, tuple(map(int, re.findall('[0-9]+', label))), label.startswith('macos-'))
            if os_name not in best or priority > best[os_name][0]:
                best[os_name] = priority, dict(runner=label, track='preview' if preview else 'newest available')
    if len(best) != 2:
        raise ValueError('Expected both Windows and macOS in the GitHub runner table')
    return {'include': [best[system][1] for system in sorted(best)]}


if __name__ == '__main__':
    print('matrix=' + json.dumps(matrix(sys.stdin.buffer.read(LIMIT + 1))))
