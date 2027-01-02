set -eu
T="$RUNNER_TEMP/trial"; mkdir -p "$T"
read -r MODE RUN < packaging/trial48/run.txt
if [ "$MODE" = later ]; then
  # The two lists of an earlier trial, asked again.
  gh run download "$RUN" --repo "$GITHUB_REPOSITORY" --name trial --dir "$RUNNER_TEMP/then"
  python packaging/trial48/compare.py "$RUNNER_TEMP/engine" "$T" old="$RUNNER_TEMP/then/old" new="$RUNNER_TEMP/then/list"
  exit 0
fi
if [ "$MODE" = seeds ]; then
  python packaging/seed_servers.py --check-alive
  python -m unittest tests.unblock.nodes.test_unblock_world.Packed
  cp proxy_workbench/unblock/seed_servers.json "$T/"
  exit 0
fi
P="$RUNNER_TEMP/prev"; git init -q "$P"; (cd "$P"; git fetch -q --depth 1 https://github.com/DavidVoitenko/proxy-workbench.git refs/heads/servers; git checkout -q FETCH_HEAD; git log -1 --format=%cI)
mkdir -p "$T/old/servers"; cp "$P"/fresh.txt "$P"/reliable.txt "$P"/fresh.json "$T/old/"; cp "$P"/servers/[A-Z][A-Z].txt "$T/old/servers/"
time python packaging/fresh_servers.py --engine "$RUNNER_TEMP/engine" --prev-dir "$P" --out-dir "$T/new" --budget 840 --recheck-wait 60 --recheck-budget 300 --honest-budget 90 --least 100
ls -la "$T/new"; cp -r "$T/new" "$T/list"
python packaging/fresh_iphone.py --screen-lists --dir "$T/new" --least 100
python packaging/trial48/compare.py "$RUNNER_TEMP/engine" "$T" old="$P" new="$T/new"
mkdir "$T/branch"
python packaging/fresh_readme.py --new-dir "$T/new" --prev-dir "$P" --out-dir "$T/branch"
du -sb "$T/branch"; head -30 "$T/branch/README.md" | cut -c1-300; sed -n '/## Where the servers/,/## How to use/p' "$T/branch/README.md"
rm -rf "$T/new"
