# Testing and publishing the Python package

The local wheel contains the CLI, browser interface, language packs, privacy guides and bundled catalogs. The project keeps the distribution name `proxy-workbench` and uses the import name `proxy_workbench`. Python 3.11 or newer is required. Do not assume a package on a public index belongs to this project. Check the owner and build provenance first.

## Local check

Start from a clean checkout with no previous build directory. Use an empty output directory. Setuptools includes only the named package data in `pyproject.toml`. The wheel verifier, the frozen programs, the AppImage and the OpenWrt package read the same list through `packaging/package_files.py`. The verifier rejects unexpected package data left over from earlier builds. It also requires every module of the checkout, even when the initial screen does not load it.

A new Python module needs no list. Add a new data file to `package-data`, to `STATIC` in `proxy_workbench/delivery/portable_verify.py` and, for JSON, to `.dockerignore`. If the program reads one of its own modules as text, as it does to install the IPv6 prefix proxy on a server, add that module to `SCRIPTS` in `packaging/package_files.py`. `python -m unittest tests.project.test_package_files tests.delivery.test_publisher_build162` names whatever is missing.

```sh
python -m pip wheel --no-deps --wheel-dir dist .
python packaging/verify_wheel.py dist/*.whl
python -m venv install-test
install-test/bin/python -m pip install dist/*.whl
python packaging/smoke.py install-test/bin/proxy-workbench
```

A release takes `python packaging/repeat_build.py build wheel --into dist` instead of the first line. That wheel has no time of its build inside, so [everybody can build the same file](repeat-build.md).

On Windows use the executables in `install-test\Scripts`. The smoke test uses a temporary data directory and exercises the installed program with a local fixture.

## Offline check

Use an environment with setuptools 69 or newer and wheel installed. Prepare a separate disposable virtual environment with the pinned runtime dependencies and their dependencies already available. Point `VENV` to its absolute path. Run from a clean checkout and keep the installation check outside the checkout so local imports cannot mask missing files.

```sh
python -m pip wheel --no-build-isolation --no-index --no-deps --wheel-dir dist .
python packaging/verify_wheel.py dist/*.whl
"$VENV/bin/python" -m pip install --no-index --no-deps dist/*.whl
(
  unset PYTHONPATH
  cd "$VENV" || exit 1
  bin/proxy-workbench --version && bin/proxy-workbench --help &&
    bin/proxy-workbench profile-gallery check --json
)
```

## Install by name without internet access

