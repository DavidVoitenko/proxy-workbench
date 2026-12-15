# Windows portable kit

The portable kit is a ZIP for Windows that needs no installer and no administrator rights. Unpack it to a USB stick or any writable folder. The program keeps its data, cache and logs in that folder.

## Contents

```text
proxy-workbench-<version>-windows-x64-portable-kit.zip
└── proxy-workbench-<version>-windows-x64-portable/
    ├── proxy-workbench-gui.exe
    ├── proxy-workbench-cli.exe
    ├── portable-README.txt
    └── proxy-workbench-portable.json
```

The archive can contain only these four files. User data (`data/`, `*.sqlite3`, journals, preferences), keys, VPN profiles, installers and the optional [mihomo core](vpn-distribution.md) are never packed, even if they are in the build folder. The kit ships no `data/`, `cache/` or `logs/` folders. The program creates them at first start.

`proxy-workbench-portable.json` sits next to both executables. `desktop.resolve_layout` looks for the marker in exactly that place, so both programs choose portable mode:

| Situation | Data folder |
| --- | --- |
| `PROXY_WORKBENCH_DATA` is set | that path |
| marker present (as shipped) | `data\`, `cache\`, `logs\` next to the executables |
| marker deleted | `%LOCALAPPDATA%\proxy-workbench` |

## Build

Use the output folder of a verified Windows build. That build must have run `packaging/build_windows.py` without `--no-verify`.

```sh
python packaging/build_portable.py build --dist dist
python packaging/build_portable.py verify dist/proxy-workbench-3.1.0-windows-x64-portable-kit.zip \
    --manifest dist/proxy-workbench-3.1.0-windows-x64.manifest.json
```

The tool reads `proxy-workbench-<version>-windows-x64.manifest.json` from the build folder. It stops with exit code 2 in these cases:

- the manifest does not record a launched GUI, a windowed GUI and a console CLI, or the size and SHA-256 of both executables;
- an executable is missing, is a link, has changed since the build verified it, is not an x64 PE of the recorded subsystem, or matches a pinned external core;
- the build folder or output folder is a link;
- the kit or its `.sha256` file already exists. Nothing is overwritten. Output paths that are symbolic links are not followed.

Each executable is hashed while it is written into the archive. The packed bytes are the verified bytes. The tool then checks the finished archive before publishing it. If any step fails, no output file is left behind.

The archive is reproducible. Member order, timestamps and permissions are fixed, and the marker records the build time from the manifest. The same build therefore produces the same SHA-256. The checksum is written to `<kit>.sha256` in `sha256sum` format, so a user can check a download with `packaging/check_download.py <kit>`.

## Verify or unpack

`verify` reads the archive without running or unpacking anything. It accepts an archive only when all of these are true:

- it contains exactly the four files, inside one folder whose name matches the file name;
- no entry is a link, directory or encrypted entry, uses `..`, starts with `/`, contains `\` or a drive letter, or is a duplicate when case is ignored;
- the marker is a marker that this product writes;
- the executables are x64 programs of the right kind and, with `--manifest`, match the build.

`build_portable.extract_kit(kit, folder)` runs the same check first. It then unpacks only into an empty folder that is not a link, using exclusive creates.

## Signing and publishing

The kit records the executables' signature state from the build manifest. It does not sign anything, and the ZIP itself is unsigned. The kit is not listed in the Windows build manifest. The Scoop contract in `packaging/package_managers.py` expects the existing `-portable.zip` to keep exactly two executables and the opt-in note, where portable mode is off by default. Publish the kit next to its `.sha256` file.

## N32 status

| Part | State |
| --- | --- |
| Portable marker, `--portable`, `PROXY_WORKBENCH_PORTABLE=1`, data next to the program | existing (`proxy_workbench/desktop.py`) |
| Scoop ZIP with portable mode off by default | existing (`packaging/build_windows.py`) |
| Windows portable kit with the marker, verified contents, reproducible checksum | this tool |
| Kit built by `build_windows.py`, CI and release workflow | not yet connected |
| Linux AppImage | missing |
| Auto-update that keeps portable mode | not checked against the kit; needs its own task |
| Signed builds, antivirus false-positive work | separate tasks. The kit only records signing state |
