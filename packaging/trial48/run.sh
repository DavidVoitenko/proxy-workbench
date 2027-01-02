set -eu
T="$RUNNER_TEMP/trial"; mkdir -p "$T"
git init -q "$RUNNER_TEMP/prev"; (cd "$RUNNER_TEMP/prev"; git fetch -q --depth 1 https://github.com/DavidVoitenko/proxy-workbench.git refs/heads/servers; git checkout -q FETCH_HEAD)
time python packaging/fresh_servers.py --engine "$RUNNER_TEMP/engine" --prev-dir "$RUNNER_TEMP/prev" --out-dir "$T/new" --budget 840 --recheck-wait 60 --recheck-budget 300 --honest-budget 90 --least 100
ls -la "$T/new"; cp -r "$T/new" "$T/list"
python packaging/fresh_iphone.py --screen-lists --dir "$T/new" --least 100
git -C "$RUNNER_TEMP/prev" log -1 --format=%cI
python packaging/trial48/compare.py "$RUNNER_TEMP/engine" "$T" old="$RUNNER_TEMP/prev" new="$T/new"
mkdir "$T/branch"
python packaging/fresh_readme.py --new-dir "$T/new" --prev-dir "$RUNNER_TEMP/prev" --out-dir "$T/branch"
du -sb "$T/branch"; head -30 "$T/branch/README.md" | cut -c1-300
