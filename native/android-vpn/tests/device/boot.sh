#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Starts the disposable emulator "walk", or the one that AVD names, and waits until it can be used:   boot.sh SERIAL GPU [MEMORY in MB]
#
# Android says "boot completed", and a moment later its adbd may start anew. Every command then ends with "device offline" for a
# second or two. So the emulator is ready only when it has also taken the settings and has answered for 20 seconds without a break.
set -eu
serial=$1
gpu=$2
memory=${3:-3072}
avd=${AVD:-walk}
limit=${BOOT_LIMIT:-240}   # seconds for one start, with the time that is spent waiting for adb
pause=${BOOT_PAUSE:-4}

# The machine takes the key of adb at its first start. Without one there it would refuse every command for ever.
mkdir -p "$HOME/.android"
test -s "$HOME/.android/adbkey" || adb keygen "$HOME/.android/adbkey"
adb start-server

booted() { [ "$(timeout 20 adb -s "$serial" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ]; }
usable() {
  booted || return 1
  for scale in window_animation_scale transition_animation_scale animator_duration_scale; do
    timeout 20 adb -s "$serial" shell settings put global "$scale" 0 || return 1
  done
  for _ in 1 2 3 4 5; do
    sleep "$pause"
    booted || return 1
  done
}

for attempt in 1 2 3; do
  nohup emulator -avd "$avd" -port "${serial#emulator-}" -no-window -no-audio -no-boot-anim -no-snapshot -no-metrics -wipe-data \
    -gpu "$gpu" -memory "$memory" > "emulator${AVD:+-$AVD}.log" 2>&1 &
  deadline=$((SECONDS + limit))
  while (( SECONDS < deadline )); do
    if usable; then exit 0; fi
    sleep "$pause"
  done
  echo "Start $attempt did not come to its end"
  tail -3 "emulator${AVD:+-$AVD}.log" || true
  pkill -f "avd $avd" || true
  sleep "$pause"
done
exit 1
