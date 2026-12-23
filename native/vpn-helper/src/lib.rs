// SPDX-License-Identifier: AGPL-3.0-only
//! Unix command admission, local profile lifecycle and a separate macOS launchd entry.
//!
//! Peer identity comes from the `vpn-helper-peer` seam (`peer/`), which holds
//! the only platform FFI. This crate stays `forbid(unsafe_code)`.
//! Integration: `Gate::new(uid, role, approved)` checks the kernel-reported
//! peer UID of every stream; `PEER_UID_SUPPORTED` is `false` on platforms
//! where that is impossible, in which case every connection is denied.
#![forbid(unsafe_code)]
#![cfg(unix)]

use std::fs::File;
use std::io::{self, Read};
use std::os::unix::fs::FileTypeExt;
use std::os::unix::net::UnixStream;
use std::time::{Duration, Instant};

#[cfg(target_os = "macos")]
mod macos;
#[cfg(target_os = "macos")]
pub use macos::{macos_control, macos_service};
mod pair;
pub mod preflight;
mod process;
mod session;
mod sha256;
mod store;
pub use pair::{confirm_pair, IssuedPair};
pub use process::{is_worker, serve_worker, ProcessRuntime};
pub use session::{Attempt, CleanupFailed, End, Operation, Receipt, Runtime, Session, State};
pub use store::ProfileStore;

const FRAME_SIZE: usize = 109;
const APPROVAL_LIFETIME: Duration = Duration::from_secs(30);
const READ_BUDGET: Duration = Duration::from_secs(1);

/// One refusal for all failures. Never include request bytes, secrets or OS errors.
#[derive(Debug, PartialEq, Eq)]
pub struct Denied;

/// Opaque reference to an immutable profile revision in the helper's trusted store.
#[derive(Clone, Copy, PartialEq, Eq)]
pub struct Revision([u8; 64]);

