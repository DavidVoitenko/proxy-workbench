// SPDX-License-Identifier: MIT
//! Direct child runtime for a cooperating, trusted, unprivileged executable.
#![forbid(unsafe_code)]

use crate::{pair, Denied, Operation, Runtime, KERNEL_PEER_CHECK};
use std::io::{ErrorKind, Read, Write};
use std::os::fd::{AsFd, OwnedFd};
use std::os::unix::net::UnixStream;
use std::process::{Child, Command, Stdio};
use std::thread;
use std::time::{Duration, Instant};

const WORKER: &str = "vpn_helper_worker_v1";
const MAX_PROFILE: usize = 8 * 1024 * 1024;
const POLL: Duration = Duration::from_millis(5);
const REAP: Duration = Duration::from_secs(1);

/// Check before initializing anything else in the executable.
pub fn is_worker() -> bool {
    std::env::args_os().skip(1).eq([WORKER])
}

fn local_pair() -> Result<(UnixStream, UnixStream), Denied> {
    let pair = UnixStream::pair().map_err(|_| Denied)?;
    pair::check_pair(&pair.0, KERNEL_PEER_CHECK(&pair.0).ok_or(Denied)?)?;
    Ok(pair)
}

/// Child entry point. The executable supplies a fixed, single-process runtime.
/// Only a local peer of the same ordinary account can use this channel.
pub fn serve_worker(mut runtime: impl Runtime) -> Result<(), Denied> {
    if !is_worker() {
        return Err(Denied);
    }
    let input = std::io::stdin()
        .as_fd()
        .try_clone_to_owned()
        .map_err(|_| Denied)?;
    let mut socket = UnixStream::from(input);
    let (own, _peer) = local_pair()?;
    pair::check_pair(&socket, KERNEL_PEER_CHECK(&own).ok_or(Denied)?)?;
    let mut running = false;
    let result = (|| loop {
        let mut header = [0; 5];
        socket.read_exact(&mut header).map_err(|_| Denied)?;
        let length = u32::from_be_bytes(header[1..].try_into().map_err(|_| Denied)?) as usize;
        match (header[0], running, length) {
            (1, false, 1..=MAX_PROFILE) | (3, true, 1..=MAX_PROFILE) => {
                let mut data = vec![0; length];
                socket.read_exact(&mut data).map_err(|_| Denied)?;
                if running {
                    runtime.apply_profile(&data)?;
                } else {
                    running = true;
                    runtime.start(&data)?;
                }
            }
            (2, true, 0) => {
                running = false;
                runtime.stop()?;
            }
            _ => return Err(Denied),
        }
        socket.write_all(&header[..1]).map_err(|_| Denied)?;
        if !running {
            return Ok(());
        }
    })();
    if running {
        let _ = runtime.stop();
    }
    result
}

struct Running {
    child: Child,
    socket: UnixStream,
    terminating: bool,
}

/// Re-executes only this application. No program, arguments or environment
/// are accepted from the command channel. Each operation has one deadline.
pub struct ProcessRuntime {
    timeout: Duration,
    running: Option<Running>,
}

impl ProcessRuntime {
    pub fn new(timeout: Duration) -> Result<Self, Denied> {
        if timeout.is_zero() || timeout > Duration::from_secs(30) || is_worker() {
            return Err(Denied);
        }
        Ok(Self {
            timeout,
            running: None,
        })
    }

    fn spawn(&mut self) -> Result<(), Denied> {
        let (socket, worker) = local_pair()?;
        socket.set_nonblocking(true).map_err(|_| Denied)?;
        let child = Command::new(std::env::current_exe().map_err(|_| Denied)?)
            .arg(WORKER)
            .env_clear()
            .current_dir("/")
            .stdin(Stdio::from(OwnedFd::from(worker)))
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .map_err(|_| Denied)?;
        self.running = Some(Running {
            child,
            socket,
            terminating: false,
        });
        Ok(())
    }

