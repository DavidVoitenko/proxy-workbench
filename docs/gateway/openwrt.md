# Proxy Workbench on OpenWrt

The SDK recipe builds the application as `proxy-workbench` and an optional
`proxy-workbench-api` service. Install just the first package for manual CLI
use. Installing both leaves the API off until enabled in UCI. Neither package
configures a gateway, firewall, VPN core or desktop. For OpenClash or
HomeProxy imports see [router profiles](router-profile.md).

## Build both packages offline

Use a **trusted, self-contained OpenWrt SDK** for the router's supported
release, target and subtarget. Prepare the official feeds, host tools
and a working `make defconfig` in advance. The SDK needs
`.config`, `tmp/.packageinfo`, the target Python packages, `ca-bundle`,
`procd` and `uci`. Leave `package/proxy-workbench` vacant. Use a disposable
build environment if your SDK contains absolute links or external build
paths. The command runs SDK code and assumes a relocatable SDK.

Run as a regular user on Linux with GNU make, `ip` and util-linux
(`unshare` with `--map-current-user` and `--keep-caps`, plus `setpriv`).
The host must allow unprivileged user and network namespaces. Have the
[project dependencies](../../requirements.txt), pip, setuptools and wheel
installed in the active Python environment. Set `SDK` to the prepared SDK
path. From the project root, choose a **new output directory** outside the
SDK with space for a temporary copy of the SDK and the build.

```sh
python3 -B packaging/openwrt/build.py --sdk "$SDK" --out dist/openwrt
```

The command stages the current checkout, verifies the inventory, selects
both modules and runs `make defconfig` and
`make package/proxy-workbench/compile NO_DEPS=1 V=s` in a private SDK copy
without its previous `bin` tree. The recipe bundles pure Python files, so
the SDK can skip recompiling native dependencies. The target package
manager still resolves them at installation. Each SDK command gets a fresh
network namespace. The wrapper enables only loopback for the SDK's TCP
`fakeroot` and drops the temporary capabilities before running the command.
Missing namespace support or required packages stop the build. This command
performs no feed updates, router access or installation.

Success produces two package files and `dist/openwrt/report.json`. Check
the SDK architecture and runtime versions in that report against the router.
The report includes the package names, versions, architectures, declared
dependencies, paths checked for the CLI and service, file counts, sizes and
SHA-256 digests. Both archives must match the recipe version and release,
declare the required dependencies and have an architecture compatible with
the SDK (including its architecture-independent packages). The verifier
compares every staged payload file and its mode, including the launcher,
Python runtime manifest, init script and disabled UCI defaults. Missing,
duplicate, damaged or mismatched results prevent publication of the pair.
Use a fresh destination for each rebuild.

* **IPK** supports the OpenWrt gzip/tar container with `control.tar.gz` and
  `data.tar.gz` (64 MiB uncompressed per archive). Other containers fail.
* **APK** requires `CONFIG_USE_APK=y` and the SDK's
  `staging_dir/host/bin/apk` with compatible v3 `adbdump` and `extract`
  commands. Local inspection permits unsigned build products in temporary
  storage. It does not authenticate the publisher. Unsupported tool output
  fails the check. Keep signature checks enabled during distribution and
  installation.

