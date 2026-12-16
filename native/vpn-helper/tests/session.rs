// SPDX-License-Identifier: MIT
#![forbid(unsafe_code)]
#![cfg(unix)]

use std::cell::{Cell, RefCell};
use std::os::unix::net::UnixStream;
use std::rc::Rc;
use vpn_helper::{
    confirm_pair, Command, Denied, Receipt, Revision, Role, Runtime, Session, State,
    KERNEL_PEER_CHECK, PEER_UID_SUPPORTED,
};

const SNAPSHOT: &[u8] = b"fixture:7";

fn pin() -> Revision {
    Revision::parse("a898e1e3647bfb6896bc5513e2d504d3ec83c0b814022232998a16aacbce4d45").unwrap()
}

fn user() -> Option<u32> {
    let (a, _b) = UnixStream::pair().unwrap();
    let uid = KERNEL_PEER_CHECK(&a);
    assert_eq!(uid.is_some(), PEER_UID_SUPPORTED);
    uid.filter(|&u| u != 0 && !(cfg!(target_os = "linux") && u == 65534))
}

#[derive(Default)]
struct Fixture {
    calls: RefCell<Vec<&'static str>>,
    fail_start: Cell<bool>,
    fail_apply: Cell<bool>,
    fail_stop: Cell<bool>,
}

struct Local(Rc<Fixture>);

impl Runtime for Local {
    fn start(&mut self, data: &[u8]) -> Result<(), Denied> {
        assert_eq!(data, SNAPSHOT);
        self.0.calls.borrow_mut().push("start");
        if self.0.fail_start.get() {
            Err(Denied)
        } else {
            Ok(())
        }
    }
    fn apply_profile(&mut self, data: &[u8]) -> Result<(), Denied> {
        assert_eq!(data, SNAPSHOT);
        self.0.calls.borrow_mut().push("apply");
        if self.0.fail_apply.get() {
            Err(Denied)
        } else {
            Ok(())
        }
    }
    fn stop(&mut self) -> Result<(), Denied> {
        self.0.calls.borrow_mut().push("stop");
        if self.0.fail_stop.get() {
            Err(Denied)
        } else {
            Ok(())
        }
    }
}

fn load() -> Result<Vec<u8>, Denied> {
    Ok(SNAPSHOT.to_vec())
}

fn send<F: FnMut() -> Result<Vec<u8>, Denied>>(
    session: &mut Session<Local, F>,
    uid: u32,
    cmd: Command,
) -> Result<Receipt, Denied> {
    let (owner, client) = UnixStream::pair().unwrap();
    let attempt = session.issue_to(cmd, owner)?;
    let submitted = confirm_pair(client, uid, cmd)?;
    let receipt = attempt.receive()?;
    assert_eq!(submitted, receipt.id);
    Ok(receipt)
}

#[test]
fn session_uses_real_pair_and_only_permitted_transitions() {
    let Some(uid) = user() else { return };
    let fixture = Rc::new(Fixture::default());
    let mut session = Session::new(uid, Role::Operator, pin(), load, Local(fixture.clone()));
    assert_eq!(send(&mut session, uid, Command::Stop), Err(Denied));
    assert_eq!(
        send(&mut session, uid, Command::ApplyProfile(pin())),
        Err(Denied)
    );
    assert_eq!(
        send(&mut session, uid, Command::Start(pin()))
            .unwrap()
            .state,
        State::Running
    );
    assert_eq!(send(&mut session, uid, Command::Start(pin())), Err(Denied));
    assert_eq!(
        send(&mut session, uid, Command::Status).unwrap().state,
        State::Running
    );
    assert_eq!(
        send(&mut session, uid, Command::ApplyProfile(pin()))
            .unwrap()
            .state,
        State::Running
    );
    assert_eq!(
        send(&mut session, uid, Command::Stop).unwrap().state,
        State::Stopped
    );
    assert_eq!(send(&mut session, uid, Command::Stop), Err(Denied));
    send(&mut session, uid, Command::Start(pin())).unwrap();
    session.close().unwrap();
    session.close().unwrap();
    assert_eq!(session.state(), State::Closed);
    for cmd in [
        Command::Status,
        Command::Start(pin()),
        Command::ApplyProfile(pin()),
        Command::Stop,
    ] {
        assert_eq!(send(&mut session, uid, cmd), Err(Denied));
    }
    drop(session);
    assert_eq!(
        *fixture.calls.borrow(),
        ["start", "apply", "stop", "start", "stop"]
    );
}

