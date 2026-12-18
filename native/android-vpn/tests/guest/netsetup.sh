#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Only in the disposable VM, before starting the separate Android root.
set -euo pipefail
test "$(uname -s)" = Linux
test "$(uname -m)" = aarch64
test "$(id -u)" = 0
grep -qw 'rdinit=/init' /proc/cmdline
grep -q '^ro.product.vendor.model=redroid13_arm64_only$' /android/vendor/build.prop
test -z "$(ip route show default)"
test -z "$(ip -6 route show default)"
[ "$(ls /sys/class/net)" = lo ]
[ "$(cat /scripts/mode)" = test ]
umask 077
mkdir /tmp/network
cd /tmp/network
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 1 -subj '/CN=Disposable Lab 241 Root' -keyout ca.key -out ca.pem -addext 'basicConstraints=critical,CA:TRUE' -addext keyUsage=critical,keyCertSign,cRLSign 2>/tmp/certlog
openssl req -new -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -subj '/CN=gateway.invalid' -keyout server.key -out server.csr 2>>/tmp/certlog
printf 'subjectAltName=DNS:gateway.invalid\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\nbasicConstraints=critical,CA:FALSE\n' >ext
openssl x509 -req -in server.csr -CA ca.pem -CAkey ca.key -CAcreateserial -days 1 -out server.pem -extfile ext 2>>/tmp/certlog
openssl verify -CAfile ca.pem -verify_hostname gateway.invalid server.pem
hash=$(openssl x509 -in ca.pem -subject_hash_old -noout)
test ! -e /android/system/etc/security/cacerts/$hash.0
install -m 0644 ca.pem /android/system/etc/security/cacerts/$hash.0
echo LAB_CA_GUEST_ONLY
modprobe veth
ip netns add peer241
ip link add eth0 type veth peer name testwan
ip link set testwan netns peer241
ip netns exec peer241 ip link set lo up
ip netns exec peer241 ip link set testwan up
ip netns exec peer241 ip addr add 93.184.216.34/30 dev testwan
ip netns exec peer241 ip -6 addr add 2001:db8:23::2/64 dev testwan nodad
for n in 36 38 41 42; do ip netns exec peer241 ip addr add 93.184.216.$n/32 dev lo; done
for n in 36 41 42; do ip netns exec peer241 ip -6 addr add 2001:db8:24::$n/128 dev lo nodad; done
ip addr add 93.184.216.33/30 dev eth0
ip link set eth0 up
ip -6 addr add 2001:db8:23::1/64 dev eth0 nodad
ip route add default via 93.184.216.34 dev eth0
ip -6 route add default via 2001:db8:23::2 dev eth0
test "$(ls /sys/class/net | sort | xargs)" = "eth0 lo"
test "$(ip netns exec peer241 ls /sys/class/net | sort | xargs)" = "lo testwan"
test -z "$(ip netns exec peer241 ip route show default)"
test -z "$(ip netns exec peer241 ip -6 route show default)"
echo CLOSED_VETH_ONLY
gzip -dc /scripts/sing-box.gz >sing-box
printf '6c197cce43fd8c7aeeb409576d5a507a1a943b17ef586abac07ba321237e4dec  sing-box\n' | sha256sum -c -
chmod 700 sing-box

echo '3b081cb95ab3d8a103da3154d8bc43e9b4737adc8205ebefbda5da87dc749a65  /scripts/radvd.deb'|sha256sum -c -
dpkg-deb -x /scripts/radvd.deb /
cat > /tmp/network/radvd.conf <<'END'
interface testwan {
    AdvSendAdvert on;
    MinRtrAdvInterval 3;
    MaxRtrAdvInterval 5;
    AdvDefaultLifetime 30;
    prefix 2001:db8:23::/64 {
        AdvOnLink on;
        AdvAutonomous on;
        AdvValidLifetime 1800;
        AdvPreferredLifetime 900;
    };
};
END
chmod 0644 /tmp/network/radvd.conf
ip netns exec peer241 python3 -Bu /scripts/peer.py >/tmp/network/peer.log 2>&1 &
peer=$!
for n in $(seq 1 120); do
    if [ -f ready ]; then break; fi
    if ! kill -0 "$peer" 2>/dev/null; then break; fi
    sleep .1
done
cat /tmp/network/peer.log
test -f ready
