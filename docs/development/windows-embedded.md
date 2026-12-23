# Windows x64 ZIP with embedded Python

This separate build uses the official CPython embeddable ZIP, the Workbench
wheel and a locked [offline wheel kit](../proxies/offline-kit.md#carry-the-python-dependencies-separately).
The recipient can start the desktop UI and CLI offline with a regular Windows
account. There is no installer, PyInstaller step, first-run download or pip
bootstrap. The ZIP includes the base application without optional tray or MCP
extras, a VPN core or anyone's profile.

## Build with GitHub Actions

A maintainer can build and check the ZIP without installing Python locally.
Use a trusted checkout. The manual **Windows x64 embedded ZIP** workflow runs
on a Windows x64 runner with read-only repository access. It does not publish
a release or run on pushes, tags or pull requests.

1. In **Settings → Secrets and variables → Actions → Variables**, set both
   repository variables. Use `WINDOWS_EMBED_PYTHON_VERSION` for the exact
   standard CPython release (3.13 or 3.14, including its patch number).
   Use `WINDOWS_EMBED_PYTHON_SHA256` for the 64 hexadecimal digits of the
   independently verified SHA-256 of that release's official
   `python-<version>-embed-amd64.zip`. Update the pair together. The
   regular x64 interpreter for that release must be available to
   `actions/setup-python`.
2. Open **Actions → Windows x64 embedded ZIP → Run workflow**, select the
   trusted ref and start the run. Preview Workbench versions are accepted.
   The runner downloads the pinned archive from python.org, builds the
   Workbench wheel, resolves binary wheels from PyPI, then locks their
   versions and hashes. The lock records this run's dependency selection.
   Review the transitive dependencies before distributing a build.
3. After the run succeeds, download **proxy-workbench-windows-x64-embedded**
   from **Artifacts**. Unpack the Actions download to obtain the original
   product ZIP, its `.zip.sha256`, `requirements.lock` and `receipt.json`.
   Match the inner ZIP's digest to the verification step's final log line.
   Keep the receipt and lock for review. Supply the verified ZIP digest to
   recipients independently, then follow [destination verification](#verify-and-start-on-the-destination).

The verifier uses the locked wheels on the runner. It extracts a separate
copy, checks the CLI version, embedded interpreter and portable paths,
then launches the windowed desktop entry point with the browser, tray,
API and gateway disabled. It checks the loopback page, service catalog,
status and clean shutdown. It moves the extracted folder with a test file
in its profile and repeats those checks under a fresh temporary user home.
Only the original, unchanged ZIP and the three verification files are
uploaded. The ZIP is unsigned. The manual job does not test a browser
window or Windows trust prompts.

## Prepare the inputs

Use a private local NTFS directory on Windows x64. Start from the trusted
checkout that produced the Workbench wheel. The builder requires a regular
64-bit CPython 3.13 or 3.14 release with `packaging` or pip available.
Match **the entire Python version**, including the patch number, to the
embeddable runtime. Build on Windows because the resolver checks ABI tags,
environment markers and extras using the build interpreter.

1. Obtain the unmodified `python-<version>-embed-amd64.zip` from the official
   Python release and its SHA-256 from independently trusted release evidence.
   Keep the original filename. Use the standard build with the GIL.
2. Obtain the matching `proxy_workbench-<version>-py3-none-any.whl` and its
   trusted build digest. To produce the wheel locally, follow the
   [offline wheel check](python-package.md#offline-check) in a clean checkout.
3. Prepare one trusted compatible wheel for each dependency, including
   transitive dependencies and the SOCKS extra. Run the following in
   PowerShell from the checkout using an existing complete build environment.
   Replace the example paths and choose a new kit folder. If a trusted kit
   already exists for this interpreter, reuse it and its separate lock digest.

```powershell
$py = 'C:\Build\venv\Scripts\python.exe'
& $py -B -m proxy_workbench offline-kit create --python-wheels `
    --kit .\python-kit --requirements .\requirements.txt .\local-wheels
```

Save the reported `lock_sha256` separately. The three trusted digests are
inputs to the build. Computing fresh hashes from an unverified delivery
would also accept a replacement. Keep the kit unchanged, with only its
wheels, `requirements.txt` and `requirements.lock`.

## Build offline

Set the paths and replace the three digest placeholders. The output folder
must already exist outside the kit and support hard links. For a preview
Workbench wheel append `--include-preview`.

```powershell
$runtime = 'C:\Build\inputs\python-3.14.10-embed-amd64.zip'
$wheel = 'C:\Build\inputs\proxy_workbench-3.2.0-py3-none-any.whl'
$runtimeHash = '<trusted CPython ZIP SHA-256>'
$wheelHash = '<trusted Workbench wheel SHA-256>'
$lockHash = '<trusted lock_sha256>'
& $py -IB packaging\build_windows_embedded.py `
    --runtime $runtime --runtime-sha256 $runtimeHash `
    --wheel $wheel --wheel-sha256 $wheelHash `
    --wheelhouse .\python-kit --lock-sha256 $lockHash `
    --out C:\Build\out --include-preview
```

The builder checks the runtime's required files, x64 PE types, wheel
records, application resources and dependency lock. It refuses incompatible
wheels, unsafe Windows paths, links, collisions and wheels needing installation
hooks or `.data` relocation. It copies the verified bytes and sets the
runtime's `._pth` to the bundled standard library, runtime and `Lib`.
It never runs input programs. Publication uses a verified temporary file and
refuses an existing output name.

Save the JSON receipt separately and deliver its **zip_sha256** over a
trusted channel. The output is an unsigned
`proxy-workbench-<version>-windows-x64-embedded.zip`. Input hashes and PE
checks do not validate Authenticode or establish publisher identity. This
format is separate from the installer, package manager feeds and conventional
[Windows portable kit](../program/portable.md).

## Verify and start on the destination

Compare the following value with the independently supplied **zip_sha256**
before opening the ZIP. Stop if it differs or if Windows blocks the package.
Use a trusted, approved build and keep system protections enabled.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\proxy-workbench-3.2.0-windows-x64-embedded.zip
```

Extract the entire archive into a fresh, writable, private NTFS directory
with a short path. In the extracted `Proxy Workbench` folder, run

```powershell
.\proxy-workbench-cli.cmd --version
.\proxy-workbench-cli.cmd --print-paths
.\START.cmd
```

Expect `layout.mode` to be `portable`. The desktop host opens the loopback
interface in your browser. To run just the interface from a terminal, use
`.\proxy-workbench-cli.cmd gui --no-browser --no-api --no-gateway` and open
the printed local URL. Checks against remote services need connectivity.

Use the supplied launchers so the [portable profile checks](../program/portable.md#if-startup-is-refused)
run before routing. Keep the marker and the whole folder together.
The launchers check program files against `portable-sha256.json` for changes.
Runtime bytecode caches and the private `data`, `cache` and `logs` directories
are outside this manifest. The manifest travels with the program and cannot
authenticate a modified copy. Keep the working directory private.

Quit the desktop host with `.\proxy-workbench-cli.cmd --quit` before moving
or backing up the folder. Share only the untouched ZIP. If startup reports
damage, stop and verify the original ZIP again. Extract to a new private
directory without merging program files. Back up your private profile before
moving it to the new copy.
