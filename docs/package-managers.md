# Package manager manifests

`packaging/package_managers.py` turns a release that was already built and
verified on this machine into manifests for three package managers. It writes
text for a person to review. It downloads nothing, uploads nothing and opens no
pull request anywhere.

```
python packaging/package_managers.py --dist dist --out build/package-managers
python packaging/package_managers.py --dist dist --out out --target winget --target scoop
```

| Target | Artifact | Output |
| --- | --- | --- |
| `winget` | `proxy-workbench-<v>-windows-x64-setup.exe` (Inno Setup, per user) | `winget/<PackageIdentifier>/<v>/` with the version, installer and `en-US` locale files, manifest schema 1.6.0 |
| `scoop` | `proxy-workbench-<v>-windows-x64-portable.zip` | `scoop/proxy-workbench.json`: `proxy-workbench` on PATH runs `proxy-workbench-cli.exe`, and a Start menu shortcut opens `proxy-workbench-gui.exe` |
| `homebrew` | `proxy-workbench-<v>-macos-<arch>.dmg` for `arm64` and/or `x86_64` | `homebrew/proxy-workbench.rb`, a **draft** cask |

Next to the files, `package-managers.json` records the version, the artifact
and SHA-256 behind each target, whether the Windows binaries carried a
verified signature, the SHA-256 of every generated file and `submitted: false`.

## What it accepts

Only a local folder that holds the build manifests written by
`build_windows.py` (`proxy-workbench-<v>-windows-x64.manifest.json`) and
`build_macos.py` (`proxy-workbench-<v>-macos-<arch>.manifest.json`), with the
artifacts beside them. Before any digest is copied into a package manifest:

- the folder, every manifest and every artifact must be real files rather than links;
- each manifest must be for the requested version (default: `branding.PRODUCT_VERSION`), and the version must be plain `X.Y.Z`;
- `verify_release.verify_manifest` hashes every artifact again and checks its size, SHA-256 and signature claim. A claim that this machine cannot confirm counts as a failure;
- artifact names must be exactly the names the build scripts produce, with nothing extra;
- Windows: the manifest must record a windowed GUI and a console CLI. The portable zip must hold exactly `proxy-workbench-gui.exe`, `proxy-workbench-cli.exe` and `portable-README.txt` at its root. Both executables inside the zip must have the same SHA-256 as the verified standalone files and must be x64 (AMD64) PE images with the right subsystem;
- Windows installer: `packaging/windows-installer.iss` is read for the facts the winget manifest depends on: the AppId (from which `ProductCode` `<AppId>_is1` is derived), the executable names, `OutputBaseFilename`, `PrivilegesRequired=lowest`, `ArchitecturesAllowed=x64compatible` and the publisher. If any of them changes, the generator stops until it is updated;
- macOS: verification runs with `require_notarized`. The disk image needs a verified Developer ID signature and a notarization claim that `xcrun stapler validate` backs. The app inside the zip must also be signed by the same publisher and stapled. The manifest's `arch` must match its file name, and both architectures must share one publisher;
- right before writing, every artifact a manifest refers to is hashed once more. A file swapped after verification stops the run.

If any requested target cannot be produced, the command exits with status 1,
prints the reason and writes nothing. The output folder must be new or empty,
so an earlier result is never overwritten.

## No values injected from outside

Download URLs are not accepted as input. They are always
`<branding.PROJECT_URL>/releases/download/v<version>/<file>`, which is the
pattern the README links already use. Every value placed in YAML, JSON or Ruby
must fully match a strict pattern: version, SHA-256, file names, URLs, the
winget identifier (`--package-id`, letters, digits and `-` around a single dot)
and the description taken from `pyproject.toml`. Quotes, backslashes, `#`,
braces and line breaks cannot get through. The Ruby writer also refuses those
characters itself.

## A Mac build that is not signed and notarized is never a cask

A release built with `build_macos.py --no-sign`, or signed but not notarized,
gets no cask. Not as a draft and not with a warning. The `homebrew` target
fails, so with the default target list (all three) the whole run fails. For
such a release, ask for `--target winget --target scoop` only.

## Limits (to check before any submission)

- The format details are written from memory of the public schemas and are not checked against the winget, Scoop or Homebrew validators here (that would need network access and those tools): winget manifest version 1.6.0, `InstallerType: inno`, `Scope: user`, and Homebrew `on_arm`/`on_intel` blocks with `depends_on arch:` for a single architecture. Run `winget validate`, `scoop` checks and `brew audit --new --cask` before submitting.
- `ProxyWorkbench.ProxyWorkbench` is a placeholder winget identifier, not a registered one. Choose the real one with `--package-id`.
- The URLs assume that the files will be attached to a GitHub release tagged `v<version>` under the same names. The generator does not check that such a release exists.
- A signed Windows release can only be verified where `signtool` runs (Windows). On another system its signature claim cannot be confirmed, so the run is refused instead of being trusted.
- Not generated: Scoop `checkver`/`autoupdate`, winget `Commands`/`InstallModes`/`ReleaseNotesUrl`, and a Homebrew `zap` stanza. They need decisions or paths that this repository does not state.
- A minimum macOS version is not declared, because no build file states one.
- Linux packages (deb, rpm, AUR, Flatpak) are not covered.

## Tests

`tests/test_package_managers.py` builds synthetic releases in temporary
folders, uses minimal PE headers and the real `release_manifest.build_manifest`,
and injects signature tool runners. Network access is blocked by
`offline_network()`. The tests cover: digests in the outputs, a same-size
byte change in the installer, a changed portable zip, a different CLI inside
the zip, a 32-bit CLI, an extra artifact, a version mismatch, a symlinked
artifact, a signature claim that cannot be verified, a file swapped after
verification, injection attempts through the identifier, the version and the
Ruby strings, an unsigned or unnotarized Mac build, a notarization claim
without a valid ticket, a replaced disk image, an architecture mismatch, and a
command that writes nothing on failure and never overwrites an earlier result.
