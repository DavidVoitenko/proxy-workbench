# Licenses

[Русский](licences.ru.md) · [Parts of other authors](../../THIRD_PARTY_NOTICES.md)

**The program and the [browser extension](../start/extension.md) are under the AGPL-3.0-only license. The Android app as a whole is under the GPL-3.0, because the engine Mihomo is built into it. Versions up to and including 4.0.0 stay under MIT ([COPYRIGHT.md](../../COPYRIGHT.md)). `integrations/n8n`, `integrations/home-assistant`, `examples/` and integration recipes in `integrations/` stay under MIT.**

This page explains what that means in practice. It is not legal advice. Who answers for what when you use the app: [Terms of use](../terms.md).

## What you may do

| | Program for Windows, macOS and Linux, Python package, container | Android app |
| --- | --- | --- |
| License | [AGPL-3.0-only](../../LICENSE) | [GPL-3.0](../../native/android-vpn/LICENSE) |
| Use it free of charge, at work too | Yes | Yes |
| Give a copy to somebody | Yes. Keep the license text and pass on the whole download: the license of Mihomo and the address of its source are in it | Yes. Say where the source code is |
| Change it and keep the changes to yourself | Yes | Yes |
| Pass on a changed version | Yes, under AGPL-3.0-only, with a note that you changed it and with the changed source code | Yes, under GPL-3.0, with a note that you changed it and with the changed source code |
| Let others use a changed version over a network | Yes, if you give those users the changed source code under AGPL-3.0-only | Runs on a phone; if you pass on a changed APK, give its source under GPL-3.0 |
| Build the code into a closed product | No | No |
| Warranty | None | None |

The names **Proxy Workbench** and **Workbench VPN** and the logo do not come with the license: a changed version needs a name and an icon of its own. [What you may and may not do](../../TRADEMARKS.md)

The names and signs of services in the app, such as YouTube or ChatGPT, belong to their owners. They only say which site is meant.

## Where to read the licenses

- **Computer:** **How it works** (in **Advanced mode**) → **Licenses → Show licenses**. You can also open **Licenses** from **About the project**. The dialog lists the parts of others in your very copy, and **All texts on one page** opens the full texts. The address `/licences.txt` of the running app has them too.
- **Android:** **More → Help → Licenses**. A tap on a part shows its text.
- **Linux AppImage:** also in the folder `usr/share/licenses/proxy-workbench` inside the image.
- **Python package, container, source folder:** the libraries lie beside the program, and each keeps its license in its `*.dist-info` folder. The container is made on the official Python image with Debian, whose programs keep theirs in `/usr/share/doc`.

## Whose work is inside

The list of a package is written while it is built, from the files that are really in it. This is an overview:

