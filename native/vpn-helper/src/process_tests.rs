// SPDX-License-Identifier: AGPL-3.0-only
#![forbid(unsafe_code)]

use super::*;
use crate::{confirm_pair, Command as Action, End, Revision, Role, Session, State};

struct Fixture(Vec<u8>);

// Tree fixtures pass a separate witness socket on stderr.
// Signal entry into the actual child callback before the test kills its parent.
fn witness(marker: u8, block: bool) {
    std::io::stderr().write_all(&[marker]).unwrap();
    if block {
        thread::sleep(Duration::from_secs(10));
    }
}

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
        if snapshot.starts_with(b"lost-") || snapshot.starts_with(b"tree-") {
            spawn_descendant("isolated_descendant_v1");
            if snapshot == b"tree-crash" {
                std::process::exit(19);
            }
        }
        if snapshot == b"lost-start" {
            witness(b'S', true);
        }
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
        if snapshot == b"lost-apply" {
            witness(b'A', true);
        }
        simulate(snapshot, b"hang-apply", b"exit-apply");
        if self.0 == snapshot {
            Ok(())
        } else {
            Err(Denied)
        }
    }

    fn stop(&mut self) -> Result<(), Denied> {
        if self.0 == b"lost-stop" {
            witness(b'T', true);
        } else if self.0 == b"lost-idle" {
            witness(b'C', false);
        }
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
fn vpn_helper_supervisor_v1() {
    vpn_helper_worker_v1();
}

#[test]
fn vpn_helper_worker_v1() {
    if is_worker() && serve_worker(Fixture(Vec::new())).is_err() {
        std::process::exit(1);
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

// Each generation inherits the witness but gets a fresh stdin handshake.
// Never rely on a sleep to guess whether the leaf process started.
fn spawn_descendant(name: &str) {
    let (mut probe, endpoint) = local_pair().unwrap();
    probe
        .set_read_timeout(Some(Duration::from_secs(3)))
        .unwrap();
    let mut child = Command::new(std::env::current_exe().unwrap())
        .arg(name)
        .env_clear()
        .current_dir("/")
        .stdin(Stdio::from(OwnedFd::from(endpoint)))
        .stdout(Stdio::null())
        .stderr(Stdio::inherit())
        .spawn()
        .unwrap();
    thread::spawn(move || child.wait().unwrap());
    let mut ready = [0];
    probe.read_exact(&mut ready).unwrap();
    assert_eq!(ready, [1]);
}

fn signal_ready(marker: u8) {
    let mut parent = UnixStream::from(std::io::stdin().as_fd().try_clone_to_owned().unwrap());
    witness(marker, false);
    parent.write_all(&[1]).unwrap();
    thread::sleep(Duration::from_secs(12));
}

#[test]
fn isolated_leaf_v1() {
    if std::env::args_os().skip(1).eq(["isolated_leaf_v1"]) {
        signal_ready(b'L');
    }
}

#[test]
fn isolated_descendant_v1() {
    if std::env::args_os().skip(1).eq(["isolated_descendant_v1"]) {
        spawn_descendant("isolated_leaf_v1");
        signal_ready(b'D');
    }
}

#[test]
fn process_missing_supervisor_confirmation_denies_cleanup_even_on_retry() {
    if !ordinary_user() {
        return;
    }
    // A missing control endpoint must fail before any worker is launched.
    let (socket, worker) = local_pair().unwrap();
    let (control, _peer) = local_pair().unwrap();
    let mut child = Command::new(std::env::current_exe().unwrap())
        .arg(SUPERVISOR)
        .env_clear()
        .current_dir("/")
        .stdin(Stdio::from(OwnedFd::from(worker)))
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .spawn()
        .unwrap();
    assert!(!child.wait().unwrap().success());
    let mut runtime = ProcessRuntime::new(Duration::from_secs(2)).unwrap();
    runtime.running = Some(Running {
        child,
        socket,
        control,
        terminating: false,
    });
    assert!(!runtime.alive());
    assert_eq!(runtime.stop(), Err(Denied));
    assert_eq!(runtime.stop(), Err(Denied));
    assert!(runtime.running.is_some());
}

#[test]
fn process_tree_cleanup_is_scoped_to_one_worker() {
    if !ordinary_user() {
        return;
    }
    // Time for a busy machine, and less than the twelve seconds after which the descendants end by themselves.
    let patience = Duration::from_secs(8);
    let mut sibling = ProcessRuntime::new(patience).unwrap();
    sibling.start(b"unrelated").unwrap();
    for mode in ["stop", "owner", "drop", "crash"] {
        let (mut probe, endpoint) = local_pair().unwrap();
        probe
            .set_read_timeout(Some(Duration::from_secs(3)))
            .unwrap();
        let mut runtime = ProcessRuntime::new(patience).unwrap();
        runtime.witness = Some(endpoint.into());
        if mode == "crash" {
            assert_eq!(runtime.start(b"tree-crash"), Err(Denied));
            assert!(runtime.running.is_none());
        } else {
            runtime.start(b"tree-normal").unwrap();
            match mode {
                "stop" => runtime.stop().unwrap(),
                "owner" => runtime.invoke(Operation::Stop, &mut || true).unwrap(),
                "drop" => drop(runtime),
                _ => unreachable!(),
            }
        }
        let mut markers = [0; 2];
        probe.read_exact(&mut markers).unwrap();
        assert_eq!(&markers, b"LD");
        assert_eq!(probe.read(&mut markers).unwrap(), 0, "{mode}");
        sibling.apply_profile(b"unrelated").unwrap();
    }
    sibling.stop().unwrap();
}

// Run in an intermediate copy of this test binary. The test owns its Child
// handle. The worker inherits a separate witness endpoint so the test can
// observe the grandchild's exit without looking up or signalling its PID.
#[test]
fn isolated_holder_v1() {
    if !std::env::args_os().skip(1).eq(["isolated_holder_v1"]) {
        return;
    }
    let mut observer = UnixStream::from(std::io::stdin().as_fd().try_clone_to_owned().unwrap());
    let (socket, _peer) = local_pair().unwrap();
    pair::check_pair(&observer, KERNEL_PEER_CHECK(&socket).unwrap()).unwrap();
    let mut phase = [0];
    observer.read_exact(&mut phase).unwrap();
    let profile = match phase[0] {
        b'I' => "lost-idle",
        b'S' => "lost-start",
        b'A' => "lost-apply",
        b'T' => "lost-stop",
        _ => panic!("unknown test phase"),
    };
    let mut runtime = ProcessRuntime::new(Duration::from_secs(12)).unwrap();
    runtime.witness = Some(OwnedFd::from(observer.try_clone().unwrap()));
    runtime.start(profile.as_bytes()).unwrap();
    match phase[0] {
        b'I' => {
            observer.write_all(b"I").unwrap();
            thread::sleep(Duration::from_secs(10));
        }
        b'A' => runtime.apply_profile(profile.as_bytes()).unwrap(),
        b'T' => runtime.stop().unwrap(),
        _ => panic!("hung start returned"),
    }
}

#[test]
fn process_worker_exits_when_its_actual_parent_dies() {
    if !ordinary_user() {
        return;
    }
    for phase in *b"ISAT" {
        let (mut probe, endpoint) = local_pair().unwrap();
        probe
            .set_read_timeout(Some(Duration::from_secs(4)))
            .unwrap();
        let mut holder = Command::new(std::env::current_exe().unwrap())
            .arg("isolated_holder_v1")
            .env_clear()
            .current_dir("/")
            .stdin(Stdio::from(OwnedFd::from(endpoint)))
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .unwrap();
        let mut marker = [0; 3];
        let ready = probe
            .write_all(&[phase])
            .and_then(|_| probe.read_exact(&mut marker));
        // Kill only the intermediate process we created, even on a failed handshake.
        let killed = holder.kill();
        let exit = holder.wait().unwrap();
        killed.unwrap();
        assert!(!exit.success());
        ready.unwrap();
        assert_eq!(marker, [b'L', b'D', phase]);
        let mut marker = [0];
        if phase == b'I' {
            // A responsive worker must actually invoke cleanup before exiting.
            probe.read_exact(&mut marker).unwrap();
            assert_eq!(marker, [b'C']);
        }
        // EOF requires the supervisor, worker and both descendants to exit.
        // Its hung callbacks take ten seconds; the four-second read cannot
        // succeed on natural return if parent-loss detection stops working.
        assert_eq!(probe.read(&mut marker).unwrap(), 0, "phase {phase}");
    }
}
