// SPDX-License-Identifier: AGPL-3.0-only
//! Supervised process runtime for a cooperating, trusted, unprivileged executable.
#![forbid(unsafe_code)]

use crate::{pair, preflight::Build, Denied, Operation, Runtime, KERNEL_PEER_CHECK};
use std::io::{ErrorKind, Read, Write};
use std::net::Shutdown;
use std::os::fd::{AsFd, OwnedFd};
use std::os::unix::net::UnixStream;
use std::path::PathBuf;
use std::process::{Child, Command, ExitStatus, Stdio};
use std::sync::mpsc;
use std::thread;
use std::time::{Duration, Instant};

const SUPERVISOR: &str = "vpn_helper_supervisor_v1";
// Reserved supervisor exit after confirmed group cleanup of a failed worker.
const CLEAN_FAILURE: i32 = 76;
const WORKER: &str = "vpn_helper_worker_v1";
pub(super) const MAX_PROFILE: usize = 8 * 1024 * 1024;
const POLL: Duration = Duration::from_millis(5);
const REAP: Duration = Duration::from_secs(1);

// A fixed role binds the staged build across both re-execs. No digest,
// executable path or build selector is accepted from the command socket.
impl Build {
    fn supervisor(self) -> &'static str {
        match self {
            Self::Standard => "vpn_helper_preflight_supervisor_v1",
            Self::Compatible => "vpn_helper_compatible_supervisor_v1",
        }
    }

    fn worker(self) -> &'static str {
        match self {
            Self::Standard => "vpn_helper_preflight_worker_v1",
            Self::Compatible => "vpn_helper_compatible_worker_v1",
        }
    }
}

/// Check before initializing anything else in the executable.
pub fn is_worker() -> bool {
    std::env::args_os().skip(1).eq([SUPERVISOR]) || std::env::args_os().skip(1).eq([WORKER])
}

fn is_supervisor() -> bool {
    std::env::args_os().skip(1).eq([SUPERVISOR])
        || preflight_build()
            .is_some_and(|build| std::env::args_os().skip(1).eq([build.supervisor()]))
}

pub fn is_preflight() -> bool {
    preflight_build().is_some()
}

pub(crate) fn preflight_build() -> Option<Build> {
    let mut args = std::env::args_os().skip(1);
    let role = args.next()?;
    if args.next().is_some() {
        return None;
    }
    [Build::Standard, Build::Compatible]
        .into_iter()
        .find(|build| role == build.worker() || role == build.supervisor())
}

fn local_pair() -> Result<(UnixStream, UnixStream), Denied> {
    let pair = UnixStream::pair().map_err(|_| Denied)?;
    pair::check_pair(&pair.0, KERNEL_PEER_CHECK(&pair.0).ok_or(Denied)?)?;
    Ok(pair)
}

fn read_operation(socket: &mut UnixStream) -> Result<(u8, Vec<u8>), Denied> {
    let mut header = [0; 5];
    socket.read_exact(&mut header).map_err(|_| Denied)?;
    let length = u32::from_be_bytes(header[1..].try_into().map_err(|_| Denied)?) as usize;
    if !matches!((header[0], length), (1 | 3, 1..=MAX_PROFILE) | (2, 0)) {
        return Err(Denied);
    }
    let mut data = vec![0; length];
    socket.read_exact(&mut data).map_err(|_| Denied)?;
    Ok((header[0], data))
}

// A separate lifetime channel stays outside the worker group. EOF allows
// the worker to stop cooperatively. A byte requests immediate cancellation.
fn supervise(input: UnixStream, uid: u32) -> Result<(), Denied> {
    let output = std::io::stdout()
        .as_fd()
        .try_clone_to_owned()
        .map_err(|_| Denied)?;
    let mut control = UnixStream::from(output);
    pair::check_pair(&control, uid)?;
    control.set_nonblocking(true).map_err(|_| Denied)?;
    let mut command = Command::new(std::env::current_exe().map_err(|_| Denied)?);
    // A preflight supervisor inherits the controller's fresh private directory.
    // The command socket cannot select this mode or a working directory.
    if let Some(build) = preflight_build() {
        command.arg(build.worker());
    } else {
        command.arg(WORKER).current_dir("/");
    }
    command
        .env_clear()
        .stdin(Stdio::from(OwnedFd::from(input)))
        .stdout(Stdio::null())
        .stderr(Stdio::inherit());
    let mut deadline = None;
    let exit = vpn_helper_peer::group::supervise(&mut command, || match control.read(&mut [0]) {
        Err(err) if err.kind() == ErrorKind::WouldBlock => false,
        Ok(1) => true,
        _ => Instant::now() >= *deadline.get_or_insert_with(|| Instant::now() + REAP),
    })
    .map_err(|_| Denied)?;
    // Worker failure and failure to contain the group are different outcomes.
    if !exit.success() {
        std::process::exit(CLEAN_FAILURE);
    }
    Ok(())
}

/// Child entry point. The executable supplies a fixed, trusted runtime.
/// Only a local peer of the same ordinary account can use this channel.
pub fn serve_worker(runtime: impl Runtime) -> Result<(), Denied> {
    if !is_worker() {
        return Err(Denied);
    }
    serve(runtime)
}

