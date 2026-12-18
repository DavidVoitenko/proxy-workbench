# Closed Android VPN network acceptance

These sources run **inside a disposable ARM64 Linux VM only**. The VM must have no network hardware, host directory shares, host sockets, USB forwarding or persistent writable disks. Keep the entire fixture local. Never attach a phone, expose ADB or import real credentials. This is a separate opt-in test that **accepts Android VPN consent and the notification prompt**. The offline DeviceCheck still tests refusal only.

## Guest contract

The tested guest uses Debian 13 ARM64, Linux 6.12, 6 GiB RAM and [ReDroid 13 64-only](https://github.com/remote-android/redroid-doc). Its Android system is a disposable, writable copy in `/android`. The Linux VM is the isolation boundary. Android shares the VM network namespace with the in-guest test controller. Only a serial log exits the guest.

- The guest starts with only `lo`, mounted procfs/sysfs, devtmpfs, `rdinit=/init`, and a private `/tmp`. No guest network is routed outside the VM.
- Stage these sources in `/scripts`, the text `test` in `/scripts/mode`, and the verified 64-character SHA-256 of your test APK in `/scripts/apk.sha`. Place the APK at `/lab/source.apk` with its pinned `android.jar.b64`, `apksig.jar` and `r8.jar` alongside. Copy `tests/TestApk.java`, `tests/device/Verify.java` and `tests/device/accept.py` under `/lab` with those relative paths.
- Provide Python 3, JDK 21, Debian ARM64 aapt2, adb, OpenSSL, iproute2 and kmod. For the synthetic peer, stage the gzip-packed ARM64 Linux sing-box executable in `/scripts/sing-box.gz` and the Debian ARM64 radvd 2.20-1 package in `/scripts/radvd.deb`. The setup script checks both SHA-256 values. No keys or binaries are part of these sources.
- ReDroid needs Binder, TUN, FUSE, cgroups, a separate PID and mount namespace, a real Android root mount, and the device permissions from its ueventd rules. The test uses `/dev/tun` owned by system and group vpn, mode 0660, and binder, hwbinder and vndbinder mode 0666. The VM setup must prepare these.

## Run in the disposable guest

1. Before Android boots, run `bash /scripts/netsetup.sh` as the guest administrator. This creates a fresh one-day test CA, installs only that public root in the disposable Android system trust store, and connects eth0 to testwan in the closed peer namespace. Public-looking addresses are synthetic and exist inside the VM. The peer has no default route. It accepts traffic only for test hosts and ports. The first two TLS nodes present the expected name and the third deliberately has a mismatched name.
2. Run `python3 -Bu /scripts/prepare.py` inside the guest. It verifies the input and signs an identical app payload plus an instrumentation APK and two independent clients with one temporary test identity. The Android SDK 35 stubs support javac and D8. Debian's ARM64 aapt2 uses Android 13's framework resources when linking the lab manifests.
3. Boot the ReDroid 13 ARM64 root with its standard `/init qemu=1 androidboot.hardware=redroid` entry point, memfd and guest rendering. Set `androidboot.redroid_net_ndns=1 androidboot.redroid_net_dns1=93.184.216.38`. Wait for Android's local ADB endpoint, then start the in-guest ADB server. Verify that serial `emulator-5554` reports boot completed, one unlocked user, a clean package list and Ethernet as the default network.
4. Run `python3 -Bu /scripts/exercise.py`. Its private controller checks the runtime UID before supplying disposable fixture passwords. Each activity and route check must complete. Expect `stage=passed`, `INSTRUMENTATION_CODE: -1`, removal of all four test packages and `B13_NETWORK_OK`.
5. Discard the entire VM after each run, including on failure. The CA, credentials and package state are never reused.

## What the test verifies

Each client resolves a unique name through Android and sends independent TCP and UDP markers over both IP families. The peer reports the observed source. Direct traffic and each approved server use different source addresses, so receipt of a response alone cannot pass.

The test checks preflight DNS, real system consent, both TUN routes, an Ethernet carrier loss and automatic recovery with the same TUN, cancelled and confirmed server switches, TLS name rejection and blocked application traffic, manual recovery, startup failover with backup permission, per-app routing and a cellular-only pause on Ethernet. It then verifies restoration of direct routes, deletion of stored settings and cleanup. It covers the tested ReDroid build. Carrier handover, SIM behavior, Wi-Fi, USB, Android Settings revocation, notification stop, extended retries and production devices require separate checks.
