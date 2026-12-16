# Local VPN command admission and profile lifecycle

[The Rust library](../native/vpn-helper/src/lib.rs) is an unprivileged,
Unix-only component under the repository's [MIT license](../LICENSE).
`Gate` checks one operation on an already connected Unix stream. The
[session adapter](../native/vpn-helper/src/session.rs) owns a gate and
dispatches admitted operations to a trusted local `Runtime`. The library
can run a cooperating child process under the same ordinary account. It
installs no service and creates no public listener, tunnel or host network changes.

## Run the local example

From the repository root on a supported Unix host, use an ordinary user account.

```sh
cargo run --offline --locked --manifest-path native/vpn-helper/Cargo.toml --example local_session
```

The [example](../native/vpn-helper/examples/local_session.rs) registers a
synthetic snapshot in a private temporary directory. It keeps a dedicated
owner socket open and uses a fresh unnamed Unix socket pair per operation.
It starts a child copy of the example, checks the session state, reapplies
the same reviewed snapshot and waits for the child to exit on stop. The
worker must receive the expected bytes twice. On return the example
removes its temporary file and directory.
The last line is `Closed`. No client connection, personal profile, VPN core,
system privileges or service installation is needed.

## Process runtime

Call `is_worker()` at the very beginning of the executable. In that branch
run `serve_worker` on a fixed, trusted implementation of `Runtime`, then exit.
The example worker accepts only its compiled synthetic profile. In the parent
pass `ProcessRuntime::new(Duration::from_secs(2))?` as the runtime argument
to `Session::new`. Bind the separate owner connection before the first
command. The existing command protocol is unchanged.

Only the current executable is launched, with one constant argument,
a cleared environment, the filesystem root as working directory and
discarded stdout and stderr. Both endpoints check the kernel UID on
a private Unix socket pair. The child uses the inherited standard input
descriptor for both directions. No shell is involved. The command client
cannot supply an executable, arguments, working directory or environment.
The child receives a bounded snapshot (at most 8 MiB) for start or apply.
The child implementation must enforce its own accepted profile format and
must not interpret bytes as paths or instructions.

A single positive timeout of at most 30 seconds covers each operation.
The parent checks the owner signal and deadline while writing, waiting
for acknowledgment and waiting for normal exit on stop. Polling pauses
are 5 ms. On owner loss or failure the parent terminates its direct child
and allows one additional second to collect the exit status. It retains
an unconfirmed child handle for cleanup retries. A timeout does not
produce a successful operation receipt. The idle monitor also detects an
unexpected child exit. A process that hangs without exiting is detected
at its next operation or on owner loss.

Use a trusted executable location that cannot change during the session.
This is a same-user lifecycle mechanism. It neither pins an external VPN
binary nor provides privilege separation. The worker must not start
descendants or retain copies of other descriptors. The timeout cannot
interrupt a blocked kernel process creation call.

### Abrupt loss of the parent process

Inside `serve_worker`, a dedicated thread is the sole reader of the
inherited command socket. A bounded queue passes complete operations
to the runtime. The reader keeps watching the socket while start,
apply or stop runs. Losing the last parent descriptor, receiving an
incomplete frame or losing the channel terminates command intake.

A responsive worker gets one second to stop and finish cleanup. If a
callback is still blocked at that deadline, the monitor exits its own
process with failure. It never searches for a PID or signals another
process. Forced exit cannot certify successful cleanup. A normal stop
still requires the runtime to return success, a matching acknowledgment
and a successful child exit collected by the parent.

Keep the command descriptor exclusive. A surviving copy of the parent
endpoint can prevent EOF. This mechanism assumes the monitor thread can
run. It does not cover a suspended process, a stalled kernel or resources
outside the child process.

## Bind one reviewed profile

Use the [local profile store](../native/vpn-helper/src/store.rs) for
disposable synthetic snapshots. Only the trusted controller can register a
snapshot or select its stable ID. Neither action is a wire command.

1. Create a fresh private directory with mode `0700` under trusted parents.
   Pass its absolute path and the expected ordinary UID to
   `ProfileStore::open(uid, root)`. A new local socket pair verifies that
   the current process has that UID. The directory must belong to it.
2. After independent review call `store.register(id, pin, bytes)`. Supply
   a stable ID of 64 lowercase hexadecimal characters and a separate
   `Revision` containing the approved SHA-256. Registration checks the
   digest and size (1 byte through 8 MiB), creates a new `0600` file named
   by the ID and keeps its descriptor open. Existing files are never
   imported or overwritten.
3. Call `store.session(id, pin, role, runtime)` with the same ID and pin.
   Unknown IDs, mismatched pins and revoked entries return `Denied`.
   After command confirmation, start and apply read the registered length
   from the retained descriptor. Before and after each read the store checks
   owner, mode and filesystem identity of both directory and file. The file
   must remain regular with one link and the original size. The session
   verifies the digest of the bytes it passes to the runtime.
4. Call `store.revoke(id)` to deny new bindings and the next start or apply,
   even if confirmation has already arrived. To stop a running worker
   immediately, call `session.finish()` and check its result. There is no
   background file watcher. Status and stop remain available for cleanup.

Approvals live only in that store instance. For a replacement, finish old
sessions, discard the store and register the newly reviewed snapshot in a
fresh directory. The controller owns temporary file cleanup, including after
a failed write. Keep directory ancestors and filesystem access controls
trusted throughout the session. Unix mode checks do not audit ACLs or
isolate other programs running under the same account.