pub(crate) fn serve(mut runtime: impl Runtime) -> Result<(), Denied> {
    let input = std::io::stdin()
        .as_fd()
        .try_clone_to_owned()
        .map_err(|_| Denied)?;
    let mut socket = UnixStream::from(input);
    let (own, _peer) = local_pair()?;
    let uid = KERNEL_PEER_CHECK(&own).ok_or(Denied)?;
    pair::check_pair(&socket, uid)?;
    if is_supervisor() {
        return supervise(socket, uid);
    }
    // The sole reader must keep watching for EOF even while the runtime is
    // blocked. A correct parent waits for each acknowledgment before writing
    // the next command. Never let a full queue block this monitor.
    let mut reader = socket.try_clone().map_err(|_| Denied)?;
    let (send, commands) = mpsc::sync_channel(1);
    let (finished, cleanup) = mpsc::channel();
    let monitor = thread::Builder::new()
        .spawn(move || {
            while let Ok(frame) = read_operation(&mut reader) {
                if send.try_send(frame).is_err() {
                    break;
                }
            }
            drop(send);
            // Give the worker a bounded chance to clean up. Only this process
            // exits on timeout; no PID is looked up or signalled.
            if cleanup.recv_timeout(REAP).is_err() {
                std::process::exit(1);
            }
        })
        .map_err(|_| Denied)?;
    let mut running = false;
    let result = (|| loop {
        let (opcode, data) = commands.recv().map_err(|_| Denied)?;
        match (opcode, running) {
            (1, false) => {
                running = true;
                runtime.start(&data)?;
            }
            (3, true) => runtime.apply_profile(&data)?,
            (2, true) => {
                running = false;
                runtime.stop()?;
            }
            _ => return Err(Denied),
        }
        socket.write_all(&[opcode]).map_err(|_| Denied)?;
        if !running {
            return Ok(());
        }
    })();
    if running {
        let _ = runtime.stop();
    }
    // Normal Stop requires a successful child exit while the parent still
    // holds its socket open. Wake the reader only after completing cleanup.
    let _ = finished.send(());
    let _ = socket.shutdown(Shutdown::Read);
    monitor.join().map_err(|_| Denied)?;
    result
}

struct Running {
    child: Child,
    socket: UnixStream,
    control: UnixStream,
    terminating: bool,
}

impl Running {
    fn try_wait(&mut self) -> Result<Option<ExitStatus>, Denied> {
        let exit = self.child.try_wait().map_err(|_| Denied)?;
        if exit.is_some_and(|status| !matches!(status.code(), Some(0 | CLEAN_FAILURE))) {
            return Err(Denied);
        }
        Ok(exit)
    }
}

/// Re-executes only this application. No program, arguments or environment
/// are accepted from the command channel. Each operation has one deadline.
pub struct ProcessRuntime {
    timeout: Duration,
    running: Option<Running>,
    pub(crate) preflight: Option<(PathBuf, Build)>,
    #[cfg(test)]
    witness: Option<OwnedFd>,
}

impl ProcessRuntime {
    pub fn new(timeout: Duration) -> Result<Self, Denied> {
        if timeout.is_zero() || timeout > Duration::from_secs(30) || is_worker() || is_preflight() {
            return Err(Denied);
        }
        Ok(Self {
            timeout,
            running: None,
            preflight: None,
            #[cfg(test)]
            witness: None,
        })
    }

    fn spawn(&mut self) -> Result<(), Denied> {
        let (socket, worker) = local_pair()?;
        socket.set_nonblocking(true).map_err(|_| Denied)?;
        let (control, supervisor) = local_pair()?;
        control.set_nonblocking(true).map_err(|_| Denied)?;
        let stderr = Stdio::null();
        #[cfg(test)]
        let stderr = self.witness.take().map(Stdio::from).unwrap_or(stderr);
        let mut command = Command::new(std::env::current_exe().map_err(|_| Denied)?);
        if let Some((directory, build)) = &self.preflight {
            command.arg(build.supervisor()).current_dir(directory);
        } else {
            command.arg(SUPERVISOR).current_dir("/");
        }
        let child = command
            .env_clear()
            .stdin(Stdio::from(OwnedFd::from(worker)))
            .stdout(Stdio::from(OwnedFd::from(supervisor)))
            .stderr(stderr)
            .spawn()
            .map_err(|_| Denied)?;
        self.running = Some(Running {
            child,
            socket,
            control,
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
        if run.try_wait()?.is_none() {
            // Never kill the supervisor. It must finish containing the group.
            let _ = run.control.write_all(&[1]);
            let _ = run.control.shutdown(Shutdown::Write);
            let _ = run.socket.shutdown(Shutdown::Both);
            while run.try_wait()?.is_none() {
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
        match (opcode, run.try_wait()?) {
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
        let Some(run) = &mut self.running else {
            return false;
        };
        // A later stop may collect the confirmed cleanup, but a worker
        // that died between health check and Stop never acknowledged it.
        run.terminating |= !matches!(run.try_wait(), Ok(None));
        !run.terminating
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
