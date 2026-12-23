# Proxmox integration

Installs and manages Proxy Workbench inside an already-running unprivileged Debian LXC container using `pct`, with health-checked upgrades, atomic switching, and rollback support.

## Files

- `deploy.py` — Host-side operator CLI run on the Proxmox node (`build`, `deploy`, `status`, `recover`).
- `guest.py` — Guest-side helper invoked inside the Debian LXC container.

## Try it

From a directory containing both scripts (with your verified wheel, offline dependency kit, and lowercase SHA-256 checksums):

```sh
python3 -I -B deploy.py build --wheel "$APP" --app-sha256 "$APP_SHA" \
  --kit "$KIT" --lock-sha256 "$LOCK_SHA" --output workbench.zip
```

## Full guide

See [`docs/gateway/proxmox.md`](../../docs/gateway/proxmox.md) (in Russian) for deployment flags, `--create-user`, recovery, and rollback.

License: MIT. You may copy and use these scripts freely.
