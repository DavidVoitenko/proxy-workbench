// SPDX-License-Identifier: AGPL-3.0-only
//! Bind the kernel-checked pair to one reviewed profile and one runtime.
#![forbid(unsafe_code)]

use crate::{pair, sha256, Authorized, Command, Denied, Gate, IssuedPair, Revision, Role};
use std::io::{ErrorKind, Read};
use std::os::unix::net::UnixStream;
use std::sync::{Arc, Mutex, MutexGuard};
use std::thread::{self, JoinHandle};
use std::time::Duration;

/// Only the three operations that can touch the runtime. No client arguments.
pub enum Operation<'a> {
    Start(&'a [u8]),
    Apply(&'a [u8]),
    Stop,
}

/// Trusted local implementation, initially stopped. Consume exactly the supplied
/// bytes. Stop must tolerate a partial start or apply and support cleanup retries.
pub trait Runtime {
    fn start(&mut self, snapshot: &[u8]) -> Result<(), Denied>;
    fn apply_profile(&mut self, snapshot: &[u8]) -> Result<(), Denied>;
    fn stop(&mut self) -> Result<(), Denied>;

    /// Runtimes that wait on another process can poll for owner loss during a call.
    fn invoke(&mut self, op: Operation<'_>, _lost: &mut dyn FnMut() -> bool) -> Result<(), Denied> {
        match op {
            Operation::Start(bytes) => self.start(bytes),
            Operation::Apply(bytes) => self.apply_profile(bytes),
            Operation::Stop => self.stop(),
        }
    }

    /// Nonblocking health check when the last confirmed state is Running.
    fn alive(&mut self) -> bool {
        true
    }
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

/// A clean terminal result, distinct from a successfully executed Stop command.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum End {
    Closed,
    OwnerLost,
}

/// The trusted controller must not report a finished session on this error.
#[derive(Debug, PartialEq, Eq)]
pub struct CleanupFailed;

/// The gate and profile loader stay on the controller thread. Only the runtime
/// must be shareable with the optional owner monitor.
pub struct Session<R: Runtime, F> {
    gate: Gate,
    load: F,
    local: Arc<Mutex<Local<R>>>,
    monitor: Option<JoinHandle<()>>,
}

struct Local<R> {
    runtime: R,
    state: State,
    owner: Option<UnixStream>,
    end: End,
}

fn lock<R>(local: &Mutex<Local<R>>) -> MutexGuard<'_, Local<R>> {
    // A runtime panic must never make cleanup unreachable or authorize reuse.
    local.lock().unwrap_or_else(|poison| poison.into_inner())
}

// This socket is silent. The monitor and runtime poll under the same lock.
fn owner_lost(owner: &mut Option<UnixStream>, end: &mut End) -> bool {
    if let Some(stream) = owner {
        if !matches!(stream.read(&mut [0]), Err(e) if e.kind() == ErrorKind::WouldBlock) {
            *end = End::OwnerLost;
            *owner = None;
        }
    }
    *end == End::OwnerLost
}

impl<R: Runtime> Local<R> {
    fn invoke(&mut self, op: Operation<'_>) -> Result<(), Denied> {
        self.runtime
            .invoke(op, &mut || owner_lost(&mut self.owner, &mut self.end))
    }

    fn stop(&mut self, next: State) -> Result<(), Denied> {
        if matches!(self.state, State::Running | State::StopRequired) {
            self.state = State::StopRequired;
            self.invoke(Operation::Stop)?;
        }
        self.state = if self.end == End::OwnerLost {
            State::Closed
        } else {
            next
        };
        Ok(())
    }

    // Only the owner holds the other end. This is a silent lifetime signal,
    // never a stream of commands. EOF, data and read errors are all terminal.
    fn check_owner(&mut self) -> Result<(), Denied> {
        if !matches!(self.state, State::Stopped | State::Running) {
            return Err(Denied);
        }
        if owner_lost(&mut self.owner, &mut self.end)
            || (self.state == State::Running && !self.runtime.alive())
        {
            self.stop(State::Closed)?;
            return Err(Denied);
        }
        Ok(())
    }

    fn execute(&mut self, op: Authorized, snapshot: Option<Vec<u8>>) -> Result<Receipt, Denied> {
        self.check_owner()?;
        match op.command() {
            Command::Status => {}
            Command::Stop => {
                self.stop(State::Stopped)?;
                self.check_owner()?;
            }
            Command::Start(_) | Command::ApplyProfile(_) => {
                let Some(bytes) = snapshot else {
                    self.stop(State::Closed)?;
                    return Err(Denied);
                };
                self.state = State::StopRequired;
                let result = if matches!(op.command(), Command::Start(_)) {
                    self.invoke(Operation::Start(&bytes))
                } else {
                    self.invoke(Operation::Apply(&bytes))
                };
                if result.is_err() {
                    self.stop(State::Closed)?;
                    return Err(Denied);
                }
                self.state = State::Running;
                self.check_owner()?;
            }
        }
        Ok(Receipt {
            id: op.id(),
            state: self.state,
        })
    }
}

