#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Does with the recipe what the pipeline of fdroiddata does with a new app: format, schema, lint, texts, the build with the
# scanner, and a look into the package. For one commit that is already on GitHub.
#
# Only for .github/workflows/fdroid-lint.yml, in the image that F-Droid makes for its own build server. `fdroid build --on-server`
# removes sudo and locks the root account of the machine it runs on, so this file refuses to start anywhere else.
set -euo pipefail
if [ "${GITHUB_ACTIONS:-}" != true ] || [ ! -f /etc/profile.d/bsenv.sh ] || [ "$(id -u)" != 0 ]; then
  echo 'Only for the image of the F-Droid build server on GitHub' >&2
  exit 2
fi
commit=${1:?Name the full commit}
app=org.proxyworkbench.vpn
here=$(cd "$(dirname "$0")" && pwd)
. /etc/profile.d/bsenv.sh      # ANDROID_HOME, home_vagrant, fdroidserver
say() { printf '\n==== %s ====\n' "$*"; }

say 'The tools of F-Droid, from a commit that its own pipeline trusts'
rm -rf "$fdroidserver"
git clone --quiet --shallow-since=2026-07-13 https://gitlab.com/fdroid/fdroidserver.git "$fdroidserver"
git -C "$fdroidserver" config transfer.fsckObjects true
git -C "$fdroidserver" checkout --quiet -B master a35fdfddd9c66823987a410566a6101186e39c84
git -C "$fdroidserver" pull --quiet origin master --ff-only
git -C "$fdroidserver" log -1 --format='fdroidserver %H %cs'
data=$home_vagrant/fdroiddata
git clone --quiet --depth 1 --filter=blob:none --sparse https://gitlab.com/fdroid/fdroiddata.git "$data"
git -C "$data" sparse-checkout set config srclibs schemas tools
git -C "$data" log -1 --format='fdroiddata %H %cs'
export PATH="$fdroidserver:$PATH" PYTHONPATH="$fdroidserver:$fdroidserver/examples" PYTHONUNBUFFERED=true
export serverwebroot=/tmp      # config.yml of fdroiddata asks for it
apt-get update -qq
apt-get install -y -qq python3-jsonschema python3-markdown-it yamllint > /dev/null

say 'The recipe with the full commit'
mkdir -p "$data/metadata"
python3 -I -B "$here/check_recipe.py" --for-commit "$commit" > "$data/metadata/$app.yml"
version=$(sed -n 's/^CurrentVersionCode: //p' "$data/metadata/$app.yml")
name=$(sed -n 's/^CurrentVersion: //p' "$data/metadata/$app.yml")
cat "$data/metadata/$app.yml"

cd "$data"
say 'Format'
cp "metadata/$app.yml" /tmp/written.yml
fdroid rewritemeta "$app"
diff -u /tmp/written.yml "metadata/$app.yml"
say 'Schema'
python3 -I - "metadata/$app.yml" <<'PY'
import json, sys
import jsonschema
from ruamel.yaml import YAML
with open('schemas/metadata.json', encoding='utf-8') as schema, open(sys.argv[1], encoding='utf-8') as recipe:
    jsonschema.validate(YAML(typ='safe').load(recipe), json.load(schema))
print('Fits schemas/metadata.json')
PY
say 'Lint'
fdroid lint "$app"

say 'Texts and pictures in the source'
python3 tools/check-fastlane.py "$app" > /tmp/texts.json
python3 -I - /tmp/texts.json <<'PY'
import json, re, sys
with open(sys.argv[1], encoding='utf-8') as stream:
    rows = json.load(stream)
for row in rows:
    print(f"{row['severity']:<8} {row['description']}")
languages = [found[1] for row in rows if (found := re.search(r'fastlane (\S+) found$', row['fingerprint']))]
if len(languages) != 24 or any(row['severity'] in ('critical', 'major') for row in rows):
    raise SystemExit(f'Expected texts in 24 languages without a serious remark, found {len(languages)}')
PY
say 'The next version, as F-Droid will look for it'
cp "metadata/$app.yml" /tmp/before.yml
fdroid checkupdates --allow-dirty --verbose "$app" 2>&1 | tail -n 15
diff -u /tmp/before.yml "metadata/$app.yml" || true
cp /tmp/before.yml "metadata/$app.yml"

say 'The build'
cd "$home_vagrant"
mkdir -p metadata build logs tmp unsigned .android
cp "$data/metadata/$app.yml" metadata/
cp -R "$data/srclibs" srclibs
apt-get install -y -qq sudo openjdk-21-jdk-headless > /dev/null
update-alternatives --set java /usr/lib/jvm/java-21-openjdk-amd64/bin/java
chown -R vagrant "$home_vagrant"
path=$(sudo --user vagrant -i printenv PATH)
# sudo drops PYTHONPATH, and `fdroid fetchsrclibs` is a plugin from its folder examples.
vagrant=(sudo --preserve-env --user vagrant env "PATH=$fdroidserver:$path" "PYTHONPATH=$PYTHONPATH" "PYTHONUNBUFFERED=true"
  "HOME=$home_vagrant")
"${vagrant[@]}" fdroid fetchsrclibs "$app:$version" --verbose 2>&1 | tail -n 5
# It scans the source before the build, and afterwards reads the version, the name and the debug marks of the package.
(unset CI; "${vagrant[@]}" fdroid build --verbose --test --refresh-scanner --on-server --no-tarball "$app:$version")

say 'The package'
apk=$home_vagrant/tmp/${app}_$version.apk
ls -l "$apk"
fdroid scanner --verbose --exit-code "$apk"
aapt2=$ANDROID_HOME/build-tools/35.0.1/aapt2
python3 -I -B "$here/check_recipe.py" --apk "$apk" --aapt2 "$aapt2" --tag "v$name"
"$aapt2" dump permissions "$apk"

say 'Compiled parts in the libraries of the engine'
export PATH="$home_vagrant/build/srclib/go/bin:$PATH" GOTOOLCHAIN=local GOFLAGS=-buildvcs=false GOPATH="$home_vagrant/go"
git config --global --add safe.directory '*'
source=$home_vagrant/build/$app
go version
python3 -I -B "$source/packaging/fdroid/check_recipe.py" --engine

say 'The same source once more, without what the first build left behind'
GOCACHE=$(mktemp -d) WITHOUT_TOR=1 OUT_DIR=/tmp/again bash "$source/packaging/fdroid/build.sh" "v$name"
sha256sum "$apk" /tmp/again/workbench-vpn-arm64-unsigned.apk
cmp "$apk" /tmp/again/workbench-vpn-arm64-unsigned.apk
echo 'Both packages have the same bytes'
