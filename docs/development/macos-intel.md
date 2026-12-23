# Check the Intel Mac app locally

The published 3.2.0 release omitted the Intel app after a startup failure.
This procedure checks a fresh build from the current source tree. It does
not change the release or establish compatibility with a physical Intel Mac.

## What passed under Rosetta

On 18 December 2026, an Apple silicon Mac running macOS 27.2.1 built and
launched the Intel app with Python 3.14.3 and PyInstaller 6.22.3. All 64
Mach-O files contained only the x86_64 slice. The menu bar helper reported
a visible item with nine entries. The app served 17 presets in seven sets
on loopback and a second launch left one instance running.

Python used OpenSSL 3.0.18 on the build host. The frozen app used the
OpenSSL 3.5.10 pair from the Intel `cryptography` build. Both library UUIDs
matched the build inputs. The app extracted from the ZIP started again
with the build-time OpenSSL directory temporarily moved away. All 883
payload entries still matched the original app after this check. The
local test package passed structural checks without installing it.

### External cores on Apple silicon

In a separate check on an M-series Mac, the Intel build of Mihomo 1.19.35
reported that it required AMD64 v3 instructions under Rosetta. The
[architecture check](vpn-distribution.md#move-a-previous-intel-selection-to-apple-silicon)
now selects the native ARM64 core even when the Desktop process is x86-64.
The CLI moved a verified Intel selection in a temporary data directory,
kept the old executable and reported the same ARM64 release from both
Python architectures. Under Rosetta, the three isolated release,
conversion and reissue checks passed with the ARM64 Mihomo and sing-box
executables. This does not establish support for all physical Intel CPUs.

## Prepare a separate Intel environment

Use a private working copy on macOS with the Xcode Command Line Tools.
On Apple silicon, the commands below use an existing Rosetta installation
and a universal2 Python from python.org. Set `PY` to its absolute path.
Start in the root of the working copy with a fresh `dist` directory.

```sh
PY=/Library/Frameworks/Python.framework/Versions/3.14/bin/python3
work=$(mktemp -d)
export HOME="$work/home" TMPDIR="$work/tmp" XDG_CACHE_HOME="$work/cache"
export CFFIXED_USER_HOME="$HOME" PYINSTALLER_CONFIG_DIR="$work/pyinstaller"
export CARGO_HOME="$work/cargo" CLANG_MODULE_CACHE_PATH="$work/clang"
mkdir -p "$HOME" "$TMPDIR" "$XDG_CACHE_HOME"
arch -x86_64 "$PY" -IB -m venv "$work/venv"
intel_python() { arch -x86_64 "$work/venv/bin/python" -IB "$@"; }
intel_python -c 'import platform; assert platform.machine() == "x86_64"'
```

The pinned `cryptography==51.0.1` has no Intel macOS wheel on PyPI. Left
alone, pip compiles it with the OpenSSL of Homebrew, which runs only on the
macOS of the build machine or later. The app promises macOS 11, so
[intel_cryptography.py](../../packaging/intel_cryptography.py) compiles
OpenSSL for macOS 11 and puts it inside the library. It takes the version
and options of the ready wheels and checks the SHA-256 of the source. Put a
Rust toolchain with the `x86_64-apple-darwin` standard library on `PATH`.
CI and the release run the same script before the other dependencies.

```sh
export PATH="$work/venv/bin:$PATH"
intel_python packaging/intel_cryptography.py
intel_python -m pip install -r requirements.txt 'PyInstaller==6.22.3'
intel_python -m pip check
```

## Build and verify

```sh
intel_python packaging/build_macos.py --arch x86_64 --dist dist --no-dmg
codesign --verify --deep --strict 'dist/Proxy Workbench.app'
intel_python packaging/verify_release.py dist/*-macos-x86_64.manifest.json
```

The builder reads the oldest supported macOS of each native file, also of
the packed network component. It stops when one needs a newer system than
`LSMinimumSystemVersion` in `Info.plist` promises. This applies to both
architectures.

The builder checks the packaged explanation helper, starts the app with a
temporary profile, fetches the loopback page and service catalog, and checks
the menu bar and a second launch. Both starts disable the browser and
gateway and request ephemeral ports. With no window session, add
`--no-tray` to the build command. The manifest then records that the menu
bar was unchecked.

With parallel builds each launch check waits for the helper PID from
its own temporary tray log. A compiler staging another helper or a
second build on the same Mac no longer triggers a shutdown warning.

Check `verified.launched`, `verified.detail.bundle_unchanged` and
`verified.detail.second_launch.one_instance` in the manifest. Each should
be true. The [local Installer check](macos-pkg.md) can also verify the
architecture of each executable and library and compare the extracted
payload with the app.

Local ad hoc signatures have no publisher identity. Follow the
[release signing guide](signing.md) for Developer ID and notarization.