    // Only forget a process after the OS has returned its exit status.
    fn terminate(&mut self) -> Result<(), Denied> {
        let Some(run) = &mut self.running else {
            return Ok(());
        };
        run.terminating = true;
        let deadline = Instant::now() + REAP;
        if run.child.try_wait().map_err(|_| Denied)?.is_none() {
            let _ = run.child.kill();
            while run.child.try_wait().map_err(|_| Denied)?.is_none() {
                if Instant::now() >= deadline {
                    return Err(Denied);
                }
                thread::sleep(POLL);
            }
        }
        self.running = None;
        Ok(())
    }
}

fn exchange(
    run: &mut Running,
    opcode: u8,
    data: &[u8],
    deadline: Instant,
    lost: &mut dyn FnMut() -> bool,
) -> Result<(), Denied> {
    let check = |lost: &mut dyn FnMut() -> bool| {
        if lost() || Instant::now() >= deadline {
            Err(Denied)
        } else {
            Ok(())
        }
    };
    let mut header = [opcode; 5];
    header[1..].copy_from_slice(&(data.len() as u32).to_be_bytes());
    for mut bytes in [&header[..], data] {
        while !bytes.is_empty() {
            check(lost)?;
            match run.socket.write(bytes) {
                Ok(0) => return Err(Denied),
                Ok(n) => bytes = &bytes[n..],
                Err(e) if e.kind() == ErrorKind::WouldBlock => thread::sleep(POLL),
                Err(_) => return Err(Denied),
            }
        }
    }
    let mut ack = [0; 1];
    loop {
        check(lost)?;
        match run.socket.read(&mut ack) {
            Ok(1) if ack[0] == opcode => break,
            Err(e) if e.kind() == ErrorKind::WouldBlock => thread::sleep(POLL),
            _ => return Err(Denied),
        }
    }
    loop {
        check(lost)?;
        match (opcode, run.child.try_wait().map_err(|_| Denied)?) {
            (2, Some(exit)) if exit.success() => return Ok(()),
            (2, None) => thread::sleep(POLL),
            (_, None) => return Ok(()),
            _ => return Err(Denied),
        }
    }
}

impl Runtime for ProcessRuntime {
    fn start(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        self.invoke(Operation::Start(snapshot), &mut || false)
    }

    fn apply_profile(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        self.invoke(Operation::Apply(snapshot), &mut || false)
    }

    fn stop(&mut self) -> Result<(), Denied> {
        self.invoke(Operation::Stop, &mut || false)
    }

    fn alive(&mut self) -> bool {
        self.running
            .as_mut()
            .is_some_and(|run| matches!(run.child.try_wait(), Ok(None)))
    }

    fn invoke(&mut self, op: Operation<'_>, lost: &mut dyn FnMut() -> bool) -> Result<(), Denied> {
        let (opcode, data) = match op {
            Operation::Start(bytes) if self.running.is_none() => (1, bytes),
            Operation::Apply(bytes) if self.running.is_some() => (3, bytes),
            Operation::Stop if self.running.is_none() => return Ok(()),
            Operation::Stop => (2, &[][..]),
            _ => return Err(Denied),
        };
        if data.len() > MAX_PROFILE || (opcode != 2 && data.is_empty()) {
            return Err(Denied);
        }
        let deadline = Instant::now() + self.timeout;
        if opcode == 1 {
            if lost() {
                return Err(Denied);
            }
            self.spawn()?;
        }
        let run = self.running.as_mut().ok_or(Denied)?;
        if run.terminating {
            return if opcode == 2 {
                self.terminate()
            } else {
                Err(Denied)
            };
        }
        if opcode == 2 && run.child.try_wait().map_err(|_| Denied)?.is_some() {
            self.running = None;
            return Ok(());
        }
        let result = exchange(run, opcode, data, deadline, lost);
        if result.is_err() {
            self.terminate()?;
            // Owner loss calls for forced termination. Only verified cleanup
            // succeeds; an interrupted start or apply never gets a receipt.
            if opcode == 2 && lost() {
                return Ok(());
            }
        } else if opcode == 2 {
            self.running = None;
        }
        result
    }
}

impl Drop for ProcessRuntime {
    fn drop(&mut self) {
        let _ = self.terminate();
    }
}

#[cfg(test)]
#[path = "process_tests.rs"]
mod tests;
