#!/bin/sh
# Inside the disposable image only. pipx, the bus, and Sway share no host directories.
set -eu
test "$(id -u)" = 65534
test "$HOME" = /nonexistent
test -f /.dockerenv
cd "$HOME"
mkdir -m 700 .config
export PATH="$HOME/.local/bin:$PATH" PROXY_WORKBENCH_UPDATES=off PROXY_WORKBENCH_LANG=en
# Ubuntu's own wheel satisfies the offline pipx shared environment bootstrap.
export PIP_NO_INDEX=1 PIP_FIND_LINKS="/wheels /usr/share/python-wheels" PIP_DISABLE_PIP_VERSION_CHECK=1
pipx install --system-site-packages 'proxy-workbench[tray]'
proxy-workbench --version
proxy-workbench --print-paths > paths.json
cp /input.AppImage Workbench.AppImage
chmod 700 Workbench.AppImage
APPIMAGE_EXTRACT_AND_RUN=1 ./Workbench.AppImage --print-paths > image-paths.json
python="$(dirname "$(readlink -f "$(command -v proxy-workbench)")")/python"
export XDG_RUNTIME_DIR=/run/user/65534 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/65534/bus
bus=$(dbus-daemon --session --fork --address="$DBUS_SESSION_BUS_ADDRESS" --print-pid=1)
trap 'kill "$bus" 2>/dev/null || true' EXIT
"$python" /checks/verify_linux_desktop.py
"$python" /checks/verify_tray_wayland.py
pipx upgrade proxy-workbench
proxy-workbench --print-paths > after.json
cmp paths.json after.json
pipx uninstall proxy-workbench
test ! -e "$HOME/.local/bin/proxy-workbench"
