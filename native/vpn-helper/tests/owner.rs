// SPDX-License-Identifier: AGPL-3.0-only
#![forbid(unsafe_code)]
#![cfg(unix)]

use std::io::{Read, Write};
use std::net::Shutdown;
use std::os::unix::net::UnixStream;
use std::sync::mpsc::{channel, Receiver, Sender};
use std::time::Duration;
use vpn_helper::{
    confirm_pair, CleanupFailed, Command, Denied, End, Receipt, Revision, Role, Runtime, Session,
    State, KERNEL_PEER_CHECK, PEER_UID_SUPPORTED,
};

const WAIT: Duration = Duration::from_secs(3);

fn profile() -> Result<Vec<u8>, Denied> {
    Ok(b"fixture:7".to_vec())
}

fn pin() -> Revision {
    Revision::parse("a898e1e3647bfb6896bc5513e2d504d3ec83c0b814022232998a16aacbce4d45").unwrap()
}

fn owner() -> Option<(u32, UnixStream, UnixStream)> {
    let (control, holder) = UnixStream::pair().unwrap();
    holder.set_read_timeout(Some(WAIT)).unwrap();
    let uid = KERNEL_PEER_CHECK(&control);
    assert_eq!(uid.is_some(), PEER_UID_SUPPORTED);
    uid.filter(|&u| u != 0 && !(cfg!(target_os = "linux") && u == 65534))
        .map(|u| (u, control, holder))
}

struct Worker {
    stops: Sender<()>,
    fail_first_stop: bool,
}

impl Runtime for Worker {
    fn start(&mut self, _: &[u8]) -> Result<(), Denied> {
        Ok(())
    }
    fn apply_profile(&mut self, _: &[u8]) -> Result<(), Denied> {
        panic!("cancelled operation reached runtime")
    }
    fn stop(&mut self) -> Result<(), Denied> {
        let _ = self.stops.send(());
        if std::mem::take(&mut self.fail_first_stop) {
            Err(Denied)
        } else {
            Ok(())
        }
    }
}

type Watched = Session<Worker, fn() -> Result<Vec<u8>, Denied>>;

fn watched(uid: u32, control: UnixStream, fail_first_stop: bool) -> (Watched, Receiver<()>) {
    let (stops, rx) = channel();
    let mut session: Watched = Session::new(
        uid,
        Role::Operator,
        pin(),
        profile,
        Worker {
            stops,
            fail_first_stop,
        },
    );
    session.watch_owner(control).unwrap();
    (session, rx)
}

fn perform<F: FnMut() -> Result<Vec<u8>, Denied>>(
    session: &mut Session<Worker, F>,
    uid: u32,
    cmd: Command,
) -> Result<Receipt, Denied> {
    let (a, b) = UnixStream::pair().unwrap();
    let attempt = session.issue_to(cmd, a)?;
    confirm_pair(b, uid, cmd)?;
    attempt.receive()
}

#[test]
fn owner_disconnect_stops_even_with_an_outstanding_confirmation() {
    let Some((uid, control, holder)) = owner() else {
        return;
    };
    let (mut session, rx) = watched(uid, control, false);
    perform(&mut session, uid, Command::Start(pin())).unwrap();
    let (a, b) = UnixStream::pair().unwrap();
    let attempt = session.issue_to(Command::ApplyProfile(pin()), a).unwrap();
    confirm_pair(b, uid, Command::ApplyProfile(pin())).unwrap();
    drop(holder);
    // No command pumping, status reads or explicit cleanup needed for detection.
    rx.recv_timeout(WAIT).unwrap();
    assert_eq!(attempt.receive(), Err(Denied));
    assert_eq!(session.finish(), Ok(End::OwnerLost));
    assert_eq!(session.state(), State::Closed);
    assert_eq!(perform(&mut session, uid, Command::Status), Err(Denied));
    drop(session);
    assert!(rx.try_recv().is_err());
}

#[test]
fn owner_loss_can_stop_while_the_profile_loader_is_running() {
    let Some((uid, control, holder)) = owner() else {
        return;
    };
    let (stops, rx) = channel();
    let mut loads = 0;
    let mut session = Session::new(
        uid,
        Role::Operator,
        pin(),
        || {
            loads += 1;
            if loads == 2 {
                holder.shutdown(Shutdown::Write).unwrap();
                rx.recv_timeout(WAIT).unwrap();
            }
            profile()
        },
        Worker {
            stops,
            fail_first_stop: false,
        },
    );
    session.watch_owner(control).unwrap();
    perform(&mut session, uid, Command::Start(pin())).unwrap();
    assert_eq!(
        perform(&mut session, uid, Command::ApplyProfile(pin())),
        Err(Denied)
    );
    assert_eq!(session.finish(), Ok(End::OwnerLost));
    drop(session);
    assert!(rx.try_recv().is_err());
}

