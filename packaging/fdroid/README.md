# F-Droid recipe for Workbench VPN

This folder holds a local, ready-to-review F-Droid recipe for `org.proxyworkbench.vpn` (`arm64-v8a`).
Nothing here submits the app to F-Droid or uploads anything.

## Files

- `metadata/org.proxyworkbench.vpn.yml`: F-Droid metadata describing the GPL-3.0-only Android app and its source build.
- `build.sh`: source-only build script that compiles the Go engine and Java sources against a local Android SDK with `WITHOUT_TOR=1` (no prebuilt Tor binary, no downloads, no signing).
- `check_recipe.py`: standard-library validator checking the metadata format, version codes, canonical key order, and absence of forbidden downloads or closed-source terms. With `--run-lint`, it also runs `fdroid lint` in a temporary folder.

## Local checks

```sh
bash -n packaging/fdroid/build.sh
python3 packaging/fdroid/check_recipe.py
python3 packaging/fdroid/check_recipe.py --run-lint   # requires fdroidserver
```
