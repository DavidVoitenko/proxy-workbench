// SPDX-License-Identifier: AGPL-3.0-only
//! Unix process supervision for a dedicated, freshly executed supervisor.
//! The caller supplies no PID. Only this process may wait for its child.

use std::io;
use std::process::{Command, ExitStatus};

/// Run a worker in its own group in a new session. Poll `cancelled` until
/// cancellation or worker exit. Signal the whole group before reaping.
/// Call once in a dedicated supervisor with no other child reaper.
pub fn supervise(command: &mut Command, cancelled: impl FnMut() -> bool) -> io::Result<ExitStatus> {
    #[cfg(any(target_os = "linux", target_os = "macos"))]
    if super::SUPPORTED {
        return platform::supervise(command, cancelled);
    }
    let _ = (command, cancelled);
    Err(io::ErrorKind::Unsupported.into())
}

#[cfg(any(target_os = "linux", target_os = "macos"))]
mod platform {
    use super::*;
    use std::os::raw::c_int;
    use std::os::unix::process::CommandExt;
    use std::time::Duration;

    const POLL: Duration = Duration::from_millis(5);
    const P_PID: c_int = 1;
    const WNOHANG: c_int = 1;
    const WEXITED: c_int = 4;
    const SIGKILL: c_int = 9;
    const ESRCH: c_int = 3;
    #[cfg(target_os = "macos")]
    const WNOWAIT: c_int = 0x20;
    #[cfg(target_os = "linux")]
    const WNOWAIT: c_int = 0x01000000;
    #[cfg(target_os = "macos")]
    const SIGCHLD: c_int = 20;
    #[cfg(target_os = "linux")]
    const SIGCHLD: c_int = 17;

    // siginfo_t begins with si_signo on Darwin and Linux. Reserve 128
    // aligned bytes for the entire result, including the unused fields.
    #[repr(C, align(8))]
    struct Info {
        signo: c_int,
        rest: [u8; 124],
    }

    unsafe extern "C" {
        fn setsid() -> c_int;
        fn signal(sig: c_int, handler: usize) -> usize;
        fn waitid(kind: c_int, id: u32, info: *mut Info, options: c_int) -> c_int;
        fn kill(pid: c_int, sig: c_int) -> c_int;
        #[cfg(target_os = "macos")]
        fn proc_listpgrppids(group: c_int, buffer: *mut c_int, size: c_int) -> c_int;
    }

    fn exited(id: u32) -> io::Result<bool> {
        loop {
            let mut info = Info {
                signo: 0,
                rest: [0; 124],
            };
            // SAFETY: the aligned output buffer lives through the call and
            // covers siginfo_t on both supported kernels. No pointer escapes.
            if unsafe { waitid(P_PID, id, &mut info, WNOHANG | WEXITED | WNOWAIT) } == 0 {
                return Ok(info.signo != 0);
            }
            let err = io::Error::last_os_error();
            if err.kind() != io::ErrorKind::Interrupted {
                return Err(err);
            }
        }
    }

    fn stop_group(group: i32) -> io::Result<()> {
        // SAFETY: kill takes integer arguments. Only the private group of
        // this supervisor's still-unreaped child is addressed.
        if unsafe { kill(-group, SIGKILL) } == 0 {
            return Ok(());
        }
        let err = io::Error::last_os_error();
        if err.raw_os_error() == Some(ESRCH) {
            return Ok(());
        }
        #[cfg(target_os = "macos")]
        if err.kind() == io::ErrorKind::PermissionDenied
            && lone_exited_leader(group, Duration::from_millis(250))?
        {
            return Ok(());
        }
        Err(err)
    }

    // On Darwin a worker exiting on socket EOF can become unsignallable
    // before waitid reports its exit. Keep the leader unreaped and allow
    // that transition within the controller's one-second cleanup budget.
    #[cfg(target_os = "macos")]
    fn lone_exited_leader(group: i32, budget: Duration) -> io::Result<bool> {
        let start = std::time::Instant::now();
        while !exited(group as u32)? {
            let remaining = budget.saturating_sub(start.elapsed());
            if remaining.is_zero() {
                return Ok(false);
            }
            std::thread::sleep(POLL.min(remaining));
        }
        let mut ids = [0; 4];
        let bytes = std::mem::size_of_val(&ids) as c_int;
        // SAFETY: libproc writes at most `bytes` to this aligned pid_t
        // array, retains no pointer and returns the number of PIDs.
        let count = unsafe { proc_listpgrppids(group, ids.as_mut_ptr(), bytes) };
        Ok(count == 1 && ids[0] == group)
    }

    #[cfg(target_os = "macos")]
    #[test]
    fn macos_cleanup_requires_a_waitable_lone_leader_before_reaping() {
        // Keep a private group leader alive until EOF. No signal is needed.
        let mut child = Command::new("/bin/cat")
            .env_clear()
            .process_group(0)
            .stdin(std::process::Stdio::piped())
            .stdout(std::process::Stdio::null())
            .spawn()
            .unwrap();
        let group = i32::try_from(child.id()).unwrap();
        let live = lone_exited_leader(group, POLL);
        drop(child.stdin.take());
        let exiting = lone_exited_leader(group, Duration::from_secs(1));
        assert!(child.wait().unwrap().success());
        assert!(!live.unwrap());
        assert!(exiting.unwrap());
    }

    pub(super) fn supervise(
        command: &mut Command,
        mut cancelled: impl FnMut() -> bool,
    ) -> io::Result<ExitStatus> {
        // SAFETY: setsid takes no arguments. SIG_DFL (0) restores waitable
        // children even if the application inherited SIG_IGN for SIGCHLD.
        if unsafe { setsid() } < 0 || unsafe { signal(SIGCHLD, 0) } == usize::MAX {
            return Err(io::Error::last_os_error());
        }
        let mut child = command.process_group(0).spawn()?;
        let id = child.id();
        while !exited(id)? && !cancelled() {
            std::thread::sleep(POLL);
        }
        // No outsiders can join this session. WNOWAIT keeps the group
        // leader's ID reserved even after exit. Never signal after wait().
        let group = i32::try_from(id).map_err(|_| io::ErrorKind::InvalidData)?;
        if group <= 1 {
            return Err(io::ErrorKind::InvalidData.into());
        }
        stop_group(group)?;
        child.wait()
    }
}
