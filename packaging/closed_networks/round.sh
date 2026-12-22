#!/bin/bash
# While the laboratory is being built: one runner works on several commits in turn, because runners are scarce.
set -u
round=$1 part=$2
cd "$GITHUB_WORKSPACE" || exit 1
if [ "$round" -gt 1 ]; then
  for _ in $(seq 60); do
    git fetch -q origin ci/closed-networks && [ "$(git rev-parse FETCH_HEAD)" != "$(git rev-parse HEAD)" ] && break
    sleep 15
  done
  [ "$(git rev-parse FETCH_HEAD)" = "$(git rev-parse HEAD)" ] && exit 0
  git checkout -q --force FETCH_HEAD
fi
out=/tmp/round-$round
mkdir -p "$out"
{
  git log --oneline -1
  packaging/closed_networks/setup.sh "$RUNNER_TEMP/tools" "$part" || exit 1
  set --
  while read -r order; do [ -n "$order" ] && set -- "$@" --run "$order"; done < "packaging/closed_networks/orders-$part.txt"
  sudo --preserve-env=PYTHONDONTWRITEBYTECODE,PYTHONUTF8,PATH,LD_LIBRARY_PATH,JAVA_HOME "$(which python)" packaging/closed_networks/lab.py \
    --work /tmp/closed-networks --core "$RUNNER_TEMP/tools/mihomo" --archives "$RUNNER_TEMP/tools/archives" \
    --tools "$RUNNER_TEMP/tools" --out "$out" "$@"
} 2>&1 | tee "$out/log.txt"
