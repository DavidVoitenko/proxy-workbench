#!/usr/bin/env bash
# A machine of its own for the own server: own_server.sh FOLDER. It is a container with systemd and SSH, as a rented
# server has them, and behind it stands a page that nothing else can reach. Only for disposable machines of GitHub.
#
# The server itself is not put there by this file. That is done by our own command, as a person does it:
#     proxy-workbench unblock server install --host ... --identity ... --host-key ... --yes
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
folder=${1:?a folder for the key of SSH and the address}
test "${GITHUB_ACTIONS:-}" = true || { echo 'Only on a disposable machine of GitHub' >&2; exit 2; }
mkdir -p "$folder"
ssh-keygen -q -t ed25519 -N '' -f "$folder/ssh"
docker build -q -t own-server - <<'DOCKER'
FROM ubuntu:24.04
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq systemd systemd-sysv openssh-server iproute2 nftables ca-certificates python3 >/dev/null \
 && systemctl enable ssh && mkdir -p /root/.ssh && chmod 700 /root/.ssh
STOPSIGNAL SIGRTMIN+3
CMD ["/sbin/init"]
DOCKER
docker run -d --name own-server --privileged --cgroupns=host -v /sys/fs/cgroup:/sys/fs/cgroup:rw --tmpfs /run --tmpfs /run/lock own-server >/dev/null
docker cp -q "$folder/ssh.pub" own-server:/root/.ssh/authorized_keys
docker cp -q "$here/page.py" own-server:/opt/page.py
docker exec own-server sh -c 'chown root:root /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys'
docker exec own-server ip address add 192.31.196.80/32 dev lo
docker exec -d own-server python3 /opt/page.py 192.31.196.80 8088 /var/log/page.jsonl
# Without the tunnel the page is nowhere, also by mistake.
sudo ip route replace blackhole 192.31.196.0/24
docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' own-server > "$folder/address"
for _ in $(seq 60); do
  if timeout 3 bash -c "</dev/tcp/$(cat "$folder/address")/22" 2>/dev/null; then exit 0; fi
  sleep 1
done
docker logs own-server | tail -30 >&2
exit 1
