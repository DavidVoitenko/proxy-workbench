"""What of the last list of the new robot stands in its next one."""
import collections, json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'packaging')]
import fresh_known, fresh_servers as fs
from proxy_workbench.unblock.nodes import links
before, after = map(Path, sys.argv[1:])
read = lambda path: {links.parse_link(line).key for line in path.read_text().splitlines() if '://' in line}
now = {node.key for node in fresh_known.previous(after)}
state = fs.fresh_quality.load_stability(after / 'stability.json')
passed = {key for key, (mask, _) in state.entries.items() if mask & 1}
for name in ('reliable.txt', 'fresh.txt'):
    old = read(before / name)
    print(name, len(old), 'answered again', round(100 * sum(key[:16] in passed for key in old) / len(old), 1), 'in the next lists', round(100 * len(old & now) / len(old), 1))
summary = json.loads((after / 'fresh.json').read_text())
print({key: value for key, value in summary.items() if key in ('asked', 'opened', 'answered', 'published', 'carried', 'false_pages', 'recheck', 'deduped')}, 'machines', sum(summary['machines'].values()))
life = fs.fresh_life.load_life(after / 'life.json')
print('entries', len(life), len(state.entries), 'unlisted', sum(bool(entry.gone) for entry in life.values()), 'poor lists', sorted(fs.fresh_sources.poor(summary)))
print('sizes', {path.name: path.stat().st_size for path in after.iterdir() if path.is_file()})
