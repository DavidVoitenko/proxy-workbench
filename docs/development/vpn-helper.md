# Local VPN command admission and profile lifecycle

The [Rust helper](../../native/vpn-helper/src/lib.rs) is Unix-only and uses
the repository's [AGPL-3.0-only license](../../LICENSE). Its `local` mode runs under an
ordinary account. The separate [macOS launchd service](#macos-launchd-service)
can start a system tunnel using one administrator-approved profile.

`Gate` checks one operation on an already connected Unix stream. The
[session adapter](../../native/vpn-helper/src/session.rs) owns a gate and
dispatches admitted operations to a trusted local `Runtime`. The local
controller can run a cooperating child process under the same ordinary
account. It installs no service and creates no public listener, tunnel or
host network changes.

For Windows, see the separate [demand-start Go service](vpn-windows-service.md).
It does not use this Unix stream protocol or the Rust helper.

## Run the local example

Run the [local controller](../../native/vpn-helper/src/local.rs) from a source
checkout on a supported Unix host as an ordinary user. This checks the
helper lifecycle without a VPN core, personal profile or network access.

```sh
cargo run --offline --locked --manifest-path native/vpn-helper/Cargo.toml -- local
```

The controller registers one built-in synthetic profile in a private
temporary directory. It starts a supervised worker, checks status,
reapplies the same pinned bytes and stops the worker. Each operation uses
a fresh unnamed Unix socket pair. The expected output is

```text
1 Running
2 Running
3 Running
4 Stopped
Closed
```

The numbers are operation IDs. The last line confirms session cleanup,
revocation of the in-memory approval and removal of the temporary profile
and directory. A failure returns a nonzero exit status. The previous
`--example local_session` entry runs the same plan.

### Keep the helper running while a local owner is present

A local launcher can run `vpn-helper local --owner-stdin` and pass one end
of an unnamed Unix **stream** socket pair as standard input. Only the
launcher holds the opposite end. The controller checks the peer against
its own ordinary UID. It refuses a pipe, terminal, datagram socket or
already closed owner before starting the worker.

To try this after the command above with Cargo's default target directory,
run the following from the repository root. The launcher waits for the
third receipt before releasing its endpoint.

```sh
python3 - <<'PY'
import socket
import subprocess

owner, control = socket.socketpair()
with owner, control:
    helper = subprocess.Popen(
        ["native/vpn-helper/target/debug/vpn-helper", "local", "--owner-stdin"],
        stdin=control, stdout=subprocess.PIPE, text=True, env={},
    )
    control.close()
    receipts = [helper.stdout.readline().strip() for _ in range(3)]
    print(*receipts, sep="\n")
# Closing the owner's last copy ends the session.
end, _ = helper.communicate(timeout=5)
print(end, end="")
if helper.returncode or receipts != ["1 Running", "2 Running", "3 Running"] or end != "OwnerLost\n":
    raise SystemExit("helper cleanup not confirmed")
PY
```

After `3 Running`, the worker stays active until the owner disappears or
the worker fails. The owner socket carries no commands. EOF, a write
half-close, data or a read error all trigger termination. A successful
exit with `OwnerLost` confirms cleanup after this signal. The controller
issues no Stop receipt in this mode. Losing the owner before the plan
completes, unexpected worker exit or unconfirmed cleanup is an error.
Keep the owner's descriptor private and close all copies when revoking
the session. See [owner monitoring](#monitor-the-owner-and-confirm-cleanup)
for timing and limits.

Both modes use a two-second runtime timeout per operation. The plan,
worker executable and worker arguments are fixed.

### Use a reviewed local profile

A trusted launcher can supply its own snapshot with
`vpn-helper local --owner-stdin --profile PATH --sha256 HEX`.
Use the same socket pair and receipt checks as above. Replace the first
argument to `subprocess.Popen` with this list, keeping the values separate
and leaving the shell disabled.

```python
["native/vpn-helper/target/debug/vpn-helper", "local", "--owner-stdin",
 "--profile", absolute_profile_path, "--sha256", approved_sha256]
```

- Supply an absolute local path to a regular file with one link, mode
  `0600` and size 1 byte through 8 MiB. Its immediate directory must have
  mode `0700`. Both must belong to the same ordinary account as the helper.
  The file and its immediate directory cannot be symlinks. Use trusted
  ancestors and a filename without sensitive information.
- Obtain the 64 lowercase hexadecimal SHA-256 digits independently when
  reviewing the complete file, including any final newline. Supplying the
  pin authorizes this fixed plan. Computing the pin from an unchecked
  file at launch defeats the review. The path and digest can appear in
  the controller's process arguments. Never pass profile contents there.
- Both options are required together. An invalid pin, missing owner,
  inaccessible file or failed check returns a nonzero exit status without
  falling back to the built-in profile.

The controller opens the file read-only and keeps its descriptor. It
creates no temporary copy and leaves the original in place on exit.
After each Start and ApplyProfile confirmation it checks the file and
directory identities and permissions, reads the bounded snapshot and
verifies the digest. The worker holds the approved bytes in memory and
checks that the reapplication matches exactly. It receives no path.
A failure during reapplication stops the worker. After `3 Running` the
helper does not watch the file for edits. Close the owner socket and
wait for `OwnerLost` and a successful exit before starting a new revision.

The receipts confirm the local lifecycle and byte checks. This file
mode never passes your profile to a VPN core.

### Check the installed core

Use this separate one-shot check to verify that an
[owner-installed Mihomo](vpn-distribution.md) accepts the helper's
[synthetic HTTP profile](../../native/vpn-helper/src/preflight.json).
Run from the checkout as an ordinary user. Replace the example path
with the absolute path to the unpacked executable.

```sh
cargo run --offline --locked --release --manifest-path native/vpn-helper/Cargo.toml -- \
  local --preflight /absolute/path/to/mihomo
```

Look for **`Preflight OK` and exit code 0**. Both core commands have
exited by then. The helper has stopped the worker, revoked the approval
and removed its temporary files. Any failed check returns a nonzero exit
status without a success receipt. This mode prints no `Running` state.
It starts no tunnel or listener and does not check personal profiles,
connectivity or traffic routing.

**After 3.2.0, from source.** On an Apple silicon Mac use the
`darwin-arm64` executable even when the helper runs under Rosetta.
If Workbench still selects an Intel copy on Apple silicon,
[move the user installation to ARM64](vpn-distribution.md#move-a-previous-intel-selection-to-apple-silicon)
before running the check. This leaves any administrator-installed helper,
core and Desktop approval unchanged.

On an Intel Mac or x86-64 Linux host, pass the path to the exact build
you installed. The standard and compatible builds have different pins.

| Host | Standard | Compatible |
| --- | --- | --- |
| Intel Mac | `darwin-amd64` | `darwin-amd64-compatible` |
| Linux x86-64 | `linux-amd64` | `linux-amd64-compatible` |

For older x86-64 processors, select `--cpu compatible` during
[installation](vpn-distribution.md). The helper takes only the executable
path for this check. It never switches builds after a failed check.
Linux ARM64 accepts only `linux-arm64`.

The local controller, worker and [macOS service](#macos-launchd-service)
use the same size and SHA-256 selection. An x86_64 helper on macOS
[reads `sysctl.proc_translated`](../../native/vpn-helper/peer/src/rosetta.rs)
directly. A full integer value of 1 selects ARM64. A value of 0 or a missing
key (`ENOENT` on older Intel Macs) selects Intel. Any other error, length
or value stops the core check. The helper never tries the other build.

- Use a regular file owned by the current account with one link and mode
  `0500` or `0700`. The final component cannot be a symlink. Keep the
  source ancestors and the temporary directory trusted. The temporary
  filesystem must allow execution. The helper leaves the source untouched.
- The [worker](../../native/vpn-helper/src/preflight.rs) accepts only
  Mihomo Meta `v1.19.35` for macOS or Linux on arm64 or x86_64. The
  executable size and SHA-256 come from the compiled release table.
  Tests compare it with [the distribution manifest](../../proxy_workbench/vpn-cores.json).
  There is no option to supply a digest, change the core arguments or
  combine this check with `--profile` or `--owner-stdin`.
- The controller stages a private copy in a fresh `0700` directory and
  registers a pinned snapshot of the HTTP fixture from
  [the core lab](../../packaging/vpn_core_lab.py), exported without credentials.
  It uses `http.invalid` and contains no paths, providers or TUN settings.
  The controller uses the checked source length to select one candidate
  on the host platform. The supervisor and worker inherit this directory
  and use fixed internal roles for that build. The worker independently
  checks the host, build and file metadata, verifies the exact snapshot
  and hashes the copy before executing `-v`. Only a successful version
  match allows `-t -d PRIVATE_DIRECTORY -f -`, with
  the admitted bytes on standard input. No core diagnostics are relayed.
  The worker checks the copy's identity, permissions and change time around
  both commands. The core receives only private home, cache, config and
  temporary directory settings.
- A 15-second Start deadline covers the supervised hash, version and
  configuration checks. Staging precedes Start. As in other modes, trust
  other processes under this UID. A controller killed before cleanup may
  leave the private directory behind. This check provides no OS sandbox.

To run the optional checks with that same executable, use

```sh
VPN_HELPER_TEST_CORE=/absolute/path/to/mihomo \
  cargo test --offline --locked --release --manifest-path native/vpn-helper/Cargo.toml \
  --lib --test local_cli -- --ignored installed_core_preflight
```

On Apple silicon, both the native and x86_64 helpers passed the ARM64
check under a network-denying sandbox. Both rejected the standard and
compatible Intel executables before launch. The optional tests also
check refusal when a valid copy arrives in the other build’s worker.
The macOS service loader test uses a temporary directory and intercepts
all commands. These tests do not install or start a service. Native Intel
Mac and Linux runs of the compatible builds remain unverified here.

## macOS launchd service

Only a system job should invoke the [service entry point](../../native/vpn-helper/src/macos.rs).
Its entire argument vector is
`["/Library/PrivilegedHelperTools/ProxyWorkbench/vpn-helper", "macos-service"]`.
It takes no input from a user, accepts no options or client connections and
never installs itself or requests privileges. The local controller and its
worker protocol cannot select this mode.

The administrator controls the system job, helper and profile. Before
enabling the job, verify the publisher and review the complete generated
profile, including DNS and TUN settings. Keep external controllers, additional
listeners, providers and external file references out of the profile.
The helper checks the approved bytes and delegates configuration validation
to Mihomo. It has no separate policy parser or sandbox. A party able to
replace both the profile and its digest already controls the job.

All paths below are relative to `/Library/PrivilegedHelperTools/ProxyWorkbench`.
The directory, all ancestors and files must belong to root, with no symlinks,
extended ACLs, special permission bits or group or other write access. Every
file must be regular and have one link.

| Entry | Requirement |
| --- | --- |
| `vpn-helper` | Owner-executable, signed with Apple Developer ID Application |
| `mihomo` | Owner-executable raw Darwin binary matching the architecture, length and SHA-256 in the [preflight table](../../native/vpn-helper/src/preflight.rs) |
| `default.json` | Mode `0600`, 1 byte to 8 MiB inclusive |
| `default.sha256` | Mode `0600`, 64 lowercase hexadecimal characters followed by exactly one LF, covering all bytes of `default.json` |
| `desktop.approved` | Only for a [paired installation](vpn-macos-service.md#pair-the-helper-with-signed-desktop). Root-only mode `0600`, created by the reviewed `approve-install` action. |
| `run/` | Mode `0700`, created if absent. Only regular, non-executable cache files are accepted inside. |

On Intel Macs the administrator may install either pinned Darwin build
at the same fixed `mihomo` path. The service and control commands keep the
checked file descriptor and its expected SHA-256 through verification.
A Desktop approval covers that exact build. To change it, stop the job,
review the replacement and renew the approval using the
[administrator procedure](vpn-macos-service.md#pair-the-helper-with-signed-desktop).
Changing your user installation leaves the system copy in place.

The helper requires real and effective UID 0, parent PID 1 and the fixed
executable path. It checks the fixed system plist against its compiled hash.
The loaded launchd job must report this PID, the fixed program and arguments,
the reviewed plist path, the correct type and a stable positive run count.
The helper repeats these checks and looks for a pre-existing root Mihomo
process before the configuration test and before handing off to the core.
An unreadable process list, occupied PF anchor or pending PF receipt blocks
the handoff. These observations use the system tools with bounded output.
The system `/usr/bin/codesign` checks the live helper PID with `--verify --strict`,
the Apple anchor and the Developer ID intermediate and application certificate
requirements. This rejects ad-hoc signatures. Standalone service startup
does not pin a specific Team ID. Neither mode verifies notarization.

**Source checkout after 3.2.0.** [The optional Desktop approval](../../native/vpn-helper/src/macos_desktop.rs)
records the independently supplied Team ID, version, SHA-256 of the fixed
Desktop launcher, helper, core, system plist and approved profile. No
credential or caller path enters the record. The helper checks its own
live signature and its on-disk executable and verifies the signed
`/Applications/Proxy Workbench.app` bundle, including nested code. The
requirement matches the Desktop updater's bundle ID, name, executable,
both version fields and certificate checks. Both programs must have
the approved Team ID. The service revalidates the files before each
core invocation. The Desktop executable is never run by the helper.

The [ordinary CLI](../../proxy_workbench/vpn/macos/control.py) checks for
the protected file by metadata only. The administrator's `status`, `start`
and `pf-arm` commands must match the pairing mode and, for a paired
installation, the current launcher hash. The administrator controls the
installation directory. Removing an approval would select standalone
mode on the next fresh review. Treat a missing approval as an installation
failure if the service was paired. A malformed record never selects
standalone mode. To permit local recovery, `stop` does not require Desktop.
Approval, start and arm previews have a two-minute wall-clock limit.
This catches stale handoffs and assumes a trusted local administrator and
system clock. It does not authenticate the preview or replace the review.

The helper runs `mihomo -t -d RUN -f -` and only on success replaces itself
with `mihomo -d RUN -f -`. Here `RUN` is the absolute path of `run/`, used as
the working directory and for `HOME`, `XDG_CONFIG_HOME`, `XDG_CACHE_HOME`
and `TMPDIR`. The inherited environment is cleared. Both invocations read the
same verified read-only profile descriptor on standard input, rewound before
each use. The helper checks file identity, permissions, change time and size
again before both commands. The signature and configuration checks each
have a 15-second deadline. Command output is discarded. Refusal returns
a nonzero status without printing profile data.

After handoff, launchd can stop Mihomo directly using the same PID. Stop
the job before replacing any artifact, then review and approve the new
profile and digest together. No live reload or revocation channel is provided.
The administrator must keep the installation and running files trusted
throughout use.

On macOS, `cargo test --offline --locked --workspace --manifest-path native/vpn-helper/Cargo.toml`
checks [direct CLI refusal](../../native/vpn-helper/tests/macos_service.rs) and
[simulated startup](../../native/vpn-helper/src/macos_tests.rs), including
file replacement between validation and handoff. Tests simulate signature
verification and both Mihomo invocations. They provide no evidence of a signed
system job, routing, DNS behavior, leak protection or cleanup on a device.

## Process runtime

Call `is_worker()` at the very beginning of the executable. In that branch
run `serve_worker` on a fixed, trusted implementation of `Runtime`, then exit.
The default CLI worker treats the admitted snapshot as opaque bytes. In the parent
pass `ProcessRuntime::new(Duration::from_secs(2))?` as the runtime argument
to `Session::new`. Bind the separate owner connection before the first
command. The existing command protocol is unchanged.

The controller re-executes the current application as a supervisor.
The supervisor re-executes the same application as a worker. Each receives
one fixed argument and a cleared environment. The default working directory
is the filesystem root. `is_worker()` covers both default roles. The CLI
checks `preflight::is_worker()` separately for the opt-in roles.
In the default branch, construct an inert runtime and exit with success
only when `serve_worker` succeeds.
Reserve exit code 76 for the supervisor. It means the worker failed and
the supervisor completed process cleanup. Other supervisor failures leave
cleanup unconfirmed.

The controller communicates directly with the worker through a private
socket pair inherited on standard input. A second pair connects only the
controller and supervisor through the supervisor's standard output. Both
channels require a matching kernel UID. The worker's standard output and
standard error are discarded. No shell is involved. The command client
cannot supply an executable, arguments, working directory or environment.
The worker receives a bounded snapshot (at most 8 MiB) for start or apply.
It must enforce its own accepted profile format and must never interpret
bytes as paths or instructions.

A single positive timeout of at most 30 seconds covers each operation.
The controller checks for owner loss and expiry while writing, waiting
for acknowledgment and waiting for normal exit on stop. Polling pauses
are 5 ms. On owner loss, failure or drop the controller requests immediate
group termination and allows one additional second to collect the supervisor
status. It retains an unconfirmed handle for cleanup retries. A timeout
cannot produce a successful operation receipt. The idle monitor detects
unexpected worker exit. A hang is detected at the next operation or on
owner loss. A blocked kernel process creation call can exceed the deadline.

### Abrupt loss of the parent process

Inside `serve_worker`, a dedicated reader watches the command socket
during start, apply and stop. A bounded queue passes complete operations
to the runtime. Losing the last controller descriptor, receiving an
incomplete frame or losing the channel terminates intake. A responsive
worker gets one second to stop on controller death. The supervisor
independently watches its lifetime socket and enforces this deadline even
if the worker is blocked. Normal stop requires a successful runtime call,
a matching acknowledgment, successful worker exit and successful supervisor
exit.

The [Unix supervision code](../../native/vpn-helper/peer/src/group.rs)
creates a fresh session with `setsid` and launches the worker in its
own process group. Only the supervisor waits for the worker. It restores
the default `SIGCHLD` disposition and observes exit with
`waitid(WNOWAIT)`. Before reaping it sends `SIGKILL` to that private
group, including any descendants still present after a normal or abnormal
worker exit. The unreaped leader reserves the group ID. No signal is sent
after reaping or to an ID from the wire. On macOS a worker exiting on
socket EOF can cause `EPERM` before `waitid` reports its exit. In that case
the supervisor waits up to 250 ms within the existing cleanup budget. It
requires both a confirmed exit and a `proc_listpgrppids` result showing
the leader as the sole group member before it reaps the worker.

This supports macOS and the Linux targets in [Peer identity](#peer-identity).
The process tree tests ran on macOS arm64. Linux execution remains unverified
here. Other Unix targets deny setup. Windows has no implementation.

Use trusted executables under the same ordinary account. Keep both
controller endpoints exclusive. The supervisor must remain runnable and
have exclusive child reaping rights. Worker descendants must stay in the
worker group, preserve credentials and use their own standard input.
Detached groups, a separately killed supervisor, stalled kernel tasks and
leaked control descriptors fall outside this guarantee. Confirmation
covers group signal delivery or an empty group and collection of the worker
and supervisor exit statuses. The OS reaps orphaned descendants. The
controller cannot report each descendant's exit or certify cleanup of
external resources. Supervision provides no privilege separation. Only the
[one-shot preflight](#check-the-installed-core) adds external binary pinning.

## Bind one reviewed profile

Use the [local profile store](../../native/vpn-helper/src/store.rs) for
private snapshots. Only the trusted controller can register a snapshot,
bind a local file or select a stable ID. These actions are local to the
controller.

1. Choose a private directory with mode `0700` under trusted parents.
   Pass its absolute path and the expected ordinary UID to
   `ProfileStore::open(uid, root)`. A new local socket pair verifies that
   the current process has that UID. The directory must belong to it.
2. After independent review call `store.register(id, pin, bytes)`. Supply
   a stable ID of 64 lowercase hexadecimal characters and a separate
   `Revision` containing the approved SHA-256. Registration checks the
   digest and size (1 byte through 8 MiB), creates a new `0600` file named
   by the ID and keeps its descriptor open. Registration never overwrites
   existing files. For an existing reviewed file, use
   `store.bind_file(id, pin, name)` instead. Supply a single filename
   within that directory. Binding opens the descriptor read-only and
   defers content verification to the confirmed session operations.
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
sessions, discard the store and bind the newly reviewed file or register
a new snapshot in a fresh directory. The controller owns cleanup of any
temporary files it creates, including after a failed write. Keep directory
ancestors and filesystem access controls trusted throughout the session.
Unix mode checks do not audit ACLs or isolate other programs running
under the same account.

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
peer addresses. The adapter accepts already-open streams only. It has no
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
Rust 1.99.1). The [`vpn-helper-peer`](../../native/vpn-helper/peer/src/lib.rs)
workspace member therefore declares one peer identity call per platform by hand.
The [socket type check](../../native/vpn-helper/peer/src/stream.rs) also uses
`getsockopt(SOL_SOCKET, SO_TYPE)` for paired channels. A datagram pair
can report peer credentials without reporting EOF on peer loss.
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
- The gate never accepts a PID or group ID as evidence of peer identity.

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

The [CLI tests](../../native/vpn-helper/tests/local_cli.rs) launch the actual
binary, verify both terminal results, and check removal of the temporary
directory. They cover owner disconnect, unexpected data, rejected owner
descriptors and unsupported arguments. The reviewed-file case also checks
a separate profile, incorrect pins, links, permissions and preservation
of the original. Run them with
`cargo test --offline --locked --manifest-path native/vpn-helper/Cargo.toml --test local_cli`.

The process tests re-execute the local Rust test binary with fixed arguments.
They exercise real hangs and unexpected exits during start, apply and stop,
an idle exit and owner loss during each blocked call. One test kills its
own controller using its `Child` handle. The worker has a child and a
grandchild. Both signal readiness and retain a separate witness socket
until exit. EOF verifies that the entire tree exited during each blocked
operation and after cooperative idle cleanup. Other tests cover normal
stop, cancellation, drop, worker crash, missing supervisor confirmation
and an unrelated worker that must keep serving commands.
The workspace tests also include the session transitions, refusal after close,
cancellation, profile drift after confirmation, failed starts and applies,
stop retry and cleanup on drop. SHA-256 checks include standard single-block,
padding-boundary and million-byte vectors. These checks are local and do
not establish the security of an operator-supplied runtime.

Run `python3 -m unittest tests.native.test_vpn_helper tests.integrations.test_helper_smoke tests.project.test_helper_confirm tests.project.test_helper_pair`
from the repository root. The first module runs `cargo test` and
`cargo clippy -D warnings` for the workspace under
`tests.support.offline_guard.offline_network()`. Cargo runs with `--offline --locked`,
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

The focused `tests.project.test_helper_confirm` module runs the Rust confirmation
tests with the same offline Cargo wrapper. Socket pairs exercise issued
tokens, an altered revision, replay after a gate restart with the same ID
and a different configured UID. Private test inputs simulate temporary
source failure, short reads and zero bytes. A test moves the pending deadline
to the present to exercise expiry without waiting 30 seconds.

`tests.project.test_helper_pair` checks both sides of the protocol on real Unix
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

The [package job](../../.github/workflows/ci.yml) runs
`cargo test --offline --locked --workspace --release --manifest-path native/vpn-helper/Cargo.toml`
and the observer test on macOS and Ubuntu before building the wheel.
Cargo is required in this step. Local confirmation tests passed on macOS
arm64. Hosted runs, including the Linux kernel check, are pending.

Run `cargo test --offline --locked --manifest-path native/vpn-helper/Cargo.toml --test session`
to check registration, owner and permission failures, replacement, links,
growth, changed bytes and revocation after confirmation.

An approval UI, durable approvals, a general launcher for passing individual
command descriptors and Windows transport remain unimplemented. The macOS
service has no bridge to these unprivileged command descriptors. This suite
provides no evidence of VPN operation or traffic leak protection.

## macOS PF control

The [administrator procedure and local recovery](vpn-macos-service.md#optional-pf-filter)
use three actions in the existing signed `macos-control` entry. There is no
privileged Python process, PF daemon, shell, elevation request or listener.

* `pf-arm` uses the full running-job handoff plus `--accept-disconnect`.
  [The Darwin seam](../../native/vpn-helper/peer/src/launchd.rs) inspects that
  PID's descriptors via `proc_pidinfo` and `proc_pidfdinfo`. It expects one
  utun kernel control, maps its nonzero unit to `utun(unit-1)` and requires
  both route samples on that interface. This assumes Darwin's 64-bit
  `proc_fdinfo` and `socket_fdinfo` layouts and unit numbering. Ambiguous
  results or changed process checks deny confirmation.
* [The filter](../../native/vpn-helper/src/macos_pf.rs) uses only quick outbound
  drops, never a pass or a state flush. The administrator's first filter
  hook excludes lo0. The helper excludes the sampled utun and blocks direct
  IPv6, other IPv4 destinations, fragments, other TCP ports, non-root and
  unknown TCP owners and protocol numbers 1–255 except TCP. PF protocol
  zero is a wildcard and cannot be selected separately. Do not use this as
  a boundary against raw packets from privileged software. The exception
  is for a root socket to one approved IP and port, without process binding.
* The controller and service lock the verified helper executable across
  job changes, launch checks and all PF operations. The service allows
  three seconds for a requesting controller to return. The helper requires
  an empty dedicated anchor, checks syntax, then saves the expected rule
  listing as `pf.expected` (root, 0600, exclusive creation) in the installation
  directory. The receipt contains private network details. Only filter rules
  in that anchor are loaded from generated standard input. A timeout,
  mismatched listing or lost observation after loading leaves the receipt
  and any active rules in place.
* `pf-status TEAM HELPER_SHA256` and
  `pf-release TEAM HELPER_SHA256 --accept-direct` require the same trusted
  signed helper. Neither requires installed Desktop, core, profile or
  route files. Both skip core architecture detection. Status also works
  during a running job. Release requires a stopped job or the specific
  launchctl missing-service diagnostic and
  no observed root Mihomo process. The helper rechecks this state across
  a 60-second interactive terminal confirmation, compares the receipt
  and anchor again and loads an empty filter only if the anchor is
  occupied. It verifies emptiness and stopped state before removing
  the receipt. A second attempt can finish after a lost reply. Exclusive
  administrative ownership is essential. PF readback and load are separate
  calls and cannot prevent a competing writer.

On a Mac, run `python3 -m unittest tests.vpn.macos.test_macpf204 tests.vpn.macos.test_macguard155`
with Cargo installed. These tests use the ordinary CLI, temporary files
and a Rust test double for
every system command and interface observation. This does not exercise a
real PF parser, kernel socket layout, administrator account or traffic path.