impl Revision {
    /// Parsing a reference by itself confers no authority.
    pub fn parse(reference: &str) -> Result<Self, Denied> {
        let bytes: [u8; 64] = reference.as_bytes().try_into().map_err(|_| Denied)?;
        if !bytes.iter().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')) {
            return Err(Denied);
        }
        Ok(Self(bytes))
    }

    pub fn as_bytes(&self) -> &[u8; 64] {
        &self.0
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Command {
    Start(Revision),
    Stop,
    ApplyProfile(Revision),
    Status,
}

impl Command {
    fn fields(self) -> (u8, Option<Revision>) {
        match self {
            Self::Start(rev) => (1, Some(rev)),
            Self::Stop => (2, None),
            Self::ApplyProfile(rev) => (3, Some(rev)),
            Self::Status => (4, None),
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Role {
    Observer,
    Operator,
}

/// Constructed only after a complete, authenticated match. Carries no token.
pub struct Authorized {
    id: u64,
    command: Command,
}

impl Authorized {
    pub fn id(&self) -> u64 {
        self.id
    }

    pub fn command(&self) -> Command {
        self.command
    }
}

/// For delivery over a separate protected channel. Deliberately neither
/// printable nor clonable. Consuming this value does not cancel the attempt.
pub struct Confirmation {
    id: u64,
    token: [u8; 32],
}

impl Confirmation {
    pub fn id(&self) -> u64 {
        self.id
    }

    pub fn into_token(self) -> [u8; 32] {
        self.token
    }
}

struct Pending {
    id: u64,
    command: Command,
    token: [u8; 32],
    expires: Instant,
}

/// The trusted adapter must obtain credentials from this exact connected socket.
/// Return None if the OS does not establish a peer UID. Do not read client data.
pub type PeerCheck = fn(&UnixStream) -> Option<u32>;

/// Kernel peer check used by [`Gate::new`]: `getpeereid` on macOS,
/// `SO_PEERCRED` on Linux, `None` everywhere else.
pub const KERNEL_PEER_CHECK: PeerCheck = vpn_helper_peer::peer_uid;

/// Whether [`KERNEL_PEER_CHECK`] can ever succeed on this build.
pub const PEER_UID_SUPPORTED: bool = vpn_helper_peer::SUPPORTED;

// A gate can move to a stricter delivery method, never back to a weaker one.
#[derive(PartialEq, Eq)]
enum Delivery {
    External,
    System,
    Paired,
}

/// One trusted principal, at most one confirmed operation, no client-provided policy.
pub struct Gate {
    uid: u32,
    role: Role,
    approved: Option<Revision>,
    peer_check: PeerCheck,
    last_id: u64,
    pending: Option<Pending>,
    delivery: Delivery,
}

impl Gate {
    /// Production gate: admits only streams whose kernel-reported peer UID is
    /// `uid`. Denies everything on platforms without [`PEER_UID_SUPPORTED`].
    pub fn new(uid: u32, role: Role, approved: Option<Revision>) -> Self {
        Self::with_peer_check(uid, role, approved, KERNEL_PEER_CHECK)
    }

    /// Trusted setup only, and test doubles. Replace the entire gate on a role
    /// or revision change.
    pub fn with_peer_check(
        uid: u32,
        role: Role,
        approved: Option<Revision>,
        peer_check: PeerCheck,
    ) -> Self {
        Self {
            uid,
            role,
            approved,
            peer_check,
            last_id: 0,
            pending: None,
            delivery: Delivery::External,
        }
    }

    /// Trusted control plane only, after independent approval of this command.
    /// The first call permanently disables caller-supplied tokens on this gate,
    /// even if the system randomness source fails. Retry only through `issue`.
    pub fn issue(&mut self, command: Command) -> Result<Confirmation, Denied> {
        if self.delivery == Delivery::Paired {
            return Err(Denied);
        }
        self.issue_random(command)
    }

    fn issue_random(&mut self, command: Command) -> Result<Confirmation, Denied> {
        self.issue_from(command, || {
            let file = File::open("/dev/urandom")?;
            if !file.metadata()?.file_type().is_char_device() {
                return Err(io::ErrorKind::InvalidData.into());
            }
            Ok(file)
        })
    }

    fn issue_from<R: Read>(
        &mut self,
        command: Command,
        open: impl FnOnce() -> io::Result<R>,
    ) -> Result<Confirmation, Denied> {
        if self.delivery == Delivery::External {
            self.delivery = Delivery::System;
        }
        self.reserve(command, || {
            let mut token = [0; 32];
            open()
                .and_then(|mut source| source.read_exact(&mut token))
                .map_err(|_| Denied)?;
            Ok(token)
        })
    }

    /// Compatibility for trusted controllers that supply their own fresh
    /// random tokens. Unavailable after calling [`Gate::issue`].
    pub fn confirm(&mut self, command: Command, token: [u8; 32]) -> Result<u64, Denied> {
        if self.delivery != Delivery::External {
            return Err(Denied);
        }
        self.reserve(command, || Ok(token)).map(|c| c.id)
    }

    fn reserve(
        &mut self,
        command: Command,
        make_token: impl FnOnce() -> Result<[u8; 32], Denied>,
    ) -> Result<Confirmation, Denied> {
        let now = Instant::now();
        if self.uid == u32::MAX
            || self.pending.as_ref().is_some_and(|p| p.expires > now)
            || (self.role == Role::Observer && command != Command::Status)
        {
            return Err(Denied);
        }
        if let (_, Some(revision)) = command.fields() {
            if self.approved != Some(revision) {
                return Err(Denied);
            }
        }
        let id = self.last_id.checked_add(1).ok_or(Denied)?;
        let expires = now.checked_add(APPROVAL_LIFETIME).ok_or(Denied)?;
        let token = make_token()?;
        if token == [0; 32] || Instant::now() >= expires {
            return Err(Denied);
        }
        self.last_id = id;
        self.pending = Some(Pending {
            id,
            command,
            token,
            expires,
        });
        Ok(Confirmation { id, token })
    }

    pub fn cancel(&mut self) {
        self.pending = None;
    }

    /// Takes ownership of one connected socket. A matching UID gets a single
    /// attempt, including a failed authentication, timeout or disconnect.
    pub fn receive(&mut self, stream: UnixStream) -> Result<Authorized, Denied> {
        if (self.peer_check)(&stream) != Some(self.uid) {
            return Err(Denied);
        }
        let pending = self.pending.take().ok_or(Denied)?;
        Self::admit(stream, pending)
    }

    fn admit(stream: UnixStream, pending: Pending) -> Result<Authorized, Denied> {
        let deadline = pending.expires.min(Instant::now() + READ_BUDGET);
        let frame = read_one(&stream, deadline)?;

        // Match against the trusted operation directly. No client data ever
        // becomes a command, file name, user identity or argument.
        if &frame[..4] != b"PWH1"
            || frame[4..12] != pending.id.to_be_bytes()
            || !matches_command(&frame, pending.command)
        {
            return Err(Denied);
        }

        // Scan the full fixed-width token, with no first-difference branch.
        let mut diff = 0u8;
        for (a, b) in pending.token.iter().zip(&frame[77..]) {
            diff |= std::hint::black_box(a ^ b);
        }
        if diff != 0 || Instant::now() >= deadline {
            return Err(Denied);
        }
        Ok(Authorized {
            id: pending.id,
            command: pending.command,
        })
    }
}

fn matches_command(frame: &[u8; FRAME_SIZE], command: Command) -> bool {
    let (opcode, revision) = command.fields();
    let profile = revision.as_ref().map_or(&[0; 64], Revision::as_bytes);
    frame[12] == opcode && &frame[13..77] == profile
}

/// Require EOF after exactly one frame. Recompute the remaining budget after
/// every read so a trickle of bytes cannot extend the connection indefinitely.
fn read_one(mut stream: &UnixStream, deadline: Instant) -> Result<[u8; FRAME_SIZE], Denied> {
    let mut bytes = [0; FRAME_SIZE + 1];
    let mut used = 0;
    while used < bytes.len() {
        let remaining = deadline
            .checked_duration_since(Instant::now())
            .ok_or(Denied)?;
        if let Err(error) = stream.set_read_timeout(Some(remaining)) {
            // Darwin can return EINVAL once both ends have half-closed.
            // Drain only already-queued bytes; never perform an unbounded read.
            if !cfg!(target_os = "macos") || error.kind() != io::ErrorKind::InvalidInput {
                return Err(Denied);
            }
            stream.set_nonblocking(true).map_err(|_| Denied)?;
        }
        let n = stream.read(&mut bytes[used..]).map_err(|_| Denied)?;
        if n == 0 {
            return bytes[..used].try_into().map_err(|_| Denied);
        }
        used += n;
    }
    Err(Denied)
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    #[test]
    fn operation_ids_never_wrap() {
        let mut gate = Gate::new(1, Role::Observer, None);
        gate.last_id = u64::MAX;
        assert_eq!(gate.confirm(Command::Status, [7; 32]), Err(Denied));
        assert!(gate.issue(Command::Status).is_err());
        assert!(gate.pending.is_none());
    }

    #[test]
    fn confirmation_source_failure_cannot_downgrade_or_spend_an_id() {
        let mut gate = Gate::new(1, Role::Observer, None);
        let unavailable = || Err::<io::Empty, _>(io::ErrorKind::WouldBlock.into());
        assert!(gate.issue_from(Command::Status, unavailable).is_err());
        assert_eq!(gate.confirm(Command::Status, [7; 32]), Err(Denied));
        assert!(gate
            .issue_from(Command::Status, || Ok(&[7; 31][..]))
            .is_err());
        assert!(gate
            .issue_from(Command::Status, || Ok(&[0; 32][..]))
            .is_err());
        assert!(gate.pending.is_none());
        assert_eq!(gate.issue(Command::Status).unwrap().id(), 1);
    }

    #[test]
    fn expired_confirmation_refuses_even_a_complete_frame() {
        let mut gate = Gate::with_peer_check(1, Role::Observer, None, |_| Some(1));
        let before = Instant::now();
        let issued = gate.issue(Command::Status).unwrap();
        let expires = gate.pending.as_ref().unwrap().expires;
        assert!(expires >= before + Duration::from_secs(30));
        assert!(expires <= Instant::now() + Duration::from_secs(30));
        gate.pending.as_mut().unwrap().expires = Instant::now();
        let (mut client, server) = UnixStream::pair().unwrap();
        let mut frame = [0; FRAME_SIZE];
        frame[..4].copy_from_slice(b"PWH1");
        frame[4..12].copy_from_slice(&issued.id().to_be_bytes());
        frame[12] = 4;
        frame[77..].copy_from_slice(&issued.into_token());
        client.write_all(&frame).unwrap();
        client.shutdown(std::net::Shutdown::Write).unwrap();
        assert!(gate.receive(server).is_err());
        assert_eq!(gate.issue(Command::Status).unwrap().id(), 2);
    }
}