**Validation boundary.** The offline build produced both APKs with the
[OpenWrt 25.12.6 armsr/armv8 SDK](https://downloads.openwrt.org/releases/25.12.6/targets/armsr/armv8/)
and its apk-tools 3.0.5. The test used the SDK's packaging tools under
x86-64 emulation in an isolated ARM64 Linux guest. In the corresponding
OpenWrt root filesystem, `apk` installed the CLI with 38 dependencies from
local signed indexes, then installed the optional service. The CLI passed
`--version` and `geo status --json` with Python 3.13.18 and cryptography
46.0.6. Checks covered file ownership and modes, the `pwb` account, disabled
UCI defaults, and removal of the service and CLI separately.

For commit `1e06d48`, the SDK checked 1,249 application files and two
service files. The emulated build logged `libfakeroot.so` loader warnings
for helper commands. After installation, the check verified actual file
ownership and modes. In the same guest, `ubusd` and `procd -S` were running
before package installation. The init script, UCI settings and the
package-created account were tested together in the OpenWrt root filesystem.
After UCI activation, the packaged init script started one process as
`pwb:pwb`. Its only TCP listener was `127.0.0.1:8765` and `/v1/health`
returned HTTP 200 with `state` set to `ok`. On stop, the process exited
with code 0 and the port could be rebound. A subsequent start with UCI
disabled left the port free.

The [APK upgrade](#upgrade-the-application-apks) from `3.2.0_beta6-r2` to
`3.2.0_beta6-r3` used the same SDK and root filesystem in disposable ARM64
guests with loopback only. The package indexes were signed inside the guest.
Checks covered CLI alone and three initial API states (running, manually
stopped with UCI enabled, and disabled in UCI). The running API exited
with code 0. Its port was free until manual start, then the health endpoint
returned HTTP 200 on the custom port 19439. The checks compared the UCI
file byte for byte, boot enablement, account IDs, private file ownership
and modes. A synthetic collection survived in the service database and
SQLite reported a successful integrity check after restart.

This was a package revision change within one application version.
IPK coverage uses simulated archives. These tests involved
no production signing or publication.

Allow room for Python, native dependencies, databases and exports. Consider
RAM and flash write endurance before running workloads.

## Inspect staging separately (optional)

For development, generate just the SDK source directory and inspect it
without compiling packages.

```sh
work=$(mktemp -d)
python_bin="$(command -v python3)"
make -C packaging/openwrt stage PYTHON="$python_bin" SDK="$SDK" OUT="$work/proxy-workbench"
make -C packaging/openwrt verify PYTHON="$python_bin" OUT="$work/proxy-workbench"
cat "$work/proxy-workbench/files/usr/lib/proxy-workbench/runtime.json"
```

Staging reads `python3` and `python3-cryptography` from the SDK's generated
`tmp/.packageinfo`. It records the distribution versions, Python minor
and exact upstream cryptography version in `runtime.json`. Check these
against the router's official packages before deployment. Python must
satisfy [requires-python](../../pyproject.toml). Staging rejects cryptography
older than 42 because the [X.509 verification API](https://cryptography.io/en/42.0.0/x509/verification/)
first appeared in 42.0.0. This rules out feeds with 41.0.7, including the
24.10 package feed checked for `aarch64_generic`. Missing or ambiguous package
versions stop staging. Without `SDK`, staging is for local CLI development
and retains the project's PyPI pin and host Python minor, optionally
overridden with `TARGET_PYTHON` for Python.

The target package manager supplies full Python, SQLite, SSL, asyncio,
the CA bundle and native cryptography. Only the application's wheel and
hash-checked pure Python dependencies are bundled. There is no desktop
keyring. Never copy host extensions or a virtual environment to the router.
The inventory covers the staged files, including the init script and UCI
defaults. It detects local changes and provides no publisher authentication.

On startup the launcher requires the selected Python minor and exact native
cryptography version. It checks SHA-256 and the interfaces for X.509 chain
verification, Ed25519, X25519, AES-GCM and scrypt. If the release lacks
these capabilities, stop deployment and select a compatible supported
release. Do not edit the manifest or skip dependency checks. Restage and
rebuild after a change of Python minor or upstream cryptography version.

## Install separately on the router

Choose the verified files in `dist/openwrt` for the matching target.
Distribute them through your trusted signed package feed. On the router,
with that feed and the matching official feeds configured, use the commands
for the firmware's package manager. Omit the second package for CLI only.

```sh
# opkg firmware
opkg update
opkg install proxy-workbench proxy-workbench-api

# apk firmware
apk update
apk add proxy-workbench proxy-workbench-api
```

For a local IPK installation, transfer the packages through a trusted
channel and supply their exact paths to `opkg install`.

For an offline APK installation, put the two APK files and their signed
`packages.adb` index together in a local directory. Configure the feed's
trusted public key and use the exact index path in the local repository list.
Keep the official dependency feeds available as local mirrors or preinstall
the required packages. A raw APK from the SDK can be unsigned. On a
RAM-backed root, `apk` may also reject files outside a repository.
Keep signature checks enabled.
Run `proxy-workbench --version` on the router before enabling the service.
This exercises the actual native dependency checks.

## Start and stop the optional API

The package installs `/etc/config/proxy_workbench` as a configuration file
and registers the `pwb` service account. The only options are `enabled`
and a decimal `port` from 1024 through 65535. To start on the router,

```sh
uci set proxy_workbench.local.enabled='1'
uci commit proxy_workbench
/etc/init.d/proxy-workbench start
/etc/init.d/proxy-workbench status
wget -qO- http://127.0.0.1:8765/v1/health
```

Look for `running` and a health response with `"state": "ok"`. Startup is
asynchronous, so retry the health check after a few seconds if needed.
With UCI disabled, `start` can leave the service `active with no instances`
and `status` can still exit with code 0. No API process is running in that
state.

The address is fixed to IPv4 loopback. Local processes can reach the
listener. Review the [API permissions](../automation/api.md) before storing private data.
The regular `serve` command starts its job runner and may process queued
jobs. Use `/etc/init.d/proxy-workbench restart` after a port change and
substitute the configured port in the health URL. To start at boot, use
`/etc/init.d/proxy-workbench enable` as well. OpenWrt can enable the init
script during installation. For manual starts only, run
`/etc/init.d/proxy-workbench disable`.

To stop the process now and keep it off across boots and upgrades,

```sh
/etc/init.d/proxy-workbench stop
/etc/init.d/proxy-workbench disable
uci set proxy_workbench.local.enabled='0'
uci commit proxy_workbench
```

The service translates the stop signal into the CLI's normal shutdown
path. For a foreground session without the service package, run
`proxy-workbench serve --host 127.0.0.1 --port 8765` and press Ctrl+C
to stop it. Do not run two servers on the same port or data directory.

## Data and upgrades

The service creates `/etc/proxy-workbench` with owner `pwb:pwb` and mode
`0700` on first start. It stores data under `/etc/proxy-workbench/data`
with umask `077`. The init script leaves existing trees in place. If
ownership or permissions are wrong, inspect the directory before restoring
the intended owner and mode. Never run manual commands as root against
the service's private data.

Manual CLI sessions default to `$HOME/.local/share/proxy-workbench/data`.
Use `PROXY_WORKBENCH_DATA` or an explicit `--data DIR` for another private
location. No arguments display help. Desktop and GUI flags are refused.

Before upgrading, finish any jobs and close manual CLI sessions. Stop
the API and wait for its process to exit before backing up the whole
`/etc/proxy-workbench` directory and `/etc/config/proxy_workbench` privately
with their permissions. Back up manual CLI data separately. Do this before
flashing firmware or resetting the router too.

### Upgrade the application APKs

For OpenWrt 25.12.6 and package revision `3.2.0_beta6-r3`, the API **stays
stopped after the upgrade**, even when UCI is enabled. Both the UCI setting
and the boot links keep their previous values. The next boot can start an
enabled API as usual. A CLI-only installation needs only the CLI upgrade.
Skip the service and UCI steps and omit `proxy-workbench-api` in that case.

To verify shutdown before backup, copy the trusted
[stop helper](../../packaging/openwrt/stop_for_upgrade.py) to
`/root/stop_for_upgrade.py` on the router. Run it as root before taking the
backup. It works with the previous revision too.

```sh
python3 -IB /root/stop_for_upgrade.py
```

The helper asks procd to stop the service, waits up to 30 seconds for
the old process to exit and checks for a restart. If it fails, stop here
and inspect the service and its logs. Both new APKs also run this check
before replacing files on upgrade. An apk transaction can change installed
packages even if the command reports errors.

Use a separate repository list containing just the absolute path to the
trusted local `packages.adb` index for the two new APKs. The example uses
`/root/workbench.list`. Leave system repositories unchanged. With all
dependencies already installed and compatible, this avoids selecting newer
versions of system packages such as procd.

```sh
apk --no-network --repositories-file /root/workbench.list add --upgrade proxy-workbench proxy-workbench-api
apk list --installed proxy-workbench proxy-workbench-api
proxy-workbench --version
uci show proxy_workbench
```

Check the exit status and output at each step. Compare both installed
package revisions with the build report. The CLI version alone does not
include the packaging revision. Keep the service stopped on errors or a
version mismatch. Check for `/etc/config/proxy_workbench.apk-new`, which
can contain the new defaults alongside your edited file. Review any
differences before merging changes.

When ready, start the API only if you intend to run it and UCI is enabled.
Allow a few seconds for startup before checking health.

```sh
/etc/init.d/proxy-workbench start
/etc/init.d/proxy-workbench status
wget -qO- "http://127.0.0.1:$(uci get proxy_workbench.local.port)/v1/health"
```

For IPK firmware, stop the service before upgrading both packages with
opkg. Check the configuration, process status and health after the change.
The APK upgrade hooks and restart checks above are specific to apk.

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
