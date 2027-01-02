#!/bin/bash
# On a machine of GitHub with Docker: the first start from the sources on real systems. `run.sh` has to name the one command
# that is missing, that very command has to help, and no half-made `.venv` may stay. Usage: linux_source_start.sh [IMAGE...]
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(python3 -c 'from proxy_workbench.base.branding import PRODUCT_VERSION; print(PRODUCT_VERSION)')
source=$(mktemp -d)
git archive HEAD | tar -x -C "$source"
chmod -R a+rX "$source"
test "$#" -gt 0 || set -- ubuntu:24.04 ubuntu:22.04 debian:13-slim debian:12-slim kalilinux/kali-rolling:latest \
    registry.fedoraproject.org/fedora:44 almalinux:9 opensuse/tumbleweed:latest opensuse/leap:16.0 opensuse/leap:15.6 archlinux:base
failed=
for system; do
    echo "::group::$system"
    docker image inspect "$system" >/dev/null 2>&1 || docker pull --quiet "$system"
    docker run --rm --init --mount "type=bind,src=$source,dst=/source,readonly" --env WANTED="$version" "$system" sh -euc '
        . /etc/os-release
        # A bare image can lack what every installed system has.
        if command -v apt-get >/dev/null; then apt-get update -qq
        elif command -v pacman >/dev/null; then pacman -Sy >/dev/null; fi
        if ! command -v runuser >/dev/null || ! command -v useradd >/dev/null; then
            if command -v dnf >/dev/null; then dnf install -y --quiet util-linux shadow-utils
            elif command -v zypper >/dev/null; then zypper --non-interactive --quiet install util-linux shadow; fi
        fi
        id person >/dev/null 2>&1 || useradd -m person
        mkdir -p /home/person/proxy-workbench
        cp -r /source/. /home/person/proxy-workbench
        chown -R person: /home/person
        start() { runuser -u person -- env -i HOME=/home/person PATH=/usr/local/bin:/usr/bin:/bin /home/person/proxy-workbench/run.sh --version; }
        said=
        if start > /tmp/out 2> /tmp/err; then
            echo "$PRETTY_NAME needs nothing"
        else
            cat /tmp/err
            test ! -e /home/person/proxy-workbench/.venv
            said=$(sed -n "s/^    sudo //p" /tmp/err)
            test -n "$said"
            case "$said" in
                "apt install"*) DEBIAN_FRONTEND=noninteractive apt-get ${said#apt } --yes --no-install-recommends ;;
                "dnf install"*) $said -y ;;
                "zypper install"*) zypper --non-interactive ${said#zypper } ;;
                "pacman -S"*) $said --noconfirm ;;
            esac >/tmp/install.log 2>&1 || { tail -20 /tmp/install.log; exit 1; }
            start > /tmp/out 2> /tmp/err || { cat /tmp/err; exit 1; }
        fi
        grep -q "^Proxy Workbench $WANTED\$" /tmp/out || { cat /tmp/out; exit 1; }
        test -x /home/person/proxy-workbench/.venv/bin/python
        echo "ROW | $PRETTY_NAME | $(uname -m) | $(/home/person/proxy-workbench/.venv/bin/python -V) | sudo $said |"' \
        || failed="$failed $system"
    echo "::endgroup::"
done
test -z "$failed" || { echo "Failed:$failed"; exit 1; }