On the target computer, use a trusted checkout matching the application
wheel, Python 3.11+ with pip and venv, and the [offline wheel kit](../proxies/offline-kit.md#carry-the-python-dependencies-separately)
for this Python, OS and CPU. Set `WHEELHOUSE` to the kit directory and
`CURRENT_WHEEL` to the application wheel. Obtain `LOCK_SHA256` and
`CURRENT_SHA256` independently from the kit producer and trusted build.
No installed Workbench is needed.

From the checkout, create a private directory outside the source tree.
The following POSIX example includes preview releases. For a stable build
omit `--include-preview` and both uses of `--pre` below.

```sh
DIR=$(mktemp -d "${TMPDIR:-/tmp}/workbench.XXXXXXXX") || exit 1
PYTHON=$(command -v python3)
"$PYTHON" -IB packaging/offline_index.py \
  --wheelhouse "$WHEELHOUSE" --lock-sha256 "$LOCK_SHA256" \
  --wheel "$CURRENT_WHEEL" --sha256 "$CURRENT_SHA256" \
  --index "$DIR/simple" --include-preview
```

The builder checks the application digest, version, wheel records and
runtime pins. It resolves compatible local dependencies from the checkout's
`requirements.txt` and compares the regenerated lock digest to the trusted
one. Only those verified wheels and the application enter the new PEP 503
index. Each wheel link carries its SHA-256. The builder refuses an existing
index. Stop on failure and use a fresh directory for a retry. Keep the
index private and rebuild it from the trusted inputs after any transfer.
An edited HTML page could replace both a wheel link and its hash.

For a disposable test, append `--check-pipx "$(command -v pipx)"` to the
builder command. It runs both installers by name, checks the installed
distribution and CLI versions, runs `pip check` and checks the bundled
profile gallery outside the checkout. The JSON `checks` field includes
both installer versions. Only the index remains. This option needs the
POSIX pipx features listed in the next section.

To keep an installation, choose either command below after setting up this
clean environment. Use a persistent private directory for `DIR` instead of
a temporary one if the installation must survive temporary file cleanup.

```sh
INDEX=$("$PYTHON" -I -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve().as_uri() + "/")' "$DIR/simple")
cd "$DIR" || exit 1
mkdir -m 700 home tmp
offline_install() {
  env -i PATH="$PATH" HOME="$DIR/home" TMPDIR="$DIR/tmp" PIP_CONFIG_FILE=/dev/null \
    PIP_INDEX_URL="$INDEX" PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1 \
    PIPX_HOME="$DIR/pipx" PIPX_BIN_DIR="$DIR/bin" PIPX_MAN_DIR="$DIR/man" \
    PIPX_DISABLE_SHARED_LIBS_AUTO_UPGRADE=1 "$@"
}
```

For a dedicated virtual environment, run

```sh
offline_install "$PYTHON" -m venv "$DIR/venv"
offline_install "$DIR/venv/bin/python" -m pip install proxy-workbench \
  --only-binary=:all: --pre --index-url="$INDEX"
"$DIR/venv/bin/proxy-workbench" --version
```

For a separate pipx installation, run

```sh
offline_install pipx install proxy-workbench --backend pip --skip-maintenance \
  --fetch-python never --python "$PYTHON" \
  --pip-args="--only-binary=:all: --pre --index-url=$INDEX"
"$DIR/bin/proxy-workbench" --version
```

The `file://` index is the only package source. Leave `--no-index` off so pip
can read it. No server, publishing step or change to pip configuration is
required. These checks cover local installation only.

## Check the GUI after a clean Linux install by name

Start a disposable Linux guest with no network adapters. Bring up loopback
inside the guest and mount sysfs. Sign in as a new, unprivileged user with
no Workbench installation. Use a guest image with Python, venv, ensurepip,
pip and pipx already available. The pipx flags below were tested with
pipx 1.18.11 and CPython 3.14.11 on Linux arm64. No display server is required.

Bring the trusted checkout and wheels into the guest as local files. Use the
variables from [Install by name](#install-by-name-without-internet-access).
The dependency lock must match the guest. For Linux, include the keyring
dependencies SecretStorage and Jeepney and compatible cffi and cryptography
wheels. A kit made for macOS will fail validation. Do not add the tray extra.

Run this from the checkout inside the guest, removing `--include-preview`
for a stable release.

```sh
DIR=$(mktemp -d) || exit 1
python3 -IB packaging/offline_index.py \
  --wheelhouse "$WHEELHOUSE" --lock-sha256 "$LOCK_SHA256" \
  --wheel "$CURRENT_WHEEL" --sha256 "$CURRENT_SHA256" \
  --index "$DIR/simple" --include-preview \
  --check-pipx "$(command -v pipx)" --check-gui
```

The check refuses root and any interface besides `lo`. It installs
`proxy-workbench` by name from the private file index with pip and pipx in
separate environments, loads the native dependencies and checks that Pillow
and pystray are absent. It starts the pipx command through a temporary PATH
with `proxy-workbench gui --no-api --no-gateway --port 0`.

A temporary browser handler records the URL passed by the application.
The checker verifies the exact loopback address and instance, fetches the
page and compares each startup script and stylesheet against the wheel.
It opens a GUI session, reads the initial state and stops the server with
Ctrl+C. This mode works without a browser engine. To exercise JavaScript
and the rendered controls, use the [Chrome check](#test-the-installed-interface-in-chrome).

Expect `ok`, `checks.browser_handoff` and `checks.gui_state` to be true,
`checks.gui_http` to be 200 and `checks.gui_exit` to be 0. The report
includes the guest UID and asset count. Only the private index remains.
The checker does not create users, disconnect adapters or edit shell profiles.

## Test the installed interface in Chrome

Use an unprivileged macOS account or the disconnected Linux guest described
above. Use a matching system-specific wheel kit and the same trusted application
wheel. Have Google Chrome already installed and Python Playwright available to
the interpreter running the checker. Neither is added to the application or its
pipx environment. The check uses a fresh Chrome profile and temporary home and
data directories. On macOS this isolates the installation on the current host.

From the trusted checkout, use the [same input variables](#install-by-name-without-internet-access).
Omit `--include-preview` for stable releases.

```sh
DIR=$(mktemp -d) || exit 1
python3 -IB packaging/offline_index.py \
  --wheelhouse "$WHEELHOUSE" --lock-sha256 "$LOCK_SHA256" \
  --wheel "$CURRENT_WHEEL" --sha256 "$CURRENT_SHA256" \
  --index "$DIR/simple" --include-preview \
  --check-pipx "$(command -v pipx)" --check-chrome
```

Choose one of `--check-chrome` and `--check-gui`. The Chrome mode repeats
the installation, URL, asset and startup checks. It opens the verified URL
from the temporary browser handler in headless Chrome. The page must create
its own session and show **Quick start**. The check selects **My website**,
enters a synthetic URL and a count of seven, clicks **Configure in Scan** and
verifies the URL and count in the scan form. The system proxy control is
disabled for this run. No scan starts. Page requests are restricted to the
installed application's loopback origin.

Success adds the browser version in `checks.chrome` and sets
`checks.quick_start` and `checks.configure_in_scan` to true. A missing
browser, a JavaScript error or a failed interaction fails the check. The
private index remains. This checks local installation by name and the browser
handoff without publishing a package or changing the system browser.

## Offline pipx install and upgrade check

Use `packaging/check_pipx.py` from the checkout that produced your wheel.
The check uses real pipx with disposable home, application, shared library,
man page, configuration, cache and data directories. It changes no shell
profile or permanent pipx environment. The temporary installation is removed
after the run. There is no PyPI publication or package-index lookup.

Use Python 3.11 or newer on a POSIX host with pipx supporting `--backend pip`,
`--skip-maintenance` and `--fetch-python never`. The test ran on macOS with
pipx 1.18.11 and Python 3.14.10. On macOS, the checker uses `sandbox-exec`
to deny networking to installer processes and permits only local listening
for the GUI. A temporary Python audit hook checks for a single loopback bind,
outbound network requests and browser launches. It runs only in the disposable
environment, including for pipx launchers that ignore `PYTHONPATH`.

Prepare a local wheelhouse compatible with the Python running the check.
Use the trusted `lock_sha256` for the [offline wheel kit](../proxies/offline-kit.md)
generated for this target and `requirements.txt`. Obtain each application
wheel's SHA-256 from the trusted build manifest. The checker verifies wheel
RECORD entries, requires clean package inputs, compares application files
against the committed Git snapshot, and checks the bundled resources.

```sh
python packaging/check_pipx.py \
  --pipx "$(command -v pipx)" \
  --wheelhouse "$WHEELHOUSE" --lock-sha256 "$LOCK_SHA256" \
  --wheel "$CURRENT_WHEEL" --sha256 "$CURRENT_SHA256" \
  --previous "$OLDER_WHEEL" --previous-sha256 "$OLDER_SHA256"
```

Omit both `--previous` arguments for a fresh installation only. For an
upgrade, pipx first sees only the older application wheel. The check then
adds the current wheel to the same temporary local source and runs
`pipx upgrade proxy-workbench`. Both versions must use the supplied
dependency set. The test verifies a single environment and entry point,
`proxy-workbench --version` and `pip check`.

The installed command starts the GUI on an ephemeral port with
`gui --no-browser --no-api --no-gateway --port 0`. The check matches the
public instance identifier, reads the page, compares its CSS with the wheel
and sends SIGINT, the equivalent of Ctrl+C. A clean process exit is required.
The JSON receipt contains versions, hashes, the Git revision and test
outcomes. It contains no local GUI address or session data.

## Optional release publishing

The repository setting `PUBLISH_PYPI` defaults to disabled. The owner must first control the PyPI project name, create the protected GitHub environment `pypi`, and configure a [PyPI trusted publisher](https://docs.pypi.org/trusted-publishers/using-a-publisher/) for repository `DavidVoitenko/proxy-workbench`, workflow `release.yml`, environment `pypi`. For the first release follow the [pending publisher instructions](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/). A missing project page does not reserve a name.

Only after configuring those controls should the owner set `PUBLISH_PYPI` to `true`. Only a release tag pushed by the repository owner qualifies. The version must match the package. A manual workflow run does not publish to PyPI. The isolated publisher job fetches the previously tested wheel, checks its filename and [build attestation](signing.md) against the workflow and commit, then uses OIDC. No permanent PyPI password or API token belongs in GitHub Secrets.

Keep the variable disabled if you only want GitHub release assets. Test the actual package index installation in an empty environment once a publication is confirmed.
