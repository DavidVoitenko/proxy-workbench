// SPDX-License-Identifier: MIT
//! Bind the kernel-checked pair to one reviewed profile and one runtime.
#![forbid(unsafe_code)]

use crate::{sha256, Command, Denied, Gate, IssuedPair, Revision, Role};
use std::os::unix::net::UnixStream;

/// Trusted local implementation, initially stopped. Consume exactly the supplied
/// bytes. Stop must tolerate a partial start or apply and support cleanup retries.
pub trait Runtime {
    fn start(&mut self, snapshot: &[u8]) -> Result<(), Denied>;
    fn apply_profile(&mut self, snapshot: &[u8]) -> Result<(), Denied>;
    fn stop(&mut self) -> Result<(), Denied>;
}

/// Last confirmed lifecycle state. Only Stopped and Running accept commands.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum State {
    Stopped,
    Running,
    Closed,
    StopRequired,
}

#[derive(Debug, PartialEq, Eq)]
pub struct Receipt {
    pub id: u64,
    pub state: State,
}

/// Owner of the only gate that may operate this runtime. Neither a caller's
/// Authorized value nor a client-supplied profile is an input to execution.
pub struct Session<R: Runtime, F> {
    gate: Gate,
    runtime: R,
    load: F,
    state: State,
}

/// Exactly one attempt. Dropping it cancels even a queued confirmation.
#[must_use = "receive or cancel this attempt"]
pub struct Attempt<'a> {
    pair: IssuedPair<'a>,
    runtime: &'a mut dyn Runtime,
    load: &'a mut dyn FnMut() -> Result<Vec<u8>, Denied>,
    state: &'a mut State,
}

fn stop(runtime: &mut dyn Runtime, state: &mut State, next: State) -> Result<(), Denied> {
    if matches!(*state, State::Running | State::StopRequired) {
        *state = State::StopRequired;
        runtime.stop()?;
    }
    *state = next;
    Ok(())
}

impl<R: Runtime, F: FnMut() -> Result<Vec<u8>, Denied>> Session<R, F> {
    /// All inputs come from the trusted owner. 'approved' is the independent
    /// lower-case SHA-256 pin of the whole snapshot, including credential revision.
    pub fn new(uid: u32, role: Role, approved: Revision, load: F, runtime: R) -> Self {
        Self {
            gate: Gate::new(uid, role, Some(approved)),
            runtime,
            load,
            state: State::Stopped,
        }
    }

    /// Issue only after the owner has independently confirmed this operation.
    pub fn issue_to(
        &mut self,
        command: Command,
        stream: UnixStream,
    ) -> Result<Attempt<'_>, Denied> {
        match (self.state, command) {
            (State::Stopped, Command::Start(_) | Command::Status)
            | (State::Running, Command::ApplyProfile(_) | Command::Stop | Command::Status) => {}
            _ => return Err(Denied),
        }
        Ok(Attempt {
            pair: self.gate.issue_to(command, stream)?,
            state: &mut self.state,
            runtime: &mut self.runtime,
            load: &mut self.load,
        })
    }

    /// Local lifecycle inspection by the trusted owner. Remote status requires a pair.
    pub fn state(&self) -> State {
        self.state
    }

    /// Terminal. A failed stop permits cleanup retries only, never another command.
    pub fn close(&mut self) -> Result<(), Denied> {
        stop(&mut self.runtime, &mut self.state, State::Closed)
    }
}

impl<R: Runtime, F> Drop for Session<R, F> {
    fn drop(&mut self) {
        let _ = stop(&mut self.runtime, &mut self.state, State::Closed);
    }
}

impl Attempt<'_> {
    pub fn cancel(self) {
        self.pair.cancel();
    }

    /// Consume the pair and execute once. A failed transition yields no success
    /// receipt. Even a failed start might have partially changed the runtime.
    pub fn receive(self) -> Result<Receipt, Denied> {
        let authorized = self.pair.receive()?;
        match authorized.command() {
            Command::Status => {}
            Command::Stop => stop(self.runtime, self.state, State::Stopped)?,
            Command::Start(pin) | Command::ApplyProfile(pin) => {
                let snapshot = (self.load)()
                    .ok()
                    .filter(|bytes| !bytes.is_empty() && sha256::matches(bytes, pin));
                let Some(bytes) = snapshot else {
                    stop(self.runtime, self.state, State::Closed)?;
                    return Err(Denied);
                };
                *self.state = State::StopRequired;
                let result = if matches!(authorized.command(), Command::Start(_)) {
                    self.runtime.start(&bytes)
                } else {
                    self.runtime.apply_profile(&bytes)
                };
                if result.is_err() {
                    stop(self.runtime, self.state, State::Closed)?;
                    return Err(Denied);
                }
                *self.state = State::Running;
            }
        }
        Ok(Receipt {
            id: authorized.id(),
            state: *self.state,
        })
    }
}
