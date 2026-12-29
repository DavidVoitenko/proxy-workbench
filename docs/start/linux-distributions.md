---
layout: guide
lang: en
title: "Linux distributions"
description: "What the first run needs on each Linux distribution, with a worked Debian example."
entrance: expert
order: 70
---

# Linux distributions

What the first run needs on each distribution, from trying it there. One section per distribution; add yours below the table.

| Distribution | Tested on | Install first | First run |
|---|---|---|---|
| Debian | 13 (trixie), x86_64, Python 3.13 | `sudo apt install python3 python3-venv python3-tk` | `./run.sh --version` prints `Proxy Workbench 4.6.0` |

## Debian

Debian splits the standard library parts this program needs into separate packages, so `python3` alone is not enough:

```bash
sudo apt install python3 python3-venv python3-tk
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
./run.sh --version
```

Without `python3-venv`, the first run stops while creating the virtual environment with `Error: Command '['/usr/bin/python3', '-m', 'venv', ...]' returned non-zero exit status 1` and `No module named venv`. Delete the half-created `.venv` folder after installing the package, then run `./run.sh` again. `python3-tk` provides the window; it is not needed for `--version`, but the desktop program needs it.

After installing both packages, `./run.sh --version` creates `.venv`, installs the requirements and prints `Proxy Workbench 4.6.0`.
