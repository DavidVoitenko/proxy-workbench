"""How many servers of an earlier list still open a page. Counts only, no addresses."""
import collections, json, sys
from pathlib import Path
sys.path[:0] = ['.', 'packaging']
import fresh_servers as fresh
from proxy_workbench.unblock.nodes import links
nodes = [links.parse_link(line) for line in Path('first.txt').read_text().splitlines()]
rows, asked, opened = fresh.run_engine(Path(sys.argv[1]), nodes)
print('AGE asked', asked, 'still open', opened, 'countries', len({row.country for row in rows}))
