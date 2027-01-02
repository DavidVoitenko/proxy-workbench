#!/usr/bin/env bash
# One way of packaging/upgrade/computer.py, or broken.py, on a machine of GitHub, with the file that was built there.
set -euo pipefail
way=$1
mkdir -p reports
case "$RUNNER_OS" in
  Linux) new=$(ls dist/*.AppImage);;
  Windows) new=$(ls dist/*-setup.exe);;
  macOS) new=$(ls dist/*.dmg);;
esac
versions=$VERSIONS
case "$way" in
  own) versions=$(for one in $VERSIONS; do [ "$one" = "${LATEST:-4.7.0}" ] || echo "$one"; done);;
  kit) new=$(ls dist/*-portable-kit.zip);;
  broken) versions="${BROKEN:-4.3.0 4.7.0 new}";;
esac
if [ "$way" = broken ]; then
  check=(python packaging/upgrade/broken.py --new "$new" --out reports/broken.json)
else
  check=(python packaging/upgrade/computer.py "$way" --new "$new" --out "reports/$way.json")
fi
if [ "$RUNNER_OS" = Linux ]; then
  # A desktop has a key store that the login has opened.
  exec dbus-run-session -- bash -c 'printf upgrade | gnome-keyring-daemon --unlock --components=secrets > /dev/null; exec xvfb-run -a "$@"' - "${check[@]}" $versions
fi
if [ "$RUNNER_OS" = macOS ] && [ ! -e "$RUNNER_TEMP/upgrade.keychain-db" ]; then
  # The login of a person opens his keychain. Here nobody has logged in, so the account gets one that is open.
  security create-keychain -p upgrade "$RUNNER_TEMP/upgrade.keychain-db"
  security set-keychain-settings "$RUNNER_TEMP/upgrade.keychain-db"
  security unlock-keychain -p upgrade "$RUNNER_TEMP/upgrade.keychain-db"
  security list-keychains -d user -s "$RUNNER_TEMP/upgrade.keychain-db"
  security default-keychain -d user -s "$RUNNER_TEMP/upgrade.keychain-db"
fi
exec "${check[@]}" $versions
