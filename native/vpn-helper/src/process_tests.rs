// SPDX-License-Identifier: MIT
#![forbid(unsafe_code)]

use super::*;
use crate::{confirm_pair, Command as Action, End, Revision, Role, Session, State};

struct Fixture(Vec<u8>);

fn simulate(mode: &[u8], hang: &[u8], exit: &[u8]) {
    if mode == hang {
        // Long enough to miss the deadline, finite if the supervisor regresses.
        thread::sleep(Duration::from_secs(15));
    }
    if mode == exit {
        std::process::exit(19);
    }
}

impl Runtime for Fixture {
    fn start(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        simulate(snapshot, b"hang-start", b"exit-start");
        self.0 = snapshot.to_vec();
        if snapshot == b"exit-idle" {
            thread::spawn(|| {
                thread::sleep(Duration::from_millis(300));
                std::process::exit(20);
            });
        }
        Ok(())
    }

    fn apply_profile(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        simulate(snapshot, b"hang-apply", b"exit-apply");
        if self.0 == snapshot {
            Ok(())
        } else {
            Err(Denied)
        }
    }

    fn stop(&mut self) -> Result<(), Denied> {
        simulate(&self.0, b"hang-stop", b"exit-stop");
        Ok(())
    }
}

fn ordinary_user() -> bool {
    let (a, _b) = UnixStream::pair().unwrap();
    let uid = KERNEL_PEER_CHECK(&a);
    assert_eq!(uid.is_some(), crate::PEER_UID_SUPPORTED);
    uid.is_some_and(|id| id != 0 && !(cfg!(target_os = "linux") && id == 65534))
}

// The fixed worker argument selects just this test in the re-executed test
// binary. Normal test discovery never reads stdin or enters the worker.
#[test]
fn vpn_helper_worker_v1() {
    if is_worker() {
        serve_worker(Fixture(Vec::new())).unwrap();
    }
}

#[test]
fn process_rejects_unbounded_deadlines_and_invalid_calls() {
    assert!(ProcessRuntime::new(Duration::ZERO).is_err());
    assert!(ProcessRuntime::new(Duration::from_secs(31)).is_err());
    let mut runtime = ProcessRuntime::new(Duration::from_secs(1)).unwrap();
    assert_eq!(runtime.start(b""), Err(Denied));
    assert_eq!(runtime.start(&vec![0; MAX_PROFILE + 1]), Err(Denied));
    assert_eq!(runtime.apply_profile(b"normal"), Err(Denied));
    assert!(runtime.running.is_none());
}

#[test]
fn process_reaps_after_each_hung_or_exited_operation() {
    if !ordinary_user() {
        return;
    }
    for mode in [
        "hang-start",
        "hang-apply",
        "hang-stop",
        "exit-start",
        "exit-apply",
        "exit-stop",
    ] {
        let timeout = Duration::from_millis(600);
        let mut runtime = ProcessRuntime::new(timeout).unwrap();
        let data = mode.as_bytes();
        let before = Instant::now();
        let result = if mode.ends_with("start") {
            runtime.start(data)
        } else {
            runtime.start(data).unwrap();
            assert!(runtime.alive());
            if mode.ends_with("apply") {
                runtime.apply_profile(data)
            } else {
                runtime.stop()
            }
        };
        assert_eq!(result, Err(Denied), "{mode}");
        assert!(runtime.running.is_none(), "unreaped {mode}");
        if mode.starts_with("hang") {
            assert!(before.elapsed() >= timeout);
        }
        assert!(before.elapsed() < Duration::from_secs(4));
        runtime.stop().unwrap();
    }
}

#[test]
fn process_child_exit_during_idle_closes_watched_session() {
    if !ordinary_user() {
        return;
    }
    let (control, _owner) = local_pair().unwrap();
    let uid = KERNEL_PEER_CHECK(&control).unwrap();
    let pin = Revision::parse("6898f11080da2008542549178ae83c02f052f6990ec64df81e5cb97524ca72d1")
        .unwrap();
    let runtime = ProcessRuntime::new(Duration::from_secs(2)).unwrap();
    let mut session = Session::new(
        uid,
        Role::Operator,
        pin,
        || Ok(b"exit-idle".to_vec()),
        runtime,
    );
    session.watch_owner(control).unwrap();
    let (a, b) = UnixStream::pair().unwrap();
    let start = Action::Start(pin);
    let attempt = session.issue_to(start, a).unwrap();
    confirm_pair(b, uid, start).unwrap();
    assert_eq!(attempt.receive().unwrap().state, State::Running);
    let deadline = Instant::now() + Duration::from_secs(3);
    while session.state() == State::Running && Instant::now() < deadline {
        thread::sleep(Duration::from_millis(10));
    }
    assert_eq!(session.state(), State::Closed);
    assert_eq!(session.finish(), Ok(End::Closed));
}

#[test]
fn process_owner_loss_interrupts_start_apply_and_stop_before_deadline() {
    for (mode, digest) in [
        (
            "hang-start",
            "e6308344bde162abef61e59de60c09e14b8921d83ab8795a5a6a589db6aba012",
        ),
        (
            "hang-apply",
            "00462b0547c7d1642f8025a6032233a97f4a2786b094adb906fa9cdfaa8c9134",
        ),
        (
            "hang-stop",
            "54a1896131aa4db5dedb8f51aaef31287e771119f4fb0bec7fab4756a5725b88",
        ),
    ] {
        if !ordinary_user() {
            return;
        }
        let (control, holder) = local_pair().unwrap();
        let uid = KERNEL_PEER_CHECK(&control).unwrap();
        let pin = Revision::parse(digest).unwrap();
        let runtime = ProcessRuntime::new(Duration::from_secs(8)).unwrap();
        let mut session = Session::new(
            uid,
            Role::Operator,
            pin,
            || Ok(mode.as_bytes().to_vec()),
            runtime,
        );
        session.watch_owner(control).unwrap();
        if mode != "hang-start" {
            let (a, b) = UnixStream::pair().unwrap();
            let start = Action::Start(pin);
            let attempt = session.issue_to(start, a).unwrap();
            confirm_pair(b, uid, start).unwrap();
            attempt.receive().unwrap();
        }
        let action = match mode {
            "hang-start" => Action::Start(pin),
            "hang-apply" => Action::ApplyProfile(pin),
            _ => Action::Stop,
        };
        let (a, b) = UnixStream::pair().unwrap();
        let attempt = session.issue_to(action, a).unwrap();
        confirm_pair(b, uid, action).unwrap();
        let before = Instant::now();
        let disconnect = thread::spawn(move || {
            thread::sleep(Duration::from_millis(200));
            drop(holder);
        });
        assert_eq!(attempt.receive(), Err(Denied));
        disconnect.join().unwrap();
        assert_eq!(session.finish(), Ok(End::OwnerLost));
        assert_eq!(session.state(), State::Closed);
        assert!(before.elapsed() < Duration::from_secs(3), "{mode}");
    }
}
