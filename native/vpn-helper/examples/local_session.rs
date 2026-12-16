// SPDX-License-Identifier: MIT
//! Disposable, unprivileged integration example. No arguments, files or host configuration.
#![forbid(unsafe_code)]
#![cfg(unix)]

use std::os::unix::net::UnixStream;
use std::sync::mpsc::{sync_channel, SyncSender};
use std::thread::{spawn, JoinHandle};
use vpn_helper::{
    confirm_pair, Command, Denied, End, Revision, Role, Runtime, Session, KERNEL_PEER_CHECK,
};

const FIXTURE: &[u8] = b"synthetic-profile/1\ncredential-revision=7\n";
const PIN: &str = "2186c96a35aa697ed6e63c1b81bae0a7abdbc8b3ba83026bc768a0541515e7ff";

// The only runtime here is a local worker. Its channel is private to this process.
// It accepts the fixed synthetic profile and reports the number of loads on exit.
#[derive(Default)]
struct Worker {
    sender: Option<SyncSender<Vec<u8>>>,
    thread: Option<JoinHandle<usize>>,
}

impl Runtime for Worker {
    fn start(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        let (sender, receiver) = sync_channel::<Vec<u8>>(0);
        self.thread = Some(spawn(move || {
            receiver
                .into_iter()
                .filter(|bytes| bytes == FIXTURE)
                .count()
        }));
        self.sender = Some(sender);
        self.apply_profile(snapshot)
    }

    fn apply_profile(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        self.sender
            .as_ref()
            .ok_or(Denied)?
            .send(snapshot.to_vec())
            .map_err(|_| Denied)
    }

    fn stop(&mut self) -> Result<(), Denied> {
        self.sender.take();
        let loads = self
            .thread
            .take()
            .ok_or(Denied)?
            .join()
            .map_err(|_| Denied)?;
        if loads == 2 {
            Ok(())
        } else {
            Err(Denied)
        }
    }
}

fn main() -> Result<(), &'static str> {
    // The owner retains this endpoint across every single-use confirmation.
    let (control, _owner) = UnixStream::pair().map_err(|_| "pair unavailable")?;
    let uid = KERNEL_PEER_CHECK(&control).ok_or("identity unavailable")?;
    let pin = Revision::parse(PIN).map_err(|_| "invalid pin")?;
    let mut session = Session::new(
        uid,
        Role::Operator,
        pin,
        || Ok(FIXTURE.to_vec()),
        Worker::default(),
    );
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
