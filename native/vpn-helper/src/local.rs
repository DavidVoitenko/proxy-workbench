// SPDX-License-Identifier: AGPL-3.0-only
//! Run one fixed local plan. The optional inherited owner socket stays silent.
#![forbid(unsafe_code)]

use std::ffi::OsStr;
use std::fs::{self, DirBuilder};
use std::io::{self, Write};
use std::os::fd::AsFd;
use std::os::unix::fs::DirBuilderExt;
use std::os::unix::net::UnixStream;
use std::path::Path;
use std::time::Duration;
use vpn_helper::{
    confirm_pair, is_worker, preflight, serve_worker, Command, Denied, End, ProcessRuntime,
    ProfileStore, Revision, Role, Runtime, State, KERNEL_PEER_CHECK,
};

const FIXTURE: &[u8] = b"synthetic-profile/1\ncredential-revision=7\n";
const ID: &str = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const PIN: &str = "2186c96a35aa697ed6e63c1b81bae0a7abdbc8b3ba83026bc768a0541515e7ff";

// The controller verifies the pin. Hold only the admitted bytes and
// require an exact match on reapplication. Never interpret profile content.
struct Worker {
    active: Vec<u8>,
}

impl Runtime for Worker {
    fn start(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        self.active = snapshot.to_vec();
        Ok(())
    }

    fn apply_profile(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        if snapshot != self.active {
            return Err(Denied);
        }
        Ok(())
    }

    fn stop(&mut self) -> Result<(), Denied> {
        self.active = Vec::new();
        Ok(())
    }
}

pub fn run(
    inherited: bool,
    profile: Option<(&Path, Revision)>,
    core: Option<&Path>,
) -> Result<(), &'static str> {
    if is_worker() {
        return serve_worker(Worker { active: Vec::new() }).map_err(|_| "worker failed");
    }
    if core.is_some() && (inherited || profile.is_some()) {
        return Err("invalid plan");
    }
    let end = if let Some((path, pin)) = profile {
        let root = path.parent().ok_or("invalid profile")?;
        let name = path.file_name().ok_or("invalid profile")?;
        if root.join(name).as_os_str() != path.as_os_str() {
            return Err("invalid profile");
        }
        controller(root, true, pin, Some(name), None)?
    } else {
        fixture(inherited, core)?
    };
    if core.is_some() {
        return writeln!(io::stdout(), "Preflight OK").map_err(|_| "output failed");
    }
    writeln!(io::stdout(), "{end:?}").map_err(|_| "output failed")
}

// Only this branch creates or removes files. A caller's profile is read-only.
fn fixture(inherited: bool, core: Option<&Path>) -> Result<End, &'static str> {
    let pin = Revision::parse(if core.is_some() { preflight::PIN } else { PIN })
        .map_err(|_| "invalid pin")?;
    let root = std::env::temp_dir().join(format!("vpn-helper-{}", std::process::id()));
    DirBuilder::new()
        .mode(0o700)
        .create(&root)
        .map_err(|_| "temporary directory unavailable")?;
    let result = controller(&root, inherited, pin, None, core);
    for name in [Some(ID), core.map(|_| preflight::CORE)]
        .into_iter()
        .flatten()
    {
        match fs::remove_file(root.join(name)) {
            Err(err) if err.kind() != io::ErrorKind::NotFound => return Err("file cleanup failed"),
            _ => {}
        }
    }
    fs::remove_dir(root).map_err(|_| "directory cleanup failed")?;
    result
}

fn controller(
    root: &Path,
    inherited: bool,
    pin: Revision,
    name: Option<&OsStr>,
    core: Option<&Path>,
) -> Result<End, &'static str> {
    // Derive the expected UID independently, never from inherited input.
    let (local, _owner) = UnixStream::pair().map_err(|_| "pair unavailable")?;
    let uid = KERNEL_PEER_CHECK(&local).ok_or("identity unavailable")?;
    let control = if inherited {
        let input = io::stdin()
            .as_fd()
            .try_clone_to_owned()
            .map_err(|_| "owner unavailable")?;
        UnixStream::from(input)
    } else {
        local
    };
    let mut store = ProfileStore::open(uid, root).map_err(|_| "store unavailable")?;
    match name {
        Some(name) => store.bind_file(ID, pin, name),
        None => store.register(
            ID,
            pin,
            if core.is_some() {
                preflight::PROFILE
            } else {
                FIXTURE
            },
        ),
    }
    .map_err(|_| "registration denied")?;
    let runtime = match core {
        Some(path) => preflight::stage(uid, root, path),
        None => ProcessRuntime::new(Duration::from_secs(2)),
    }
    .map_err(|_| "runtime unavailable")?;
    let mut session = store
        .session(ID, pin, Role::Operator, runtime)
        .map_err(|_| "binding denied")?;
    // No command or transport error may skip the explicit cleanup result.
    let outcome = (|| -> Result<(), Denied> {
        session.watch_owner(control)?;
        let mut execute = |command| {
            let (owner, client) = UnixStream::pair().map_err(|_| Denied)?;
            let attempt = session.issue_to(command, owner)?;
            let submitted = confirm_pair(client, uid, command)?;
            let receipt = attempt.receive()?;
            if receipt.id != submitted {
                return Err(Denied);
            }
            if core.is_some() {
                return Ok(());
            }
            writeln!(io::stdout(), "{} {:?}", receipt.id, receipt.state).map_err(|_| Denied)
        };
        execute(Command::Start(pin))?;
        if core.is_some() {
            return execute(Command::Stop);
        }
        execute(Command::Status)?;
        execute(Command::ApplyProfile(pin))?;
        if inherited {
            // The session monitor owns detection and immediate termination.
            // Wait only for its result, including unexpected worker death.
            while session.state() == State::Running {
                std::thread::sleep(Duration::from_millis(25));
            }
        } else {
            execute(Command::Stop)?;
        }
        Ok(())
    })();
    let revoked = store.revoke(ID);
    let end = session.finish().map_err(|_| "cleanup failed")?;
    revoked.map_err(|_| "revocation failed")?;
    outcome.map_err(|_| "denied")?;
    match (inherited, end) {
        (true, End::OwnerLost) | (false, End::Closed) => Ok(end),
        _ => Err("unexpected session end"),
    }
}
