#!/usr/bin/env bash
# One way of packaging/upgrade/desktop.py on a machine of GitHub, with the file that was built there.
set -euo pipefail
way=$1
mkdir -p reports
case "$RUNNER_OS" in
  Linux) new=$(ls dist/*.AppImage);;
  Windows) new=$(ls dist/*-setup.exe);;
  macOS) new=$(ls dist/*.dmg);;
esac
versions=$VERSIONS
[ "$way" = own ] && versions=$(for one in $VERSIONS; do [ "$one" = "${LATEST:-4.7.0}" ] || echo "$one"; done)
check=(python packaging/upgrade/desktop.py "$way" --new "$new" --out "reports/$way.json")
if [ "$RUNNER_OS" = Linux ]; then
  # A desktop has a key store that the login has opened.
  exec dbus-run-session -- bash -c 'printf upgrade | gnome-keyring-daemon --unlock --components=secrets > /dev/null; exec xvfb-run -a "$@"' - "${check[@]}" $versions
fi
exec "${check[@]}" $versions
