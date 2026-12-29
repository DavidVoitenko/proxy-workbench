# Workbench VPN on F-Droid

The recipe with which F-Droid builds `org.proxyworkbench.vpn` from this source, and everything that checks it here. Nothing in this folder sends the app anywhere. The steps of a request are in [the Russian guide](../stores/fdroid/steps.ru.md).

## What F-Droid gets

- A package for `arm64-v8a`, Android 10 and later, under `GPL-3.0-only`. F-Droid signs it with its own key.
- **Everything is compiled from source**: Go itself (the version of `engine/go.mod`), the engine with its Go libraries, and the Java code. Only the Android SDK is taken ready-made, as F-Droid allows.
- **No Tor program.** The packages of the project bring the one that the Tor Project has compiled. The app does not offer that way without it.
- **No updates of its own.** F-Droid updates the app, so this package neither looks for a new version nor may install a file. The rows about updates are not shown. The switch is one constant, [`Delivery.STORE`](../../native/android-vpn/src/update/Delivery.java), and `release/release.py store` sets it and takes two permissions out of the manifest.
- **The list behind “Block ads and trackers”** is packed again during the build from the pinned text of [Steven Black’s hosts](https://github.com/StevenBlack/hosts), whose SHA-256 is checked.
- Name, short and full description in 24 languages and the pictures: [`../stores/fdroid/fastlane`](../stores/fdroid/fastlane/metadata/android). F-Droid finds them because `subdir` of the recipe is their folder.

## Markings

F-Droid marks what some people do not want. The recipe names two of these itself:

| Marking | Why |
| --- | --- |
| `NonFreeNet` | Cloudflare WARP is one of the ways to connect that the app offers. Most lists of public servers and proxies come from GitHub. |
| `NonFreeAssets` | The license of the code does not cover the name and the logo, see [TRADEMARKS.md](../../TRADEMARKS.md). |

## Files

- `metadata/org.proxyworkbench.vpn.yml`: the recipe. In this repository it names the tag of the release. F-Droid also finds the next version in this file.
- `build.sh`: builds the package. It downloads nothing, and the same source gives the same bytes.
- `check_recipe.py`: checks the recipe, the source tree, the libraries of the engine and the finished package.
- `on_server.sh`: the steps of the F-Droid pipeline, only for the image of its build server on GitHub.

## Check it

```sh
python3 packaging/fdroid/check_recipe.py                      # the recipe, the scripts and the files of the tree
python3 packaging/fdroid/check_recipe.py --run-lint           # also `fdroid lint`, needs fdroidserver
python3 packaging/fdroid/check_recipe.py --for-commit SHA     # the recipe for a request, with the full commit
```

The workflow [F-Droid recipe lint](../../.github/workflows/fdroid-lint.yml), started by hand, does what the pipeline of F-Droid does with a new app: format, schema, lint, texts, the scanner of the source, the build and the scanner of the package. Then it builds the package once more and compares the bytes.

When a new version comes, change `versionName`, `versionCode`, `commit`, `CurrentVersion` and `CurrentVersionCode` in the recipe. A new Go in `engine/go.mod` or other build-tools in `build.sh` also belong into the recipe. `check_recipe.py` says so when they differ.
