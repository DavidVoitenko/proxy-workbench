# Licenses

[Русский](licences.ru.md) · [Parts of other authors](../THIRD_PARTY_NOTICES.md)

**The program is under the MIT License. The Android app as a whole is under the GPL-3.0, because the engine Mihomo is built into it.**

This page explains what that means in practice. It is not legal advice.

## What you may do

| | Program for Windows, macOS and Linux, Python package, container | Android app |
| --- | --- | --- |
| License | [MIT](../LICENSE) | [GPL-3.0](../native/android-vpn/LICENSE) |
| Use it free of charge, at work too | Yes | Yes |
| Give a copy to somebody | Yes | Yes. Tell him where the source code is |
| Change it and keep the changes to yourself | Yes | Yes |
| Pass on a changed version | Yes. Keep the text of the MIT License | Yes, under the GPL-3.0 and with the changed source code |
| Build the code into a closed product | Yes. Keep the text of the MIT License | No |
| Warranty | None | None |

The names and signs of services in the app, such as YouTube or ChatGPT, belong to their owners. They only say which site is meant.

## Where to read the licenses

- **Computer:** **How it works → Licenses**. The page lists the parts of others in your very copy, and **All texts on one page** opens the full texts. The address `/licences.txt` of the running app has them too.
- **Android:** **More → Help → Licenses**. A tap on a part shows its text.
- **Linux AppImage:** also in the folder `usr/share/licenses/proxy-workbench` inside the image.
- **Python package, container, source folder:** the libraries lie beside the program, and each keeps its license in its `*.dist-info` folder. The container is made on the official Python image with Debian, whose programs keep theirs in `/usr/share/doc`.

## Whose work is inside

The list of a package is written while it is built, from the files that are really in it. This is an overview:

| Part | Where | License |
| --- | --- | --- |
| Python and its libraries | Programs for Windows and macOS, AppImage | PSF-2.0, MIT, BSD, Apache-2.0, MPL-2.0 (certificates of `certifi`) |
| OpenSSL, SQLite, zlib and other small libraries | The same | Apache-2.0, public domain, zlib and similar |
| pystray, the icon beside the clock | Windows | LGPL-3.0 |
| Start program of PyInstaller | The same as Python | GPL-2.0 with an exception that allows any use |
| Installer of Inno Setup | `setup.exe` | Inno Setup License |
| Runtime of the AppImage with libfuse | AppImage | MIT, LGPL-2.1 |
| **Mihomo 1.19.35** | Beside the program in the downloads for Windows, macOS and Linux, as a separate program | GPL-3.0 |
| **Mihomo 1.19.35** and its Go libraries | Inside the engine of the Android app | GPL-3.0, others that go together with it |
| Servers for the first start and approved networks | All packages | MIT and BSD-3-Clause, in the Android app also GPL-3.0. The owner of each list is named |
| Languages and clock zones of countries | All packages | Unicode License, public domain |

**Not inside:** the content of the open lists of proxies and servers. The catalogue holds only their addresses, the app downloads them itself, and their content belongs to their authors. The country database comes from [DB-IP](https://db-ip.com) under CC BY 4.0, and only when you download it.

The pictures were made with an image generator for this project. As far as they can be protected by copyright at all, they are under the license of the program they belong to.

## Source code of the parts under the GPL

It is free of charge and needs no request.

**Android app.** Everything is in the folder [native/android-vpn](../native/android-vpn) of the tag of your version, for example [v4.0.0](https://github.com/DavidVoitenko/proxy-workbench/tree/v4.0.0/native/android-vpn). The release also has it as `proxy-workbench-v4.0.0.tar.gz` with a checksum. Go, Java and one command make an app of your own:

```sh
git clone --branch v4.0.0 https://github.com/DavidVoitenko/proxy-workbench.git
OUT_DIR="$(mktemp -d)" proxy-workbench/native/android-vpn/build.sh
```

`engine/go.mod` names the version of every library and `engine/go.sum` its checksum. Your build has another signature, so Android installs it only after the old app is removed. [More about the build](../native/android-vpn/README.md#build-and-test).

**Mihomo.** The tag is [v1.19.35](https://github.com/MetaCubeX/mihomo/tree/v1.19.35), commit `af0c8cd6fe314e01cad8bb6bfbe3df717262a1a0`.

| What | Checksum |
| --- | --- |
| Module `github.com/metacubex/mihomo v1.19.35`, which the Android app uses | `h1:rXnZaSUqbnq4DJ30zrYkatcN+y25HvyuRJJHy/OJKU0=` |
| Archives of the authors in the downloads for a computer | SHA-256 in [vpn-cores.json](../proxy_workbench/vpn-cores.json) |

The programs in these archives say that something was changed in the folder where their authors built them. The authors do not say what, and we cannot see it. We pass the archives on unchanged.

## Another version of an LGPL library

You may replace pystray in the program for Windows. Take the source code of your version, install the pystray that you want and build:

```sh
python -m pip install -r requirements.txt pyinstaller==6.22.3 Pillow==13.0.0
python -m pip install path/to/your/pystray
python packaging/build_windows.py --dist dist
```

libfuse is in the runtime of the AppImage. [The project of the runtime](https://github.com/AppImage/type2-runtime) has its source and its build scripts, and `packaging/build_linux_appimage.py --runtime` takes a runtime of yours.

## For contributors

**What you send is under the license of the folder that you change.** You keep your copyright and sign nothing.

| Folder | License |
| --- | --- |
| `native/android-vpn` | GPL-3.0-only |
| Everything else | MIT |

- Do not copy code from `native/android-vpn` into other folders. The other direction is fine.
- Code of somebody else needs a license that fits, its author and its address in the pull request.
- A new library needs no list by hand. `packaging/notices.py` finds it in the finished package and takes its license from it. Without a known license, or with one that does not fit, the build stops and names the library. Read its license first, then add it at the head of that file.
- GPL and AGPL libraries do not fit into the program for a computer. The Android app can take GPL-3.0, never licenses that forbid commercial use.

After a new version of Mihomo, run `python packaging/notices.py core` with its archives. It writes `packaging/licences/mihomo.txt`, and the builds refuse a list of another version.
