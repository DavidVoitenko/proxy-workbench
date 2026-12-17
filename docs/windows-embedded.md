# Windows x64 ZIP with embedded Python

This separate build uses the official CPython embeddable ZIP, the Workbench
wheel and a locked [offline wheel kit](offline-kit.md#carry-the-python-dependencies-separately).
The recipient can start the desktop UI and CLI offline with a regular Windows
account. There is no installer, PyInstaller step, first-run download or pip
bootstrap. The ZIP includes the base application without optional tray or MCP
extras, a VPN core or anyone's profile.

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
$wheel = 'C:\Build\inputs\proxy_workbench-3.2.0b6-py3-none-any.whl'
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
[Windows portable kit](portable.md).

## Verify and start on the destination

Compare the following value with the independently supplied **zip_sha256**
before opening the ZIP. Stop if it differs or if Windows blocks the package.
Use a trusted, approved build and keep system protections enabled.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath .\proxy-workbench-3.2.0b6-windows-x64-embedded.zip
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

Use the supplied launchers so the [portable profile checks](portable.md#if-startup-is-refused)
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
