# Inspect a local macOS Installer package

Use this developer workflow to inspect a native, **unsigned test package**.
Keep it out of release assets, update feeds and deployment systems. The
existing ZIP and DMG workflow remains separate.

## Build from a trusted app

On macOS, use a copy of `Proxy Workbench.app` from the existing
[macOS build](../../packaging/build_macos.py) for this checkout. Keep the
output directory outside the app. Use a fresh directory on a volume that supports hard links. The builder refuses to replace a previous test package. From the repository root, run

```sh
python packaging/build_macos_pkg.py --test-unsigned \
  --app 'dist/Proxy Workbench.app' --arch arm64 --dist dist/pkg-test
```

For Intel, supply the matching single-architecture app and use
`--arch x86_64`. The builder checks the project version in both version
fields, the bundle ID, the launcher, minimum OS, required resources and
helpers. It checks executable files, shared objects and dynamic libraries
with `lipo`. Use a trusted, idle build directory. These checks do not
establish who built the input app.

The command stages only the app. It uses `pkgbuild` for one component and
`productbuild` for the distribution. No installer scripts run or ship.
The component receipt and bundle ID are both `org.proxyworkbench.app`.
The install target is `/Applications/Proxy Workbench.app`. The component
requests a version check, strict identifier matching, no relocation and
whole-bundle replacement on upgrade. These settings target a copy at
that path. They do not locate or remove copies elsewhere.

## Read the result

Before placing the product in the output directory, the builder expands
its own package with `pkgutil --expand-full`. It checks the distribution,
component metadata and upgrade policy, compares paths, file hashes, modes
and symlink targets with the input, then checks the receipt's bill of
materials and root/wheel ownership with `lsbom`. It never launches the
app or Installer, writes receipts, signs code or contacts Apple.

Success produces `proxy-workbench-<version>-macos-<arch>-unsigned-test.pkg`
and a JSON report on stdout. Use the reported SHA-256 to identify this
specific file. `structure_verified: true` only covers the package checks.
The report always has `signed: false`, `notarized: false` and
`release_ready: false`. These fields describe the Installer product.
The app may have ad hoc code signatures from the build. An error exits
with code 2 and leaves any previous successful output untouched. Omitting
`--test-unsigned` exits with code 3 before invoking Apple tools.

## Release boundary

This command has no production signing or publication mode. A future
release process would need to verify the app and nested code against
the selected Developer ID Application identity, sign the final product
with a separate Developer ID Installer identity for the same team, and
verify the exact signer and trusted chain with `pkgutil --check-signature`.
It would also need an accepted notarization submission for the product,
a stapled and validated ticket, and a successful Gatekeeper assessment
for installation. Recheck the final signed artifact and its digest before
distribution. A signed app alone cannot satisfy these checks.

Clean installation, upgrade over a prior version, preservation of user
settings, downgrade handling and launch still require separate testing on
disposable Macs for each supported architecture. The structural check
does not exercise those operations.
