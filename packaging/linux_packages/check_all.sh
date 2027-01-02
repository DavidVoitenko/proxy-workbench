#!/bin/bash
# On a machine of GitHub with Docker: both packages of one processor on the real systems, one after the other.
# Usage: check_all.sh APPIMAGE ARCH [IMAGE...]. The version before is the same program under an older number.
set -euo pipefail
image=$(realpath "$1") arch=$2
shift 2
cd "$(dirname "$0")/../.."
version=$(python3 -c 'from proxy_workbench.base.branding import PRODUCT_VERSION; print(PRODUCT_VERSION)')
work=$(mktemp -d)
for folder in new again; do
    python3 packaging/linux_packages/build.py --appimage "$image" --arch "$arch" --out "$work/$folder"
done
diff -r "$work/new" "$work/again"                       # The same bytes, the .rpm included.
python3 packaging/linux_packages/build.py --appimage "$image" --arch "$arch" --out "$work/old" --version 4.6.9
(cd "$work/new" && sha256sum --check ./*.sha256)
cp packaging/linux_packages/{check.sh,PKGBUILD,proxy-workbench.install} "$work"
chmod -R a+rX "$work"

test "$#" -gt 0 || set -- ubuntu:24.04 ubuntu:22.04 debian:13-slim debian:12-slim kalilinux/kali-rolling:latest \
    registry.fedoraproject.org/fedora:44 opensuse/tumbleweed:latest opensuse/leap:16.0 archlinux:base
failed=
for system; do
    echo "::group::$system"
    docker image inspect "$system" >/dev/null 2>&1 || docker pull --quiet "$system"
    docker run --rm --init --tmpfs /tmp:exec,mode=1777 --mount "type=bind,src=$work,dst=/packages,readonly" \
        --env VERSION="$version" "$system" sh -euc '
        # A bare image can lack what every installed system has.
        if ! command -v runuser >/dev/null || ! command -v find >/dev/null || ! command -v useradd >/dev/null; then
            if command -v dnf >/dev/null; then dnf install -y --quiet util-linux findutils shadow-utils
            elif command -v zypper >/dev/null; then zypper --non-interactive --quiet install util-linux findutils shadow
            else apt-get update -qq; apt-get install -yqq util-linux findutils passwd; fi
        fi
        set -- /packages/old /packages/new
        if command -v pacman >/dev/null; then
            # At home: the two files in an empty folder, and `makepkg` as an ordinary user.
            pacman -Sy --noconfirm --needed base-devel >/dev/null
            useradd -m builder
            for kind in old new; do
                folder=/home/builder/$kind
                mkdir "$folder"
                cp /packages/PKGBUILD /packages/proxy-workbench.install /packages/$kind/*.deb "$folder"
                number=$(ls "$folder"/*.deb | sed "s/.*workbench_\(.*\)_.*/\1/")
                sed -i "s/^pkgver=.*/pkgver=$number/" "$folder/PKGBUILD"
                cat /packages/$kind/*.sha256 > "$folder/SHA256SUMS-$number"
                chown -R builder: "$folder"
                (cd "$folder" && runuser -u builder -- makepkg --noconfirm)
                pacman -Qlp "$folder"/proxy-workbench-*.pkg.tar.* | sed "s/^[^ ]* //" | grep -v "/$"
            done
            sh /packages/check.sh /home/builder/old/proxy-workbench-*.pkg.tar.* /home/builder/new/proxy-workbench-*.pkg.tar.* "$VERSION-1"
        elif command -v rpm >/dev/null && ! command -v dpkg >/dev/null; then
            sh /packages/check.sh /packages/old/*.rpm /packages/new/*.rpm "$VERSION"
        else
            sh /packages/check.sh /packages/old/*.deb /packages/new/*.deb "$VERSION"
        fi' || failed="$failed $system"
    echo "::endgroup::"
done
test -z "$failed" || { echo "Failed:$failed"; exit 1; }
