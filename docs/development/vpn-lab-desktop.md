# Control a guest TUN from the desktop

This opt-in experiment boots a disposable ARM64 Linux guest on an Apple
Silicon Mac. The **Gateway** tab starts an actual guest tunnel, changes its
profile and requests a clean stop. The guest has no external network device.
The guest loads two approved profiles from the private boot archive and
runs both test endpoints in memory. **Applications on the Mac continue to
use their normal connections.** This experiment provides no host VPN or
internet access.

## Prepare once from a reviewed checkout

Use the [local VM lab inputs](vm-lab.md#repeat-the-offline-tun-experiment)
and the [interactive launcher](vm-launcher.md). Install the Python project
dependencies in a private environment. Use the same checkout for the launcher,
VM scripts and GUI. The script requires the native compiler and ARM64 linker
described in the [guest helper guide](vm-lab.md#separate-guest-helper-and-unprivileged-client).

Choose a private local working directory outside the source tree. Have
`BOOT` point to the unpacked Alpine boot files and `ARCHIVE` to the verified
Linux ARM64 core archive. From the repository root, run as your normal user.

```sh
umask 077
mkdir -m 700 "$LAB"
sh packaging/vm_lab/build.sh "$LAB/IsolatedLinux"
codesign --verify --strict "$LAB/IsolatedLinux"
shasum -a 256 "$LAB/IsolatedLinux"
```

Record the trusted launcher SHA-256 separately as `LAUNCHER_SHA256`.
Keep the launcher and its inputs under your exclusive control.
Verify their provenance before preparing a manifest. A hash created from
unknown inputs does not establish their origin.

```sh
python3 packaging/vm_lab/desktop.py --boot "$BOOT" --archive "$ARCHIVE" \
  --parent "$LAB" --launcher "$LAB/IsolatedLinux" --launcher-sha256 "$LAUNCHER_SHA256"
```

The command creates a new private guest directory and prints JSON with
`directory` and `sha256`. Keep the second value independently of the files.
Do not share the directory. It contains ephemeral test credentials. To enable
the panel for a single GUI process, set `GUEST_DIR` and `GUEST_SHA256` to
these values and run

```sh
PROXY_WORKBENCH_VPN_LAB_DIR="$GUEST_DIR" \
PROXY_WORKBENCH_VPN_LAB_SHA256="$GUEST_SHA256" \
  proxy-workbench gui --data "$LAB/desktop-data" --no-api --no-gateway
```

The environment variables only expose the controls. Opening the page does
not boot a VM. The app verifies the manifest, kernel pin, file identities,
permissions and hashes before each launch. Keep other writers out of the
directory, including processes running as your own user. Virtualization.framework
reopens paths after verification. File checks cannot prevent replacement by
another process with the same privileges during that interval.

## Start, change profile and stop

1. Open **Gateway**, select **Start guest TUN** and confirm. The panel
   shows profile A after both a test delivery and a fresh status reply.
2. Select **Switch test profile** and confirm. A single change from A
   to B is supported. Workbench never retries an uncertain change.
3. Select **Stop guest TUN**. A confirmed restoration requires the guest's
   final STOPPED record and normal launcher exit. A guest error, a stale
   status, a missing reply or a forced stop cannot establish restoration.
4. Closing the browser tab leaves the session running. Reopen the tab
   to follow the same session. Workbench starts shutdown after 155 seconds
   to leave time before the launcher's 180-second ceiling. Closing the app
   requests a stop. A desktop sleep notification invalidates the session.

The owner-only GUI route `POST /api/vpn-lab` accepts `{"action":"status"}`,
`{"action":"start","confirm":true}`, `{"action":"apply","confirm":true}`
and `{"action":"stop"}`. Recovery actions are described below. No paths,
ports, profile data or commands from the request enter the guest. The
standalone v1 API has no VM controls.

## Return after a lost guest

If Desktop loses contact with an active guest, the panel clears the
verified profile. A heartbeat expires after seven seconds. The browser
also clears the indication when the remaining lifetime (`fresh_ms`) runs
out while a request is pending. A temporary failure to reach Desktop
triggers more status checks while the tab is visible. Use **Refresh status**
if polling has stopped. A status check never starts a guest.

After an unexpected launcher exit or a heartbeat timeout, wait for
**Restart with last profile**. Check the last verified profile letter and
confirm within 60 seconds of detection. Desktop waits for the old process
to exit and verifies the original private bundle again. The new VM starts
with A. To recover B, Desktop verifies A first, then switches to B and
checks B before reporting an active session. Each new VM has the same
180-second limit. Cleanup of the lost guest remains unconfirmed.

Recovery is available once per manually started session. The owner route
returns `code: "session_lost"` and, while eligible, a `recovery` object with
the previous profile letter and a random revision. Send
`{"action":"recover","confirm":true,"revision":"<current revision>"}`
to the same route. The offer is consumed before launch, even if verification
fails. Stop, sleep, app exit and an ordinary start also cancel the offer.
No offer is made for an interrupted switch, an invalid reply or a second
loss after recovery. Use **Start guest TUN** to begin again in A. If the
files fail verification, check the original bundle and independent digest
before starting again.

## Allow one automatic restart

Manual recovery remains the default. While A or B is verified, select
**Allow one automatic restart** and confirm separately. The permission
covers only this running session. It stays in Desktop memory when the
browser tab closes. A later successful switch to B updates the recovery
target. **Revoke automatic restart** before a loss to keep the guest
running with manual recovery only. Revoking during recovery stops the
attempt. Use **Stop guest TUN** to end the session.

After an unexpected exit or heartbeat timeout Desktop spends the single
attempt before rechecking the files. It waits for the old launcher to
exit and must launch the replacement within 60 seconds of detection.
The same A and B checks and guest lifetime apply. The panel reports the
attempt and its outcome even if the new guest started between polls.
Cleanup of the original guest remains unconfirmed. A failed attempt or
another loss requires a new manual start. Neither a manual nor an automatic
replacement can receive another permission.

A stop, app exit, sleep, wake or network change reported to Desktop
cancels the permission. An unfinished switch to B or an invalid reply
cannot trigger a restart. While permission is in effect, the standalone
GUI also compares local route addresses and the gap between wall and
monotonic clocks. A changed sample or a clock shift of at least one
second stops the session. These checks cannot detect a network change
that leaves the sampled addresses unchanged without a system notification.

On the same local owner route, read the current `automatic.revision`
when `automatic.state` is `available`. Send
`{"action":"arm","confirm":true,"revision":"<current revision>"}`.
Use `{"action":"disarm","revision":"<current revision>"}` while
`armed` or `restarting`. A stale revision cannot grant permission.
The outcome is `used`, `failed` or `cancelled`. A missing or null
`automatic` object offers no action.

Run `python3 -m unittest tests.vpn.test_vpn_recover182` for the synthetic
owner-route, panel and lifecycle tests. They use local pipes in place
of a VM and need no guest files.

## Repeat the desktop test

Prepare a fresh guest as above and set `GUEST_DIR` and `GUEST_SHA256` from
the same preparation. Use a local installation of Google Chrome and the
Python Playwright package. Run this command from the checkout instead of
launching the manual GUI. The test starts its own desktop server on loopback
and opens a disposable headless browser profile.

```sh
PROXY_WORKBENCH_TEST_CHROME=1 \
PROXY_WORKBENCH_TEST_VM=1 \
PROXY_WORKBENCH_VPN_LAB_DIR="${GUEST_DIR:?}" \
PROXY_WORKBENCH_VPN_LAB_SHA256="${GUEST_SHA256:?}" \
  python3 -m unittest -v tests.vpn.test_vpn_lab_browser139
```

Check for both `OK` and `DESKTOP_GUEST_RECEIPT`. Omitting either test flag
skips the experiment. The test cancels and then confirms startup, reloads
the page with profile A active, cancels and then confirms the switch to B,
and stops the same VM. The panel must clear the profile and report restoration.
The launcher must exit with code zero.

## Verification scope

The opt-in [lost guest test](../../tests/project/test_vpn_lab_browser178.py) uses the
same environment as the browser test above. Run
`python -m unittest tests.project.test_vpn_lab_browser178` with that environment.
On Apple Silicon, Chrome selected A and then B in an isolated Linux guest.
After the launcher exited abruptly, Desktop removed the verified state.
Cancelling recovery did not boot a guest. After confirmation a new guest
restored B and reported cleanup on stop. No host routing was changed.

The independent [console verifier](vm-lab.md) checks two deliveries through
the guest TUN, zero direct deliveries and confirmed cleanup. The receipt must
show `START`, `STATUS`, `APPLY`, `STATUS`, `STOP` in order. Additional status
checks can occur while each profile is active. Restoration refers only to
the guest. A separate stop before startup also completed with no markers.

The guest uses a restricted C admission helper.
The [Rust runtime](vpn-helper.md) remains a separate component.
No host service, system tunnel, user exit or network preference is installed.
