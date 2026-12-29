#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Get an image, start a fresh emulator on a machine of GitHub and wait until Android is ready.
#
#     emulator.sh 'system-images;android-29;default;x86_64' pixel swiftshader_indirect
#
# The same steps as in .github/workflows/android-tv.yml. The names below stay the same for whoever talks to the emulator.
set -eu

IMAGE=$1 DEVICE=$2 GPU=${3:-swiftshader_indirect}
SDK=${SDK:-/usr/local/lib/android/sdk}
SERIAL=${SERIAL:-emulator-5554}
# avdmanager and the emulator look in different places otherwise.
export ANDROID_AVD_HOME=${ANDROID_AVD_HOME:-/tmp/avd}
[ "${GITHUB_ACTIONS:-}" = true ] || { echo 'Only for a machine of GitHub' >&2; exit 2; }

# The emulator may use the processor directly.
echo 'KERNEL=="kvm", GROUP="kvm", MODE="0666", OPTIONS+="static_node=kvm"' | sudo tee /etc/udev/rules.d/99-kvm4all.rules > /dev/null
sudo udevadm control --reload-rules
sudo udevadm trigger --name-match=kvm

tools="$SDK/cmdline-tools/latest/bin"
export PATH="$SDK/platform-tools:$SDK/emulator:$PATH"
if [ -n "${GITHUB_PATH:-}" ]; then echo "$SDK/platform-tools" >> "$GITHUB_PATH"; fi
mkdir -p "$ANDROID_AVD_HOME" "$HOME/.android"
# The machines of GitHub have accepted the only licence of these images. For another one this step stops.
fetch() { timeout 200 "$tools/sdkmanager" --install emulator platform-tools "$IMAGE" > /dev/null; }
fetch || { echo 'The image did not arrive, once more'; sleep 10; fetch; }
echo no | "$tools/avdmanager" create avd --force --name walk --package "$IMAGE" --device "$DEVICE" > /dev/null

# The machine takes the key of adb at its first start. Without one there it would refuse every command for ever.
test -s "$HOME/.android/adbkey" || adb keygen "$HOME/.android/adbkey"
adb start-server
ready() { [ "$(timeout 20 adb -s "$SERIAL" shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ]; }
for attempt in 1 2; do
  nohup emulator -avd walk -port "${SERIAL#emulator-}" -no-window -no-audio -no-boot-anim -no-snapshot -no-metrics -wipe-data \
    -gpu "$GPU" -memory 3072 > "${RUNNER_TEMP:-/tmp}/emulator.log" 2>&1 &
  machine=$!
  # Time spent waiting for adb counts too, so one emulator without an answer cannot consume the whole job.
  deadline=$((SECONDS + 200))
  while (( SECONDS < deadline )); do
    if ready; then break 2; fi
    sleep 3
  done
  echo "Start $attempt of the emulator did not come to its end"
  tail -5 "${RUNNER_TEMP:-/tmp}/emulator.log" || true
  kill "$machine" || true
  sleep 5
done
ready || { echo '::error title=No emulator::Android did not start twice. Run the failed job again'; exit 1; }
for scale in window_animation_scale transition_animation_scale animator_duration_scale; do
  timeout 20 adb -s "$SERIAL" shell settings put global "$scale" 0
done
sleep 10
