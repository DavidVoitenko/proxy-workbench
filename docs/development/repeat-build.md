# Build a file yourself and compare it with the published one

[Русский](repeat-build.ru.md)

The code of the program is open, but you download a finished file. Build the same file from the same code and compare the two. If they match, the published file holds what the code says and nothing else.

There are two ways. GitHub can do everything for you, or you build on your own computer.

## Let GitHub do it

You need a free GitHub account and no programs.

1. Open [the project on GitHub](https://github.com/DavidVoitenko/proxy-workbench) and press **Fork**. You get your own copy.
2. In your copy open **Actions** and allow the workflows to run.
3. Choose **Repeat the build** on the left and press **Run workflow**.
4. Enter the version with the letter v, for example `v4.7.0`, and press the green button.

Your copy takes the code of that version from the project, builds the source archive, the Python package and both AppImages, downloads the published files and compares them. Nothing is published and no secret is needed. Open the finished run to [read the answer](#read-the-answer).

If the code of a version has no file `packaging/repeat_build.py`, its Python package and AppImages were built in an earlier way, with the time of the build inside. Their contents can match, their bytes cannot.

We built 4.6.0 once more on GitHub on 29 December 2026. The source archive had the published bytes. All 3149 files inside each AppImage were the same. In the Python package only `WHEEL`, which names the version of setuptools, and the list of checksums `RECORD` differed.

## Build on your computer

You need Git and Python 3.12. Put the version in place of `vVERSION`.

```sh
git clone --depth 1 --branch vVERSION https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt setuptools==84.0.0
python packaging/repeat_build.py build source wheel extension --into mine
```

On Windows, use `py -3.12 -m venv .venv` and `.venv\Scripts\activate` for the third and fourth lines.

Download the published file and compare it. The first name is your file, the second one is the download.

```sh
python packaging/repeat_build.py compare mine/FILE ~/Downloads/FILE
```

The browser extension is published on the website under a name without the version. Compare `mine/proxy-workbench-extension-chrome-VERSION.zip` with `proxy-workbench-extension-chrome.zip`.

### AppImage

Build it on Ubuntu 22.04 with the same kind of processor as in the name of the file. The program inside is put together from the Python packages and the system libraries of the computer that builds it. The published file names the versions of its packages, so take the same ones.

```sh
sudo apt-get install binutils squashfs-tools
python -m pip install pyinstaller==6.22.3
python packaging/repeat_build.py versions ~/Downloads/FILE.AppImage > versions.txt
python -m pip install -r versions.txt
python packaging/repeat_build.py build appimage --into mine
python packaging/repeat_build.py compare mine/FILE.AppImage ~/Downloads/FILE.AppImage
```

`versions.txt` also names the version of Python and of the system libraries. The release uses the [Python that GitHub builds for its machines](https://github.com/actions/python-versions/releases). With Python from another place, the comparison names the files of Python itself. If you want equal bytes with little work, [let GitHub do it](#let-github-do-it). The build downloads the start program of the AppImage and the VPN core Mihomo and stops if their checksums are wrong. The comparison only reads the downloaded file and never starts it.

## Read the answer

| Answer | What it means |
| --- | --- |
| `SAME` | The same file, byte for byte. |
| `CONTENTS` | Every file inside is the same. Only the packing differs: the compression, the dates or the order. Usually your computer has another version of the compression library. With `--contents` the command counts this as a success. |
| `DIFFERENT` | Something inside differs. The names follow. |

In an AppImage, different names usually point to system libraries such as `libssl.so.3` or to a Python package that has been updated since the release. If a file from `proxy_workbench` differs, check that you built the same version. If you did, [write to us](../../SUPPORT.md).

A match shows that the file comes from this code. It does not say that the code is free of mistakes. The Python packages and Mihomo come from their authors as finished files.

## Which files can match

| File | What to expect |
| --- | --- |
| Browser extension | The same bytes on every system. |
| Source archive, Python package | The same contents on every system. The same bytes with the same compression library: the Linux, Mac and Windows machines of GitHub give one and the same file. |
| AppImage for Linux | The same bytes with the same system, Python and packages. GitHub updates its machines, so months later some system libraries can differ. The comparison names them. |
| Android | The same contents before signing, apart from the server list of that day. See below. |
| DMG and ZIP for Mac, installer, EXE and ZIP for Windows | They cannot match. See below. |

**Android.** GitHub builds each package two times, compares every byte and only then signs it. The signature needs a key that only the project has, so your package always differs in the signature. `compare --contents` skips the signature, since it is not one of the files inside. The published package also has the servers for the first press, chosen on the day of the release. That is `assets/seed_servers.json`, and `assets/THIRD_PARTY_NOTICES.txt` names its sources.

**Mac.** A disk image gets a new identifier and the current time whenever macOS makes one. A publisher signature adds a time stamp from Apple and needs a private key.

**Windows.** The program and the installer have the time of their build inside. A signature adds another time stamp and needs a private key.

For these files check the origin. GitHub records which code and which run a file came from: [verify the build origin](signing.md#verify-the-build-origin).

## For developers

The check [Repeat the build](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/repeat-build.yml) runs every week and on each change of the packaging. It builds two times in different folders, time zones, languages and file rights and compares every byte. It also compares the files from Linux, macOS and Windows with each other. Run the same thing yourself:

```sh
python packaging/repeat_build.py twice source wheel extension
```

What used to differ and how it is fixed now:

| Difference | Now |
| --- | --- |
| Time of the build in the Python package and the AppImage | Every file has the date 1 January 1980, as in the Android package. |
| File rights and the kind of system | Fixed values. |
| Unsaved edits, line endings and Git settings of the computer | The build takes the files of the commit and ignores the settings. |
| The newest setuptools of the day | One version, the same as in the release. |
| Random order of sets in Python while the AppImage is put together | One fixed order. |
| Compression in the browser extension | The files are stored without compression. |

`packaging/repeat_build.py` builds the source archive and the Python package of a release too, so there is no second way that could drift apart.
