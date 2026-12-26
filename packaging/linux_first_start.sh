#!/bin/sh
# Inside the container. Only the AppImage and the ordinary system tools are available.
set -eu
echo 'Preparing a private home' >&2
unset DISPLAY WAYLAND_DISPLAY
export HOME=/tmp/home APPIMAGE_EXTRACT_AND_RUN=1 PROXY_WORKBENCH_UPDATES=off PROXY_WORKBENCH_LANG=en
mkdir -m 700 "$HOME"
cd "$HOME"
cp /input.AppImage Workbench.AppImage
chmod 700 Workbench.AppImage
app=./Workbench.AppImage
ID=$(head -c 65536 /etc/os-release | sed -n 's/^ID="\{0,1\}\([a-z0-9._-]*\)"\{0,1\}$/\1/p')
test -n "$ID"
printf '%s\0' "$ID"
echo 'Checking the first profile' >&2
"$app" --print-paths > paths || exit 1
cat paths
printf '\0'
echo 'Checking the bundled files' >&2
"$app" doctor --json --api-port 0 --gateway-port 0 > doctor || {
    cat doctor
    printf '\0'
    exit 1
}
cat doctor
printf '\0'
echo 'Opening the local window without a screen' >&2
"$app" --no-browser --no-tray --no-gateway --port 0 --api-port 0 >/dev/null &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
until [ -s Workbench.AppImage.profile/data/gui-address.json ]; do
    kill -0 "$pid"
    sleep 0.2
done
"$app" --status
printf '\0'
"$app" --quit >/dev/null
wait "$pid"
trap - EXIT
printf 'OK'
