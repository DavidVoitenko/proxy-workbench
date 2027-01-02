---
layout: guide
lang: en
title: "Linux distributions"
description: "The one command that the first run from source needs on Ubuntu, Debian, Mint, Zorin OS, Kali, Fedora, AlmaLinux, openSUSE and Arch."
entrance: expert
order: 70
---

# Linux distributions

What the first run from source needs on each distribution, from trying it there. Yours is missing? Add it to the table, [issue 172](https://github.com/DavidVoitenko/proxy-workbench/issues/172) says how. You only want to use the program? The [.deb, the .rpm and the AppImage](free-vpn-linux.md) need none of this.

```bash
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
./run.sh --version
```

If no fitting Python is there, `./run.sh` names the one command for your system. Run it and start `./run.sh` again. It takes Python 3.11 or newer, also when the system has an older one under the name `python3`. Then it creates `.venv`, installs the requirements and prints `Proxy Workbench 4.7.0`. Run `./run.sh` without `--version` to start the program: its window opens in your browser.

| Distribution | Tested on | Python | The command |
|---|---|---|---|
| Ubuntu | 24.04, x86_64 | 3.12 | `sudo apt install python3-venv` |
| Ubuntu | 22.04, x86_64 | 3.11 | `sudo apt install python3.11-venv` |
| Debian | 13 (trixie), x86_64 | 3.13 | `sudo apt install python3-venv` |
| Debian | 12 (bookworm), x86_64 | 3.11 | `sudo apt install python3-venv` |
| Linux Mint | 22.2, x86_64 | 3.12 | `sudo apt install python3-venv` |
| Zorin OS | 18.2, x86_64 | 3.12 | `sudo apt install python3-venv` |
| Kali | Rolling, x86_64 | 3.14 | `sudo apt install python3-venv` |
| Fedora | 44, x86_64 | 3.14 | `sudo dnf install python3` |
| AlmaLinux | 9, x86_64 | 3.12 | `sudo dnf install python3.12` |
| openSUSE | Tumbleweed, x86_64 | 3.13 | `sudo zypper install python3` |
| openSUSE | Leap 16.0, x86_64 | 3.13 | `sudo zypper install python3` |
| openSUSE | Leap 15.6, x86_64 | 3.11 | `sudo zypper install python311` |
| Arch Linux | Rolling, x86_64 | 3.14 | `sudo pacman -S python` |

We repeat these first runs every week on machines of GitHub. You also need `git` for the first line above.

## When something goes wrong

Debian and its relatives keep the part of Python that creates a virtual environment (`ensurepip`) in a separate package, so `python3` alone is not enough. Python then says that `ensurepip is not available`, and `./run.sh` stops with `Could not create .venv.` A half-made `.venv` of this start goes away by itself. A `.venv` from before always stays. If it does not work any more, rename it and start again.

`python3-tk` is optional. Only the small window that asks which browser to start in `./run.sh launch-local --choose-browser` uses it. Without it, that command says `Cannot open the dialog. Use --browser and --port.`