/// Exactly one attempt. Dropping it cancels even a queued confirmation.
#[must_use = "receive or cancel this attempt"]
pub struct Attempt<'a> {
    pair: IssuedPair<'a>,
    execute: Box<dyn FnOnce(Authorized) -> Result<Receipt, Denied> + 'a>,
}

impl<R: Runtime, F: FnMut() -> Result<Vec<u8>, Denied>> Session<R, F> {
    /// All inputs come from the trusted owner. 'approved' is the independent
    /// lower-case SHA-256 pin of the whole snapshot, including credential revision.
    pub fn new(uid: u32, role: Role, approved: Revision, load: F, runtime: R) -> Self {
        Self {
            gate: Gate::new(uid, role, Some(approved)),
            load,
            local: Arc::new(Mutex::new(Local {
                runtime,
                state: State::Stopped,
                owner: None,
                end: End::Closed,
            })),
            monitor: None,
        }
    }

    /// Bind one exclusive inherited lifetime pair before the first approval.
    /// If setup fails, this session cannot fall back to unmonitored operation.
    pub fn watch_owner(&mut self, owner: UnixStream) -> Result<(), Denied>
    where
        R: Send + 'static,
    {
        if self.monitor.is_some() || self.gate.last_id != 0 || self.state() != State::Stopped {
            return Err(Denied);
        }
        let mut local = lock(&self.local);
        local.state = State::Closed;
        pair::check_pair(&owner, self.gate.uid)?;
        owner.set_nonblocking(true).map_err(|_| Denied)?;
        local.owner = Some(owner);
        local.state = State::Stopped;
        local.check_owner()?;
        let shared = Arc::clone(&self.local);
        let handle = thread::Builder::new().spawn(move || loop {
            if lock(&shared).check_owner().is_err() {
                break;
            }
            thread::park_timeout(Duration::from_millis(25));
        });
        match handle {
            Ok(worker) => {
                self.monitor = Some(worker);
                Ok(())
            }
            Err(_) => {
                local.state = State::Closed;
                local.owner = None;
                Err(Denied)
            }
        }
    }

    /// Issue only after the owner has independently confirmed this operation.
    pub fn issue_to(
        &mut self,
        command: Command,
        stream: UnixStream,
    ) -> Result<Attempt<'_>, Denied> {
        {
            let mut local = lock(&self.local);
            local.check_owner()?;
            match (local.state, command) {
                (State::Stopped, Command::Start(_) | Command::Status)
                | (State::Running, Command::ApplyProfile(_) | Command::Stop | Command::Status) => {}
                _ => return Err(Denied),
            }
        }
        let pair = self.gate.issue_to(command, stream)?;
        let local = &self.local;
        let load = &mut self.load;
        Ok(Attempt {
            pair,
            execute: Box::new(move |op| {
                // Never hold the runtime lock across confirmation or a profile read.
                lock(local).check_owner()?;
                let snapshot = match op.command() {
                    Command::Start(pin) | Command::ApplyProfile(pin) => load()
                        .ok()
                        .filter(|bytes| !bytes.is_empty() && sha256::matches(bytes, pin)),
                    _ => None,
                };
                let mut local = lock(local);
                local.execute(op, snapshot)
            }),
        })
    }

    pub fn state(&self) -> State {
        lock(&self.local).state
    }

    /// Stop, release the lifetime descriptor, and join the monitor. Surface a
    /// failed asynchronous cleanup before accepting an explicit cleanup retry.
    pub fn finish(&mut self) -> Result<End, CleanupFailed> {
        let result = {
            let mut local = lock(&self.local);
            let _ = local.check_owner();
            let outcome = if self.monitor.is_some()
                && local.end == End::OwnerLost
                && local.state == State::StopRequired
            {
                Err(CleanupFailed)
            } else {
                local
                    .stop(State::Closed)
                    .map_err(|_| CleanupFailed)
                    .map(|_| local.end)
            };
            local.owner = None;
            outcome
        };
        self.join_monitor()?;
        result
    }

    /// Compatibility form for callers requiring a uniform refusal.
    pub fn close(&mut self) -> Result<(), Denied> {
        self.finish().map(|_| ()).map_err(|_| Denied)
    }
}

impl<R: Runtime, F> Session<R, F> {
    fn join_monitor(&mut self) -> Result<(), CleanupFailed> {
        if let Some(worker) = self.monitor.take() {
            worker.thread().unpark();
            worker.join().map_err(|_| CleanupFailed)?;
        }
        Ok(())
    }
}

impl<R: Runtime, F> Drop for Session<R, F> {
    fn drop(&mut self) {
        {
            let mut local = lock(&self.local);
            local.owner = None;
            let _ = local.stop(State::Closed);
        }
        let _ = self.join_monitor();
    }
}

impl Attempt<'_> {
    pub fn cancel(self) {
        self.pair.cancel();
    }

    pub fn receive(self) -> Result<Receipt, Denied> {
        (self.execute)(self.pair.receive()?)
    }
}