| Part | Where | License |
| --- | --- | --- |
| Python and its libraries | Programs for Windows and macOS, AppImage | PSF-2.0, MIT, BSD, Apache-2.0, MPL-2.0 (certificates of `certifi`) |
| OpenSSL, SQLite, zlib and other small libraries | The same | Apache-2.0, public domain, zlib and similar |
| pystray, the icon beside the clock | Windows | LGPL-3.0-or-later |
| Start program of PyInstaller | The same as Python | GPL-2.0-or-later with an exception that allows any use |
| Installer of Inno Setup | `setup.exe` | Inno Setup License |
| Runtime of the AppImage with libfuse, squashfuse, musl, Zstandard and zlib | AppImage | MIT, LGPL-2.1-or-later, BSD-2-Clause, BSD-3-Clause, Zlib |
| **Mihomo 1.19.36** | Beside the program in the downloads for Windows, macOS and Linux, as a separate program | GPL-3.0 |
| **Mihomo 1.19.36** and its Go libraries | Inside the engine of the Android app | GPL-3.0, others that go together with it |
| **tor 0.4.9.18** and pluggable transports (`obfs4`, `WebTunnel`, `meek`, `Snowflake`) | Inside the Android `arm64-v8a` app (unless built with `WITHOUT_TOR=1`), with OpenSSL, Libevent, zlib and zstd | BSD-3-Clause, GPL-3.0-only |
| Servers for the first start and approved networks, from open lists | All packages | MIT and BSD-3-Clause, in the Android app also GPL-3.0. Each list is named with its address |
| Networks of hosting companies, from [IPtoASN](https://iptoasn.com) | All packages | Public domain (PDDL 1.0) |
| Names, languages and clock zones of countries | Programs for a computer, Python package, container | Unicode License, public domain |

**Not inside:** the content of all other open lists of proxies and servers. The catalogue holds only their addresses, the app downloads them itself, and their content belongs to their authors. The databases of countries and providers come from [DB-IP](https://db-ip.com) under CC BY 4.0, and only when you download them.

The pictures were made with an image generator for this project. As far as they can be protected by copyright at all, they are under the license of the program they belong to.

## Source code of the parts under the GPL

It is free of charge and needs no request.

**Android app.** Its code is in the folder [native/android-vpn](../../native/android-vpn) of the tag of your version, for example [v4.7.0](https://github.com/DavidVoitenko/proxy-workbench/tree/v4.7.0/native/android-vpn). The build also takes lists and one script from other folders of the same tag, so get all of it. The release has the same source as `proxy-workbench-v4.7.0.tar.gz` with a checksum. On macOS or Linux x86-64, with Go 1.27.5, JDK 21, Python 3 and curl:

```sh
git clone --branch v4.7.0 https://github.com/DavidVoitenko/proxy-workbench.git
OUT_DIR="$(mktemp -d)" proxy-workbench/native/android-vpn/build.sh
```

`engine/go.mod` names the version of every library and `engine/go.sum` its checksum. By default, `build.sh` builds only `arm64-v8a` (`workbench-vpn-arm64-unsigned.apk`); building `armeabi-v7a` or `x86_64` requires setting `ABIS` and `NDK` (or `ANDROID_NDK_HOME`). The result is an APK without a signature. Android installs it only after you have signed it with a key of your own, for example with `apksigner` from the Android SDK. The published app has another key, so it must be removed first, and its keys and settings go with it: write down what you need. For a trial, `build.sh --test-only` makes a signed test app (`workbench-vpn-arm64-test.apk`) that `adb install -t` puts beside the published one. [More about the build](../../native/android-vpn/README.md#build-and-test).

**Mihomo.** The tag is [v1.19.36](https://github.com/MetaCubeX/mihomo/tree/v1.19.36), commit `d3dadabf36a8bc9b957f3b023e2b41d47cc17cd0`. GitHub shows the MIT License on the front page of that project, because its main branch holds another small program. The network component of this tag is under the [GPL-3.0](https://github.com/MetaCubeX/mihomo/blob/v1.19.36/LICENSE).

| What | Checksum |
| --- | --- |
| Module `github.com/metacubex/mihomo v1.19.36`, which the Android app uses | `h1:5HTrhw5wjyQJP2QHD/e2lM1KfPJjlOnXpr3sbbjLDxU=` |
| Archives of the authors in the downloads for a computer | SHA-256 in [vpn-cores.json](../../proxy_workbench/vpn-cores.json) |

The authors build these programs with [build.yml](https://github.com/MetaCubeX/mihomo/blob/v1.19.36/.github/workflows/build.yml) of the same tag. Before that they fill the empty file `component/ca/ca-certificates.crt` with the certificate authorities that Ubuntu trusts. Their Go has [changes for older systems](https://github.com/MetaCubeX/go). We pass the archives on unchanged.

If you publish a program of your own with Mihomo: its authors ask that its name does not contain the word `mihomo`.

## Another version of an LGPL library

You may replace pystray in the program for Windows. Take the source code of your version, install the pystray that you want and build:

```sh
python -m pip install -r requirements.txt pyinstaller==6.22.3 Pillow==13.0.0
python -m pip install path/to/your/pystray
python packaging/build_windows.py --dist dist
```

libfuse is in the runtime of the AppImage. [The project of the runtime](https://github.com/AppImage/type2-runtime) has its source and its build scripts, and `packaging/build_linux_appimage.py` takes a runtime of yours with `--runtime` and `--runtime-sha256`.

## For contributors

**What you send is under the license of the folder that you change.** By sending a contribution, you also allow the project author to publish it under other terms as well. You keep your copyright and the right to use your own code anywhere. You sign nothing.

| Folder | License |
| --- | --- |
| `native/android-vpn` | GPL-3.0-only |
| `integrations/n8n`, `integrations/home-assistant`, `examples/` and recipes in `integrations/` | MIT |
| Everything else | AGPL-3.0-only |

- Do not copy code from `native/android-vpn` into other folders. The other direction is fine.
- Code of somebody else needs a license that fits, its author and its address in the pull request.
- A new library needs no list by hand. `packaging/notices.py` finds it in the finished package and takes its license from it. Without a known license, or with one that does not fit, the build stops and names the library. Read its license first, then add it at the head of that file.
- GPL-2.0-only and incompatible copyleft libraries do not fit into the program for a computer. Plain GPL-3.0 is not linked into it (Mihomo runs as a separate process). The Android app can take GPL-3.0, never licenses that forbid commercial use.

After a new version of Mihomo, run `python packaging/notices.py core` with its archives. It writes `packaging/licences/mihomo.txt`, and the builds refuse a list of another version.