#[test]
fn owner_channel_bytes_are_not_commands_and_failed_cleanup_is_reported_once() {
    let Some((uid, control, mut holder)) = owner() else {
        return;
    };
    let (mut session, rx) = watched(uid, control, true);
    perform(&mut session, uid, Command::Start(pin())).unwrap();
    holder.write_all(b"x").unwrap();
    rx.recv_timeout(WAIT).unwrap();
    assert_eq!(session.finish(), Err(CleanupFailed));
    assert_eq!(session.state(), State::StopRequired);
    assert_eq!(
        perform(&mut session, uid, Command::Start(pin())),
        Err(Denied)
    );
    assert!(rx.try_recv().is_err());
    assert_eq!(session.finish(), Ok(End::OwnerLost));
    rx.recv_timeout(WAIT).unwrap();
    assert_eq!(session.state(), State::Closed);
    drop(session);
    assert!(rx.try_recv().is_err());
}

#[test]
fn owner_remains_live_across_pair_eof_cancel_and_normal_stop() {
    let Some((uid, control, mut holder)) = owner() else {
        return;
    };
    let (mut session, rx) = watched(uid, control, false);
    perform(&mut session, uid, Command::Start(pin())).unwrap();
    let (a, b) = UnixStream::pair().unwrap();
    let attempt = session.issue_to(Command::ApplyProfile(pin()), a).unwrap();
    confirm_pair(b, uid, Command::ApplyProfile(pin())).unwrap();
    attempt.cancel();
    let (a, b) = UnixStream::pair().unwrap();
    let attempt = session.issue_to(Command::Status, a).unwrap();
    drop(b);
    assert_eq!(attempt.receive(), Err(Denied));
    assert_eq!(
        perform(&mut session, uid, Command::Status).unwrap().state,
        State::Running
    );
    assert!(rx.try_recv().is_err());
    assert_eq!(
        perform(&mut session, uid, Command::Stop).unwrap().state,
        State::Stopped
    );
    rx.recv_timeout(WAIT).unwrap();
    assert_eq!(session.finish(), Ok(End::Closed));
    assert_eq!(session.finish(), Ok(End::Closed));
    assert_eq!(holder.read(&mut [0]).unwrap(), 0);
    drop(session);
    assert!(rx.try_recv().is_err());
}

#[test]
fn owner_initialization_refuses_a_wrong_uid_or_a_closed_endpoint() {
    let Some((uid, control, _holder)) = owner() else {
        return;
    };
    let (stops, rx) = channel();
    let mut session = Session::new(
        uid ^ 1,
        Role::Operator,
        pin(),
        profile,
        Worker {
            stops,
            fail_first_stop: false,
        },
    );
    assert_eq!(session.watch_owner(control), Err(Denied));
    assert_eq!(session.state(), State::Closed);
    let (a, b) = UnixStream::pair().unwrap();
    drop(b);
    let (tx, rx2) = channel();
    let mut second = Session::new(
        uid,
        Role::Operator,
        pin(),
        profile,
        Worker {
            stops: tx,
            fail_first_stop: false,
        },
    );
    assert_eq!(second.watch_owner(a), Err(Denied));
    assert_eq!(second.state(), State::Closed);
    assert!(rx.try_recv().is_err() && rx2.try_recv().is_err());
}

#[test]
fn explicit_finish_reports_stop_failure_and_drop_retries_without_a_live_monitor() {
    let Some((uid, control, mut holder)) = owner() else {
        return;
    };
    let (mut session, rx) = watched(uid, control, true);
    perform(&mut session, uid, Command::Start(pin())).unwrap();
    assert_eq!(session.finish(), Err(CleanupFailed));
    assert_eq!(session.state(), State::StopRequired);
    assert_eq!(holder.read(&mut [0]).unwrap(), 0);
    rx.recv_timeout(WAIT).unwrap();
    drop(session);
    rx.recv_timeout(WAIT).unwrap();
    assert!(rx.try_recv().is_err());
}

#[test]
fn owner_disconnect_after_normal_stop_does_not_stop_twice() {
    let Some((uid, control, holder)) = owner() else {
        return;
    };
    let (mut session, rx) = watched(uid, control, false);
    perform(&mut session, uid, Command::Start(pin())).unwrap();
    perform(&mut session, uid, Command::Stop).unwrap();
    rx.recv_timeout(WAIT).unwrap();
    drop(holder);
    assert_eq!(session.finish(), Ok(End::OwnerLost));
    drop(session);
    assert!(rx.try_recv().is_err());
}
