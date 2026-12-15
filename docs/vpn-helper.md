# Local VPN command admission

[The Rust library](../native/vpn-helper/src/lib.rs) is an unprivileged,
Unix-only protocol component under the repository's [MIT license](../LICENSE).
It takes an already connected Unix stream and returns either an authorized
operation or `Denied`. It opens no listener and performs no requested action.
There is no service, core launch, tunnel, routing, firewall or DNS change.

## Trust boundary

1. A trusted controller creates one `Gate` for one UID, role and optional
   approved profile revision. A revision is an opaque 64-character lowercase
   hexadecimal reference. The controller must bind it to a reviewed immutable
   snapshot, including the credential revision. An [exit ID](vpn-foundation.md)
   survives password changes and cannot establish approval. Drop the gate on
   revocation or a change to the user, role or reviewed snapshot.
2. The controller independently calls `confirm` for exactly one command with
   a fresh 32-byte random token. It sends the issued operation ID and token to
   the intended client over a separate protected channel. Never derive the
   confirmation or role from client input. The observer can request status.
   The operator may also stop, start or apply the approved revision.
3. `receive` requires the OS identity on the same socket before reading any
   bytes. **The default gate denies every connection.** On the tested stable
   Rust 1.99.1 toolchain, `UnixStream::peer_cred` returned compilation error
   E0658. An audited host adapter must supply `with_peer_check` with a
   function that queries the kernel and returns `None` on any uncertainty.
   The synthetic identity in the tests is only for socket-pair tests.
4. Only an exact match yields `Authorized`. The library returns the confirmed
   command and ID from trusted state. Each matching UID gets a single attempt,
   including a wrong token, timeout or short read. A different or unverifiable
   UID cannot consume that attempt. Confirmation lasts 30 seconds. A pending
   confirmation must expire or be cancelled before replacement.

The operation ID increases within a gate and never wraps. Restarting with a
new gate requires fresh tokens. Token generation, delivery, storage and
cross-restart uniqueness are external responsibilities. A process sharing
the authorized UID can exhaust an attempt. A supervisor must restrict IPC
access, bound connection rates and reconcile state after a lost reply.
Authorization alone gives no execution receipt or exactly-once guarantee.

## Wire format

Send exactly 109 bytes and half-close the write side. Keep the read side open
until the helper closes the stream. The reader permits one second in total,
reads at most 110 bytes and rejects any extra byte or missing EOF.

| Byte range, inclusive | Value |
| --- | --- |
| 0–3 | ASCII `PWH1` |
| 4–11 | Helper-issued operation ID, unsigned 64-bit big-endian |
| 12 | 1 start, 2 stop, 3 apply profile, 4 status |
| 13–76 | Revision for start and apply profile, 64 zero bytes otherwise |
| 77–108 | Raw one-time token |

There is no field for a UID, role, confirmation, executable, path, argument,
configuration or proxy credential. Never log the frame. The token comparison
scans all bytes but has no audited constant-time guarantee.

## Verification and limits

Run `python3 -m unittest tests.test_vpn_helper` from the repository root.
It runs Cargo offline with a temporary build directory and skips if Unix
or Cargo is unavailable. The Rust suite includes real Unix socket pairs,
simulated peer identities, every truncation and a mutation of every byte,
unauthorized operations, repeated attempts, expiry and missing EOF.

A trusted OS identity adapter, protected confirmation flow, reviewed profile
store and Windows transport remain unimplemented. Before any privileged
execution, the helper must separately enforce administrator-controlled
storage, executable pinning, configuration construction and path confinement.
This suite provides no evidence of VPN operation or traffic leak protection.
