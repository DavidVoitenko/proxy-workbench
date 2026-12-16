# Proxy Workbench on OpenWrt

The SDK recipe builds the application as `proxy-workbench` and an optional
`proxy-workbench-api` service. Install just the first package for manual CLI
use. Installing both leaves the API off until enabled in UCI. Neither package
configures a gateway, firewall, VPN core or desktop. For OpenClash or
HomeProxy imports see [router profiles](router-profile.md).

## Build both packages offline

Use a **trusted, self-contained OpenWrt SDK** for the router's supported
release, target and subtarget. Prepare the official feeds, host tools,
source cache and a working `make defconfig` in advance. The SDK needs
`.config`, `tmp/.packageinfo`, the target Python packages, `ca-bundle`,
`procd` and `uci`. Leave `package/proxy-workbench` vacant. Use a disposable
build environment if your SDK contains absolute links or external build
paths. The command runs SDK code and assumes a relocatable SDK.

Run as a regular user on Linux with GNU make and util-linux `unshare`
supporting unprivileged user and network namespaces. Have the
[project dependencies](../requirements.txt), pip, setuptools and wheel
installed in the active Python environment. Set `SDK` to the prepared SDK
path. From the project root, choose a **new output directory** outside the
SDK with space for a temporary copy of the SDK and the build.

```sh
python3 -B packaging/openwrt/build.py --sdk "$SDK" --out dist/openwrt
```

The command stages the current checkout, verifies the inventory, selects
both modules and runs `make defconfig` and
`make package/proxy-workbench/compile V=s` in a private SDK copy without
its previous `bin` tree. It runs SDK commands in a network namespace
without external connectivity. Missing namespace support, unavailable
sources or missing packages stop the build. No feed updates, router access
or installation are part of this command.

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

**Validation boundary.** Only a simulated SDK, synthetic IPK archives and
a mock APK tool contract have been tested. No binaries are published here.
The real SDK, native dependencies, installation, service lifecycle and
upgrades on a router still need validation. No firmware or CPU is certified.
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
satisfy [requires-python](../pyproject.toml). Missing or ambiguous package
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

For local installation, transfer the built packages through a trusted
channel, then supply their exact local paths in place of the package names
to `opkg install` or `apk add`. Keep package signature verification enabled.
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

The address is fixed to IPv4 loopback. Local processes can reach the
listener. Review the [API permissions](api.md) before storing private data.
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

Before upgrading, stop the service and back up the data and UCI file
privately with their permissions. Upgrade both packages together. The
package manager tracks the UCI file and the service data stays outside
the package payload. Inspect any configuration merge notices, run
`proxy-workbench --version`, then start and check health again. Back up
data separately before flashing firmware or resetting the router.
