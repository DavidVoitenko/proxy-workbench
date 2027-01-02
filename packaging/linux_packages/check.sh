#!/bin/sh
# In a disposable container of a real system, as root: install the older package, put the newer one over the running
# program, remove it. Usage: check.sh OLD NEW NEW_VERSION
set -eu
test -f /.dockerenv -o -n "${GITHUB_ACTIONS:-}"
old=$1 new=$2 version=$3
home=/home/person
. /etc/os-release
echo "== $PRETTY_NAME"

install() {
    case "$1" in
        *.deb) DEBIAN_FRONTEND=noninteractive apt-get install --yes --no-install-recommends "$1" ;;
        *.rpm) if command -v zypper >/dev/null; then zypper --non-interactive install --allow-unsigned-rpm "$1"; else dnf install -y "$1"; fi ;;
        *) pacman -U --noconfirm "$1" ;;
    esac
}
remove() {
    case "$new" in
        *.deb) DEBIAN_FRONTEND=noninteractive apt-get remove --yes proxy-workbench ;;
        *.rpm) if command -v zypper >/dev/null; then zypper --non-interactive remove proxy-workbench; else dnf remove -y proxy-workbench; fi ;;
        *) pacman -R --noconfirm proxy-workbench ;;
    esac
}
installed() {
    case "$new" in
        *.deb) dpkg-query -W -f '${Version}' proxy-workbench ;;
        *.rpm) rpm -q --qf '%{VERSION}' proxy-workbench ;;
        *) pacman -Q proxy-workbench | cut -d' ' -f2 ;;
    esac
}
# Like the menu of a desktop: without a variable of ours, and here without a screen.
person() {
    runuser -u person -- env -i HOME=$home USER=person PATH=/usr/bin:/bin PROXY_WORKBENCH_UPDATES=off PROXY_WORKBENCH_LANG=en "$@"
}
ours() {
    find /opt /usr /etc /var/lib -xdev \( -name '*proxy-workbench*' -o -name '*proxy_workbench*' \) \
        -not -path '/var/lib/dpkg/*' -not -path '/var/lib/rpm/*' -not -path '/var/lib/dnf/*' -not -path '/var/lib/pacman/*' | sort
}

id person >/dev/null 2>&1 || useradd -m person
number=$(id -u person)
before=$(ours)
install "$old"
ls -l /usr/bin/proxy-workbench /usr/share/applications/proxy-workbench.desktop \
    /usr/share/icons/hicolor/256x256/apps/proxy-workbench.png /opt/proxy-workbench/usr/bin
grep -q '^Exec=/usr/bin/proxy-workbench$' /usr/share/applications/proxy-workbench.desktop
person proxy-workbench --version
person proxy-workbench --print-paths | tee /tmp/paths
grep -q "\"data\": \"$home/" /tmp/paths
test ! -e /opt/proxy-workbench.profile
person proxy-workbench --autostart on >/dev/null
grep '^Exec=' $home/.config/autostart/proxy-workbench.desktop

echo '-- the program starts like at a login, by the line of its own entry'
line=$(sed -n 's/^Exec=//p' $home/.config/autostart/proxy-workbench.desktop)
data=$(sed -n 's/^ *"data": "\(.*\)",*$/\1/p' /tmp/paths | head -1)
# The same program and folder, without a tray, a gateway or fixed ports.
eval "person $line --no-tray --no-gateway --port 0 --api-port 0" >/tmp/first.log 2>&1 &
tries=0
until [ -s "$data/gui-address.json" ]; do
    tries=$((tries + 1))
    test "$tries" -lt 300 || { cat /tmp/first.log; exit 1; }
    sleep 0.2
done
person proxy-workbench --status >/dev/null

echo '-- the newer package goes over the running program'
install "$new"
test "$(installed)" = "$version"
person proxy-workbench --status >/dev/null
test -s "$data/gui-address.json"

echo '-- the desktop still points at the program when it is removed'
mkdir -p $home/.proxy-workbench/system-proxy
folder=$home/.config
printf '[Proxy Settings]\nProxyType=1\nhttpProxy=http://127.0.0.1:18899\nhttpsProxy=http://127.0.0.1:18899\n' > "$folder/kioslaverc"
scope=$(printf 'kde:%s:%s:%s' "$number" "$folder" "$(stat -c %d:%i "$folder")" | sha256sum | cut -d' ' -f1)
body="{\"before\":{\"ProxyType\":\"0\",\"file\":true,\"group\":true},\"platform\":\"kde\",\"port\":18899,\"scope\":\"$scope\",\"version\":1}"
record=$home/.proxy-workbench/system-proxy/system-proxy-recovery.json
printf '%s\n%s' "$(printf %s "$body" | sha256sum | cut -d' ' -f1)" "$body" > "$record"
chmod 700 $home/.proxy-workbench $home/.proxy-workbench/system-proxy "$folder"
chmod 600 "$record" "$folder/kioslaverc"
chown -R person: $home
# The lasting permission for the whole computer, as the program leaves it behind.
mkdir -p /opt/proxy-workbench-helper/bin /etc/systemd/system
touch /opt/proxy-workbench-helper/bin/proxy-workbench /etc/systemd/system/proxy-workbench-helper.socket \
    /etc/systemd/system/proxy-workbench-helper@.service
remove
cat "$folder/kioslaverc"
grep -q '^ProxyType=0$' "$folder/kioslaverc"
if grep -q 18899 "$folder/kioslaverc" || [ -e "$record" ]; then echo 'The proxy is still set'; exit 1; fi
test ! -e $home/.config/autostart/proxy-workbench.desktop
for process in /proc/[0-9]*; do
    case "$(readlink "$process/exe" 2>/dev/null || true)" in
        /opt/proxy-workbench/*) echo 'The program still runs'; exit 1 ;;
    esac
done
after=$(ours)
test "$before" = "$after" || { echo "Left behind: $after"; exit 1; }
test ! -e /opt/proxy-workbench -a ! -L /usr/bin/proxy-workbench
test -d "$data"        # The keys and lists of the person are his own.
echo "$PRETTY_NAME: installed, updated while it ran, removed without a trace"
