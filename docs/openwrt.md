# Proxy Workbench CLI for OpenWrt

This package contains the application itself. For a file to import into an
existing OpenClash installation, see [router profiles](router-profile.md).

**Verification scope.** The offline tests build the project wheel, check the
staged files, run the Makefile's prepare and install commands against a
temporary root, and exercise the installed CLI using the build host's Python.
The SDK package writer, router firmware and device CPU have not been tested.
This is a recipe for a local build. No installable package is published here.

## Check the target first

Use an SDK and package feeds for the exact OpenWrt release, target and
subtarget. Check the [OpenWrt Python recipe](https://github.com/openwrt/packages/blob/master/lang/python/python3/Makefile)
and [cryptography recipe](https://github.com/openwrt/packages/blob/master/lang/python/python-cryptography/Makefile)
on the corresponding feed branch. The current development branch may differ
from a release feed.

- The target needs full `python3` (including SQLite, SSL and asyncio),
  `python3-cryptography` and `ca-bundle`. The interpreter must meet
  `requires-python` in [pyproject.toml](../pyproject.toml).
- Set `TARGET_PYTHON` to the SDK's Python **major.minor**. The build host
  minor is used only when this variable is omitted. The target's native
  `cryptography` must match the exact project pin. Check this before
  building. If the required native package is unavailable, the target is
  unsupported until a matching build is available. The launcher checks
  both the version and a native hashing operation.
- The application and vendored Python modules use `PKGARCH:=all`. The
  interpreter and native dependencies must come from the target feed.
  Never copy a build-machine virtual environment or native extension to
  the router. Check available storage and memory, including the cost of
  Python, native dependencies, databases and exports.

## Prepare the SDK package without root

From a clean source checkout, use an isolated Python environment containing
the project's [requirements](../requirements.txt), pip, setuptools and
wheel. Use the same minor version as the target when possible. The stage
command runs with the existing local dependencies and requires no package
index. It will refuse missing, incompatible or native vendored dependencies.

```sh
work=$(mktemp -d)
python_bin="$(command -v python3)"
make -C packaging/openwrt stage PYTHON="$python_bin" \
  TARGET_PYTHON="$TARGET_PYTHON" OUT="$work/proxy-workbench"
make -C packaging/openwrt verify PYTHON="$python_bin" OUT="$work/proxy-workbench"
```

The output must be a new directory. The package includes a Makefile,
the version derived from the project, a license, a SHA-256 inventory and
the `files/usr` payload. The inventory detects changes since staging.
It is not a publisher signature. Inspect `files/usr/lib/proxy-workbench/runtime.json`
for the selected Python minor, exact native dependency pin and versions of
the bundled pure Python dependencies. The builder checks their wheel tags
and installed RECORD hashes. It excludes desktop keyring support, host
scripts, local installation metadata and compiled extensions. Use the CLI
without an OS credential store. No external VPN core or browser is bundled.

When the build machine has the matching Python and native dependency,
a smoke check can use the staged script directly without an SDK.

```sh
entry="$work/proxy-workbench/files/usr/bin/proxy-workbench"
"$python_bin" -IB "$entry" --version
"$python_bin" -IB "$entry" geo status --data "$work/data" --json
```

Both commands are local. The second reports the state of local country
and provider files. It does not download them.

## Build with a prepared SDK

The [OpenWrt package build rules](https://github.com/openwrt/openwrt/blob/master/include/package.mk)
perform final packaging. In a separate SDK tree with the matching feeds
already available and configured, copy the verified package into a new
package directory and run the SDK build as a regular user.

```sh
test ! -e "$SDK/package/proxy-workbench" || exit 1
cp -R "$work/proxy-workbench" "$SDK/package/proxy-workbench"
make -C "$SDK" package/proxy-workbench/compile V=s
```

Set `SDK` to the prepared SDK path first. Check the SDK's output under
`bin/packages` for the package format and target repository it produced.
The SDK itself may require additional downloads or a prepopulated build
cache. No package manager, flashing, installation or router connection is
part of the local stage or verification steps.

## Run manually

After an operator installs the package, `proxy-workbench` with no arguments
displays CLI help. The package has no init service, autostart, network
listener, firewall rule or configuration hook. Commands that serve traffic
require an explicit invocation. Desktop and GUI startup flags are refused.

Choose a writable private folder on storage with adequate space. The
default is `$HOME/.local/share/proxy-workbench/data`. Use a separate data
directory outside the application tree to keep state across upgrades.

```sh
export PROXY_WORKBENCH_DATA="$HOME/workbench-data"
proxy-workbench --version
proxy-workbench geo status --json
```

An explicit `--data DIR` takes precedence for commands supporting it. The
launcher sets a private process umask. Avoid volatile paths for persistent
data and consider flash write endurance before enabling larger workloads.
