#!/bin/sh
# Get and build everything that the laboratory needs. Only this step uses the network: pinned archives of Mihomo with
# their SHA-256 from proxy_workbench/vpn-cores.json, and Go modules that the checksum database of Go vouches for.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
tools=${1:?folder for the programs}
mkdir -p "$tools/archives" "$tools/go"
python3 - "$here/../../proxy_workbench/vpn-cores.json" "$tools/archives" <<'PY'
import gzip, hashlib, json, os, pathlib, subprocess, sys
pins, folder = json.load(open(sys.argv[1])), pathlib.Path(sys.argv[2])
for section, target in (('targets', 'linux-amd64'), ('compatible', 'linux-amd64-compatible')):
    pin = pins.get(section, {}).get(target)
    if not pin:
        continue
    path = folder / pin['archive']
    if not path.exists():
        subprocess.run(['curl', '-q', '-fsSL', '--proto', '=https', '--retry', '4', '-o', str(path),
                        f'https://github.com/MetaCubeX/mihomo/releases/download/{pins["version"]}/{pin["archive"]}'], check=True)
    if hashlib.sha256(path.read_bytes()).hexdigest() != pin['archive_sha256']:
        raise SystemExit('SHA-256 mismatch: ' + pin['archive'])
    if section == 'targets':
        core = folder.parent / 'mihomo'
        core.write_bytes(gzip.decompress(path.read_bytes()))
        os.chmod(core, 0o755)
PY
export CGO_ENABLED=0 GOBIN="$tools"
for name in filter world bridge; do (cd "$here/$name" && go vet . && go test ./... && go build -trimpath -o "$tools/$name" .); done
go install github.com/amnezia-vpn/amneziawg-go@v0.2.19
if [ "${2:-}" = phone ]; then
  unset GOBIN
  mkdir -p "$tools/phone"
  python3 "$here/phone/build.py" "$tools/phone"
  cp "$tools/bridge" "$tools/phone/bridge"
fi
"$tools/mihomo" -v