### Other trusted loaders

Call `Session::new(uid, role, approved, load, runtime)` with trusted local inputs.
The owner supplies `approved` via `Revision::parse` with the lowercase SHA-256
digest of the complete reviewed snapshot, including its credential revision.
Obtain the pin independently of the current data loader and the client.
The loader returns `Result<Vec<u8>, Denied>` for that one local profile.
The owner is responsible for a bounded, trusted source and for verifying
that the reviewed content is suitable for the runtime.

### Confirm an operation

Each operation uses `Session::issue_to(command, stream)` after independent
owner approval. The existing `confirm_pair` protocol is unchanged.
`Attempt::receive()` consumes the confirmation, executes the operation once,
and returns a local `Receipt` containing the operation ID and last confirmed
state. Cancel the attempt explicitly or drop it to discard even a queued reply.
The exclusive borrow prevents another pending command. The owner monitor
can still stop the runtime while a confirmation is pending.
A session accepts no externally supplied `Authorized` value.

| Command | Required state | Effect |
| --- | --- | --- |
| `Start(pin)` | Stopped | Verify the snapshot, then call `Runtime::start` |
| `ApplyProfile(pin)` | Running | Verify the same pinned revision, then call `Runtime::apply_profile` |
| `Status` | Stopped or Running | Return the last confirmed state without reading profile bytes |
| `Stop` | Running | Call `Runtime::stop` and return to Stopped |

Start and apply load the bytes after admission and check the SHA-256 digest
before handing that exact slice to the runtime. Neither operation accepts a
client path. A new approved revision requires a new session. Failed admission
leaves the runtime untouched. Missing, empty or changed bytes close the
session and stop an active runtime. A start or apply error also forces
cleanup, including a partial start.

## Monitor the owner and confirm cleanup

Before issuing the first command, a trusted controller can bind
`session.watch_owner(control)` to one extra inherited Unix socket pair.
It requires the same unnamed-pair and kernel UID checks as the command
channel. Keep the opposite descriptor with the owner only. Do not copy
or forward it. The owner sends no bytes and keeps its write half open
for the whole session. A duplicated descriptor could delay loss detection.
A rejected initial binding closes admission. The controller cannot replace
a bound monitor or attach one after starting commands.

The monitor checks the silent socket about every 25 ms when idle.
EOF, a write half-close, an unexpected byte or a read error ends the
session and triggers cleanup. Ordinary EOF on a single-use command pair
and cancellation of a pending confirmation leave the owner socket alone.
The runtime lock is released during confirmation and profile loading, so
a disconnected owner can stop an active runtime even during those waits.
Owner checks before dispatch and after start or apply prevent a late
success receipt once loss is detected. Runtime calls are serialized.
For a direct in-process runtime a blocked callback delays cleanup until
it returns. The process runtime checks for owner loss during those waits.
Ensure the runtime can stop on the monitor thread
(`Send + 'static`). The profile loader stays on the controller thread.

Call `session.finish()` on every exit path, including a rejected command.
It releases the control descriptor and joins the monitor. Handle its
result before returning any earlier command error.

| Result | Meaning |
| --- | --- |
| `Ok(End::Closed)` | Session ended and cleanup completed. |
| `Ok(End::OwnerLost)` | Owner channel failed and cleanup completed. |
| `Err(CleanupFailed)` | Cleanup could not be confirmed. Inspect local state and retry cleanup. |

If the monitor could not stop the runtime, the first `finish()` reports
that failure. A subsequent call can retry. A failed stop leaves
`StopRequired`, which rejects all commands. Successful normal `Stop`
returns to `Stopped` and needs no additional stop during cleanup.
`close()` retains its existing uniform `Denied` error for compatibility.
Drop makes a best-effort attempt and cannot report failure.

Without `watch_owner`, the existing caller-managed lifetime still applies.
Neither mode can infer a hung owner that keeps its silent descriptor open.
The adapter does not implement privileged execution.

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
the fixed path `/dev/urandom`, verify that the descriptor refers to a
character device and read exactly 32 bytes. This assumes a trusted system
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

The process tests re-execute the local Rust test binary with the fixed
worker argument. They exercise real child hangs and unexpected exits during
start, apply and stop, an idle exit and owner loss during each blocked call.
A three-process test also kills its own intermediate parent using its
`Child` handle. A separate test-only socket witnesses cleanup in the idle
worker and exit during each blocked operation.
The workspace tests also include the session transitions, refusal after close,
cancellation, profile drift after confirmation, failed starts and applies,
stop retry and cleanup on drop. SHA-256 checks include standard single-block,
padding-boundary and million-byte vectors. These checks are local and do
not establish the security of an operator-supplied runtime.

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

Run `cargo test --offline --locked --manifest-path native/vpn-helper/Cargo.toml --test session`
to check registration, owner and permission failures, replacement, links,
growth, changed bytes and revocation after confirmation.

An approval UI, durable approvals, supervisor-managed descriptor inheritance
and Windows transport remain unimplemented. Before any privileged
execution, the helper must separately enforce administrator-controlled
storage, executable pinning, configuration construction and path confinement.
This suite provides no evidence of VPN operation or traffic leak protection.