#[test]
fn session_cancellation_disconnect_role_and_revision_refusals_do_not_read_profiles() {
    let Some(uid) = user() else { return };
    let fixture = Rc::new(Fixture::default());
    let never = || panic!("loaded without admission");
    let mut observer = Session::new(uid, Role::Observer, pin(), never, Local(fixture.clone()));
    let start = Command::Start(pin());
    assert_eq!(send(&mut observer, uid, start), Err(Denied));
    assert_eq!(
        send(&mut observer, uid, Command::Status).unwrap().state,
        State::Stopped
    );
    let mut session = Session::new(uid, Role::Operator, pin(), never, Local(fixture.clone()));
    let different = Revision::parse(&"1".repeat(64)).unwrap();
    assert_eq!(
        send(&mut session, uid, Command::Start(different)),
        Err(Denied)
    );
    let (a, b) = UnixStream::pair().unwrap();
    let pending = session.issue_to(start, a).unwrap();
    confirm_pair(b, uid, start).unwrap();
    pending.cancel();
    let (a, b) = UnixStream::pair().unwrap();
    let pending = session.issue_to(start, a).unwrap();
    drop(b);
    assert_eq!(pending.receive(), Err(Denied));
    assert_eq!(session.state(), State::Stopped);
    assert!(fixture.calls.borrow().is_empty());
}

#[test]
fn session_checks_exact_bytes_after_confirmation_and_stops_on_drift() {
    let Some(uid) = user() else { return };
    let fixture = Rc::new(Fixture::default());
    let profile = RefCell::new(SNAPSHOT.to_vec());
    let mut session = Session::new(
        uid,
        Role::Operator,
        pin(),
        || Ok(profile.borrow().clone()),
        Local(fixture.clone()),
    );
    send(&mut session, uid, Command::Start(pin())).unwrap();
    let (a, b) = UnixStream::pair().unwrap();
    let pending = session.issue_to(Command::ApplyProfile(pin()), a).unwrap();
    confirm_pair(b, uid, Command::ApplyProfile(pin())).unwrap();
    profile.replace(b"fixture:8".to_vec());
    assert_eq!(pending.receive(), Err(Denied));
    assert_eq!(session.state(), State::Closed);
    assert_eq!(*fixture.calls.borrow(), ["start", "stop"]);
}

#[test]
fn session_missing_empty_or_wrong_source_never_starts() {
    let Some(uid) = user() else { return };
    for bytes in [Err(Denied), Ok(Vec::new()), Ok(b"fixture:8".to_vec())] {
        let fixture = Rc::new(Fixture::default());
        let mut session = Session::new(
            uid,
            Role::Operator,
            pin(),
            || bytes.as_ref().cloned().map_err(|_| Denied),
            Local(fixture.clone()),
        );
        assert_eq!(send(&mut session, uid, Command::Start(pin())), Err(Denied));
        assert_eq!(session.state(), State::Closed);
        assert!(fixture.calls.borrow().is_empty());
    }
}

#[test]
fn session_partial_start_and_failed_apply_force_cleanup() {
    let Some(uid) = user() else { return };
    for start_failure in [true, false] {
        let fixture = Rc::new(Fixture::default());
        fixture.fail_start.set(start_failure);
        fixture.fail_apply.set(!start_failure);
        let mut session = Session::new(uid, Role::Operator, pin(), load, Local(fixture.clone()));
        let mut result = send(&mut session, uid, Command::Start(pin()));
        if !start_failure {
            result.unwrap();
            result = send(&mut session, uid, Command::ApplyProfile(pin()));
        }
        assert_eq!(result, Err(Denied));
        assert_eq!(session.state(), State::Closed);
        assert_eq!(fixture.calls.borrow().last(), Some(&"stop"));
    }
}

#[test]
fn session_stop_failure_needs_explicit_cleanup_and_drop_stops_active_runtime() {
    let Some(uid) = user() else { return };
    let fixture = Rc::new(Fixture::default());
    let mut session = Session::new(uid, Role::Operator, pin(), load, Local(fixture.clone()));
    send(&mut session, uid, Command::Start(pin())).unwrap();
    fixture.fail_stop.set(true);
    assert_eq!(send(&mut session, uid, Command::Stop), Err(Denied));
    assert_eq!(session.state(), State::StopRequired);
    assert_eq!(send(&mut session, uid, Command::Start(pin())), Err(Denied));
    fixture.fail_stop.set(false);
    session.close().unwrap();
    assert_eq!(session.state(), State::Closed);
    let mut another = Session::new(uid, Role::Operator, pin(), load, Local(fixture.clone()));
    send(&mut another, uid, Command::Start(pin())).unwrap();
    drop(another);
    assert_eq!(
        *fixture.calls.borrow(),
        ["start", "stop", "stop", "start", "stop"]
    );
}
