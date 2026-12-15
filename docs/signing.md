# Release checks and macOS signing

## Verify a download

Download the files and checksums for the same version and architecture. Run the checksum commands in that directory. The source archive, wheel, Windows executables, portable ZIP and Windows manifest each have a sibling `.sha256` file. macOS has one checksum list per architecture. These instructions describe the release workflow in this checkout. Older releases may have fewer checksum files.

On macOS, download the ZIP, DMG, manifest and checksum list. For Intel, replace `arm64` with `x86_64`.

```sh
shasum -a 256 -c SHA256SUMS-macos-arm64
python3 /path/to/proxy-workbench/packaging/verify_release.py ./proxy-workbench-*-macos-arm64.manifest.json
```

The Python command uses the macOS signing tools and checks the application extracted from the ZIP. A successful result can describe an unsigned build. To require a Developer ID signature and validated Apple tickets, add `--require-notarized`. Check the reported publisher against the expected Developer ID independently. The ZIP itself has no publisher signature.

On Windows, run PowerShell in a folder containing only the matching release files and checksums.

```powershell
Get-ChildItem *.sha256 | ForEach-Object {
    $expected = ((Get-Content -Raw $_.FullName) -split '\s+')[0]
    $file = $_.FullName -replace '\.sha256$', ''
    if ((Get-FileHash -Algorithm SHA256 -LiteralPath $file -ErrorAction Stop).Hash -ne $expected) {
        throw "SHA-256 mismatch for $file"
    }
}
python C:\path\to\proxy-workbench\packaging\verify_release.py (Get-Item .\*-windows-x64.manifest.json).FullName
```

For the source and wheel on Linux, run `sha256sum -c *.tar.gz.sha256 *.whl.sha256` with both downloads present. A checksum detects differences from the listed bytes. Someone who can replace both an artifact and its checksum can also make them agree. The workflow does not issue build attestations.

## Configure a release runner

With no macOS signing configuration the workflow requests an unsigned build. A local ad-hoc signature may be present. The manifest records `signed: false`.

For a signed release, each macOS runner must already have an unlocked keychain containing a working Apple notarytool profile. A fresh GitHub-hosted runner has no such profile by default. This workflow does not provision one. Setting only its name cannot enable notarization.

* Configure repository secrets `MACOS_CERTIFICATE` (single-line base64 of the Developer ID Application PKCS#12), `MACOS_CERTIFICATE_PASSWORD` and `MACOS_KEYCHAIN_PASSWORD`. The latter protects the temporary build keychain. The import helper rejects double quotes, backslashes and line breaks in passwords.
* Set the public repository variable `NOTARYTOOL_PROFILE` to the saved profile name. The optional public variable `MACOS_SIGNING_IDENTITY` must match the full certificate common name exactly. Without it the build requires exactly one valid Developer ID Application identity.
* Legacy `APPLE_ID`, `APPLE_PASSWORD` and `APPLE_TEAM_ID` secrets alone cannot enable signing. Partial configuration, an inaccessible profile, an expired or ambiguous certificate, failed verification or a rejected submission stops the macOS job before its artifacts are attached. Other release jobs run separately.

On a prepared Mac, set the same public variables in the environment. With the signing identity already installed, run `python3 packaging/build_macos.py --sign --notarize`. The build signs nested code before the outer bundle, submits an intermediate ZIP, validates the stapled application ticket and then creates the distribution ZIP. It separately signs, submits and staples the DMG. Check the final files with the verification command above. The Windows release workflow remains unsigned. These checks do not certify a clean-machine launch or guarantee the absence of operating system warnings.
