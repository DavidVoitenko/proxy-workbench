---
layout: guide
lang: en
title: "Linux distributions"
description: "What the first run from source needs on each Linux distribution, plus native .deb/.rpm packages and Arch PKGBUILD."
entrance: expert
order: 70
---

# Linux distributions

What the first run from source needs on each distribution. Ready `.deb`, `.rpm`, Arch `PKGBUILD` and AppImage files need none of this: see the download section on the [site](https://proxyworkbench.com/) and [free-vpn-linux](free-vpn-linux.md).

`./run.sh` reads `/etc/os-release` safely (without executing it) and prints the one right command for your system if Python 3.11+ or `venv` is missing. If this run itself created a partial `.venv` and then failed, `./run.sh` removes only that new `.venv`; a `.venv` that already existed is never deleted.

| Distribution | Install first | Ready package |
|---|---|---|
| Debian | `sudo apt install git python3 python3-venv` | `.deb` (`amd64` / `arm64`) or AppImage |
| Ubuntu | `sudo apt install git python3 python3-venv` | `.deb` (`amd64` / `arm64`) or AppImage |
| Linux Mint | `sudo apt install git python3 python3-venv` | `.deb` (`amd64` / `arm64`) or AppImage |
| Kali | `sudo apt install git python3 python3-venv` | `.deb` (`amd64` / `arm64`) or AppImage |
| Zorin OS | `sudo apt install git python3 python3-venv` | `.deb` (`amd64` / `arm64`) or AppImage |
| Fedora | `sudo dnf install git python3 python3-pip` | `.rpm` (`x86_64` / `aarch64`) or AppImage |
| openSUSE | `sudo zypper install git python3 python3-pip` | `.rpm` (`x86_64` / `aarch64`) or AppImage |
| Arch Linux | `sudo pacman -S git python` | Local `packaging/linux_packages/PKGBUILD` or AppImage |

## Debian, Ubuntu, Linux Mint, Kali and Zorin OS

These distributions keep `ensurepip` in a separate `python3-venv` package, so `python3` alone is not enough:

```bash
sudo apt install git python3 python3-venv
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
./run.sh --version
```

On a failed first attempt without `python3-venv`, `./run.sh` removes the partial `.venv` it created and prints `sudo apt install python3 python3-venv`.

## Fedora, openSUSE and Arch Linux

- **Fedora:** `sudo dnf install git python3 python3-pip`
- **openSUSE:** `sudo zypper install git python3 python3-pip`
- **Arch Linux:** `sudo pacman -S git python`

After installing the prerequisites, run `./run.sh --version` to verify and `./run.sh` to open the interface in your browser.

`python3-tk` is optional. Only the small window that asks which browser to start in `./run.sh launch-local --choose-browser` uses it. Without it, that command says `Cannot open the dialog. Use --browser and --port.`
