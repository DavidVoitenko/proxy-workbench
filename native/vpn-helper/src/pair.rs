// SPDX-License-Identifier: AGPL-3.0-only
//! One inherited Unix socket for both confirmation delivery and admission.
#![forbid(unsafe_code)]

use super::{
    matches_command, read_one, Authorized, Command, Delivery, Denied, Gate, Pending, FRAME_SIZE,
    KERNEL_PEER_CHECK, READ_BUDGET,
};
use std::io::Write;
use std::net::Shutdown;
use std::os::unix::net::UnixStream;
use std::time::Instant;

/// A single pending attempt tied to one descriptor. Drop to cancel.
/// The gate cannot start a second operation while this handle is live.
#[must_use = "receive the response or cancel the attempt"]
pub struct IssuedPair<'a> {
    gate: &'a mut Gate,
    stream: UnixStream,
    pending: Pending,
}

impl Gate {
    /// Deliver only a command independently approved by the controller.
    /// Use a fresh, exclusive inherited pair. Calling this method permanently
    /// disables unpaired issuance on this gate, including on failure.
    pub fn issue_to(
        &mut self,
        command: Command,
        stream: UnixStream,
    ) -> Result<IssuedPair<'_>, Denied> {
        self.delivery = Delivery::Paired;
        check_pair(&stream, self.uid)?;
        self.issue_random(command)?;
        // Detach before any write. Partial delivery, cancellation or a lost
        // handle cannot make this token redeemable on a different socket.
        let pending = self.pending.take().ok_or(Denied)?;
        let mut frame = [0; FRAME_SIZE];
        frame[..4].copy_from_slice(b"PWC1");
        frame[4..12].copy_from_slice(&pending.id.to_be_bytes());
        let (opcode, revision) = command.fields();
        frame[12] = opcode;
        if let Some(revision) = revision {
            frame[13..77].copy_from_slice(revision.as_bytes());
        }
        frame[77..].copy_from_slice(&pending.token);
        let deadline = pending.expires.min(Instant::now() + READ_BUDGET);
        send_one(&stream, &frame, deadline)?;
        Ok(IssuedPair {
            gate: self,
            stream,
            pending,
        })
    }
}

impl IssuedPair<'_> {
    /// Consume the attempt even on refusal, timeout or disconnect.
    pub fn receive(self) -> Result<Authorized, Denied> {
        check_user(&self.stream, self.gate.uid)?;
        Gate::admit(self.stream, self.pending)
    }

    /// Discard the pending operation and close this endpoint.
    pub fn cancel(self) {}
}

/// Client side. Both the expected account and command come from trusted
/// local state. The returned ID indicates submission only, never admission.
pub fn confirm_pair(stream: UnixStream, uid: u32, expected: Command) -> Result<u64, Denied> {
    check_pair(&stream, uid)?;
    let deadline = Instant::now() + READ_BUDGET;
    let mut frame = read_one(&stream, deadline)?;
    let id = u64::from_be_bytes(frame[4..12].try_into().map_err(|_| Denied)?);
    if &frame[..4] != b"PWC1"
        || id == 0
        || !matches_command(&frame, expected)
        || frame[77..] == [0; 32]
    {
        return Err(Denied);
    }
    frame[..4].copy_from_slice(b"PWH1");
    send_one(&stream, &frame, deadline)?;
    Ok(id)
}

// No named socket endpoints on this path. Exclusive inheritance still
// depends on the supervisor controlling descriptor ownership.
pub(super) fn check_pair(stream: &UnixStream, uid: u32) -> Result<(), Denied> {
    check_user(stream, uid)?;
    if !vpn_helper_peer::is_stream(stream)
        || !stream.local_addr().map_err(|_| Denied)?.is_unnamed()
        || !stream.peer_addr().map_err(|_| Denied)?.is_unnamed()
    {
        return Err(Denied);
    }
    Ok(())
}

// Never consult an injectable peer adapter for the delivery path.
fn check_user(stream: &UnixStream, uid: u32) -> Result<(), Denied> {
    if uid == 0
        || (cfg!(target_os = "linux") && uid == 65534)
        || KERNEL_PEER_CHECK(stream) != Some(uid)
    {
        return Err(Denied);
    }
    Ok(())
}

fn send_one(
    mut stream: &UnixStream,
    frame: &[u8; FRAME_SIZE],
    deadline: Instant,
) -> Result<(), Denied> {
    let mut bytes = &frame[..];
    while !bytes.is_empty() {
        let remaining = deadline
            .checked_duration_since(Instant::now())
            .ok_or(Denied)?;
        stream
            .set_write_timeout(Some(remaining))
            .map_err(|_| Denied)?;
        let n = stream.write(bytes).map_err(|_| Denied)?;
        if n == 0 {
            return Err(Denied);
        }
        bytes = &bytes[n..];
    }
    stream.shutdown(Shutdown::Write).map_err(|_| Denied)?;
    if Instant::now() >= deadline {
        return Err(Denied);
    }
    Ok(())
}
