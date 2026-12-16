// SPDX-License-Identifier: MIT
//! Disposable, unprivileged integration example. One temporary synthetic profile.
#![forbid(unsafe_code)]
#![cfg(unix)]

use std::fs::{self, DirBuilder};
use std::os::unix::fs::DirBuilderExt;
use std::os::unix::net::UnixStream;
use std::path::Path;
use std::time::Duration;
use vpn_helper::{
    confirm_pair, is_worker, serve_worker, Command, Denied, End, ProcessRuntime, ProfileStore,
    Revision, Role, Runtime, KERNEL_PEER_CHECK,
};

const FIXTURE: &[u8] = b"synthetic-profile/1\ncredential-revision=7\n";
const ID: &str = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
const PIN: &str = "2186c96a35aa697ed6e63c1b81bae0a7abdbc8b3ba83026bc768a0541515e7ff";

// The cooperating child only accepts the reviewed synthetic bytes. It never
// interprets profile content as a program, path or instruction.
#[derive(Default)]
struct Worker {
    loads: usize,
}

impl Runtime for Worker {
    fn start(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        self.apply_profile(snapshot)
    }

    fn apply_profile(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        if snapshot != FIXTURE {
            return Err(Denied);
        }
        self.loads += 1;
        Ok(())
    }

    fn stop(&mut self) -> Result<(), Denied> {
        if self.loads == 2 {
            Ok(())
        } else {
            Err(Denied)
        }
    }
}

fn main() -> Result<(), &'static str> {
    if is_worker() {
        return serve_worker(Worker::default()).map_err(|_| "worker failed");
    }
    let root = std::env::temp_dir().join(format!("vpn-helper-{}", std::process::id()));
    DirBuilder::new()
        .mode(0o700)
        .create(&root)
        .map_err(|_| "temporary directory unavailable")?;
    let result = run(&root);
    match fs::remove_file(root.join(ID)) {
        Err(err) if err.kind() != std::io::ErrorKind::NotFound => {
            return Err("profile cleanup failed")
        }
        _ => {}
    }
    fs::remove_dir(root).map_err(|_| "directory cleanup failed")?;
    result
}

fn run(root: &Path) -> Result<(), &'static str> {
    // The owner retains this endpoint across every single-use confirmation.
    let (control, _owner) = UnixStream::pair().map_err(|_| "pair unavailable")?;
    let uid = KERNEL_PEER_CHECK(&control).ok_or("identity unavailable")?;
    let pin = Revision::parse(PIN).map_err(|_| "invalid pin")?;
    let mut store = ProfileStore::open(uid, root).map_err(|_| "store unavailable")?;
    store
        .register(ID, pin, FIXTURE)
        .map_err(|_| "registration denied")?;
    let runtime = ProcessRuntime::new(Duration::from_secs(2)).map_err(|_| "invalid timeout")?;
    let mut session = store
        .session(ID, pin, Role::Operator, runtime)
        .map_err(|_| "binding denied")?;
    // No command or transport error may skip the explicit cleanup result.
    let outcome = (|| -> Result<(), Denied> {
        session.watch_owner(control)?;
        for command in [
            Command::Start(pin),
            Command::Status,
            Command::ApplyProfile(pin),
            Command::Stop,
        ] {
            let (owner, client) = UnixStream::pair().map_err(|_| Denied)?;
            let attempt = session.issue_to(command, owner)?;
            let submitted = confirm_pair(client, uid, command)?;
            let receipt = attempt.receive()?;
            if receipt.id != submitted {
                return Err(Denied);
            }
            println!("{} {:?}", receipt.id, receipt.state);
        }
        Ok(())
    })();
    match session.finish() {
        Err(_) => return Err("cleanup failed"),
        Ok(End::OwnerLost) => return Err("owner disconnected"),
        Ok(End::Closed) => outcome.map_err(|_| "denied")?,
    }
    println!("{:?}", session.state());
    Ok(())
}
