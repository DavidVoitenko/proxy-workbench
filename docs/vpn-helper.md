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
2. After independent approval, the controller calls `Gate::issue_to` on
   an [inherited socket pair](#inherited-socket-pair) for exactly one
   command. Never derive approval or role from client input. The observer
   can request status. The operator may also stop, start or apply the
   approved revision.
3. `receive` requires the OS identity on the same socket before reading any
   bytes. `Gate::new` uses `KERNEL_PEER_CHECK`, the kernel-reported peer UID
   (see [Peer identity](#peer-identity)). Payload bytes never establish an
   identity. `with_peer_check` exists for test doubles; production code
   should use `Gate::new`.
4. Only an exact match yields `Authorized`. The library returns the confirmed
   command and ID from trusted state. Each matching UID gets a single attempt,
   including a wrong token, timeout or short read. A different or unverifiable
   UID cannot consume that attempt. Confirmation lasts at most 30 seconds
   from the start of issuance, measured by `Instant`. A pending
   confirmation must expire or be cancelled before replacement.

## Inherited socket pair

The trusted supervisor supplies a fresh, exclusive `UnixStream::pair()`
created under the intended unprivileged account. It gives one endpoint to
each side and closes any other copies. Both sides require unnamed local and
peer addresses. The library accepts already-open streams only. It has no
endpoint discovery, socket path, launcher or listener.

1. The controller calls `gate.issue_to(command, stream)`. The gate checks
   the kernel peer UID on that descriptor before issuing or writing a token.
   The configured role and approved revision must allow the command.
2. The client calls `confirm_pair(stream, uid, expected_command)`. It checks
   the kernel UID, reads one challenge and requires the independently
   expected command and revision. It sends its response over the same
   descriptor and returns the submitted operation ID. This is no receipt.
3. The controller calls `IssuedPair::receive()`. The handle owns the socket
   and confirmation. It checks the peer again and consumes the only attempt,
   including on mismatch, truncation or timeout. Only `Authorized` indicates
   admission. To cancel before receiving, call `IssuedPair::cancel()` or drop
   the handle. Even a queued response is discarded.

Both ends always use the kernel check, including on gates constructed with
a test adapter. Missing identity, UID 0 and the default Linux overflow UID
65534 are denied. A UID cannot authenticate the program holding an inherited
descriptor. The supervisor must prevent descriptor leaks and forwarding.
See [Peer identity](#peer-identity) for namespace and account limits.

The challenge uses the [wire format](#wire-format) below with magic `PWC1`.
The ID and token must be nonzero. The client returns the same fields with
`PWH1` magic. Each direction requires exactly one 109-byte frame and a
write half-close. The controller allows one second for challenge delivery
and one second for response reading, both capped by the 30-second approval
lifetime. The client allows one second total for reading and responding.
On macOS, if setting the read timeout returns EINVAL after both half-closes,
only bytes immediately available in nonblocking mode can be accepted.
Every failure returns `Denied` without payload, token or OS error details.
Use a new pair and fresh approval to retry.

The first `issue_to` call permanently disables `issue` and `confirm` on
that gate, even if delivery fails. Paired tokens cannot be submitted through
`Gate::receive` on a different connection. A pre-existing unpaired approval
still blocks replacement until cancelled, consumed or expired. Use a fresh
gate when migrating.

## Token issuance

`std::random::SystemRng` is unstable on Rust 1.99.1. Both issuance methods open
the fixed path `/dev/urandom`, verifies that the descriptor refers to a
character device and reads exactly 32 bytes. This assumes a trusted system
`/dev` and an initialized OS random generator. An open, metadata or read
failure, premature EOF, an all-zero token or expiry during issuance returns
`Denied` without creating a pending operation or spending an ID. There is
no fallback. A failed delivery after allocation burns the ID.

For controllers with a separate protected transport, `Gate::issue(command)`
still returns a `Confirmation`. Read `id()` before calling `into_token()`.
The controller is responsible for secure delivery in this mode.

`confirm(command, token)` remains available for existing trusted controllers
that generate their own fresh tokens. The first call to `issue` disables
`confirm` for that gate permanently, including on failure or cancellation.
An existing unexpired attempt still blocks replacement. Start with a new
gate when migrating. Dropping a `Confirmation` does not cancel its pending
attempt. Call `cancel` on delivery failure. Keep the token and frame out
of logs. The library makes no memory erasure guarantee.

The operation ID increases within a gate and never wraps. Restarting with a
new gate starts the ID sequence again. Fresh random tokens protect against
old frames even when IDs coincide. There is no persistent replay ledger.
Token storage remains an external responsibility. A process sharing
the authorized UID can exhaust an attempt. A supervisor must restrict IPC
access, bound connection rates and reconcile state after a lost reply.
Authorization alone gives no execution receipt or exactly-once guarantee.

## Peer identity

Stable `UnixStream::peer_cred` is still unavailable (error E0658 on
Rust 1.99.1). The [`vpn-helper-peer`](../native/vpn-helper/peer/src/lib.rs)
workspace member therefore declares one system call per platform by hand.
The protocol crate stays `#![forbid(unsafe_code)]`. The seam uses the
standard library only, so a fresh offline build needs no `libc`, registry
or cached crate. Its constants and types match `libc` 0.2.189.

| Platform | Call | Status |
| --- | --- | --- |
| macOS | `getpeereid` | Tested locally on macOS arm64 |
| Linux x86, x86_64, arm, aarch64, riscv64, loongarch64 | `getsockopt(SOL_SOCKET, SO_PEERCRED)`, exact `struct ucred` length | Linux x86_64 awaits CI. Other Linux targets have no run recorded here |
| Linux MIPS, PowerPC, SPARC, Android, BSDs, others | none | `PEER_UID_SUPPORTED` is `false`; every connection is denied |

`peer_uid` returns `None` on any error, a short answer, an unconnected socket,
a non-socket descriptor or the `(uid_t)-1` sentinel. It neither reads nor
writes stream data. The process needs no privileges for the check.

OS limits that remain:

- Both kernels record the **effective UID at `connect` or `socketpair` time**.
  A later `setuid` in the client does not change the answer.
- A connected descriptor can be passed to another process over `SCM_RIGHTS`.
  The kernel still reports the original connector. A UID check therefore
  authenticates a user account, not a program. That is one reason the
  one-time token is still required.
- In a different Linux user namespace, an unmapped peer appears as the overflow
  UID (usually 65534). Never configure a gate for the overflow UID.
- PIDs and group IDs are not used. They are racy or not relevant to the gate.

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

Run `python3 -m unittest tests.test_vpn_helper tests.test_helper_smoke tests.test_helper_confirm tests.test_helper_pair`
from the repository root. The first module runs `cargo test` and
`cargo clippy -D warnings` for the workspace under
`tests.offline_guard.offline_network()`. Cargo runs with `--offline --locked`,
an empty temporary `CARGO_HOME` and a temporary target directory. The test
skips if Unix or Cargo is unavailable. It also checks that `Cargo.lock` lists
only the two local packages and that `unsafe` appears only in the seam.

The Rust suite includes real socket pairs and a connected filesystem socket
in a private `0700` temporary directory. These check the kernel UID through
`Gate::new` with the real UID and with a wrong one. The same filesystem
socket is refused for paired delivery even for the correct UID. The real UID is compared
with the owner of a freshly created file. The suite also covers simulated peer
identities, every truncation and a mutation of every byte, unauthorized
operations, repeated attempts, expiry and missing EOF.

The focused `tests.test_helper_confirm` module runs the Rust confirmation
tests with the same offline Cargo wrapper. Socket pairs exercise issued
tokens, an altered revision, replay after a gate restart with the same ID
and a different configured UID. Private test inputs simulate temporary
source failure, short reads and zero bytes. A test moves the pending deadline
to the present to exercise expiry without waiting 30 seconds.

`tests.test_helper_pair` checks both sides of the protocol on real Unix
socket pairs in one process. It covers wrong identities, policy refusals,
altered commands and revisions, malformed challenges, cancellation,
disconnect, replay and missing EOF. These tests exercise the descriptor
handoff API without launching a separate controller or client.

On macOS and Linux x86_64/aarch64, the second module uses the same offline
build wrapper and links a separate Rust observer against the built library.
Python sends a status frame over a Unix socket pair. The observer inherits
one endpoint as standard input and uses `Gate::new`. It must admit the
correct UID and token, reject a different configured UID and reject a
one-byte token change. Both processes run under the same account.

The [package job](../.github/workflows/ci.yml) runs
`cargo test --offline --locked --workspace --release --manifest-path native/vpn-helper/Cargo.toml`
and the observer test on macOS and Ubuntu before building the wheel.
Cargo is required in this step. Local confirmation tests passed on macOS
arm64. Hosted runs, including the Linux kernel check, are pending.

An approval UI, supervisor-managed descriptor inheritance, a reviewed
profile store and Windows transport remain unimplemented. Before any privileged
execution, the helper must separately enforce administrator-controlled
storage, executable pinning, configuration construction and path confinement.
This suite provides no evidence of VPN operation or traffic leak protection.
