// SPDX-License-Identifier: AGPL-3.0-only
#![cfg(unix)]
#![forbid(unsafe_code)]

use std::io::{Read, Write};
use std::net::Shutdown;
use std::os::unix::net::UnixStream;
use std::time::Duration;
use vpn_helper::{
    confirm_pair, Command, Denied, Gate, Revision, Role, KERNEL_PEER_CHECK, PEER_UID_SUPPORTED,
};

fn pair() -> (UnixStream, UnixStream) {
    let (a, b) = UnixStream::pair().unwrap();
    // Bound even the independent synthetic clients in the tests.
    for socket in [&a, &b] {
        socket
            .set_read_timeout(Some(Duration::from_secs(3)))
            .unwrap();
    }
    (a, b)
}

fn user() -> Option<u32> {
    let (a, _) = pair();
    let uid = KERNEL_PEER_CHECK(&a);
    assert_eq!(uid.is_some(), PEER_UID_SUPPORTED);
    uid.filter(|&u| u != 0 && !(cfg!(target_os = "linux") && u == 65534))
}

fn revision(c: &str) -> Revision {
    Revision::parse(&c.repeat(64)).unwrap()
}

fn response(client: &mut UnixStream) -> Vec<u8> {
    let mut bytes = vec![];
    client.read_to_end(&mut bytes).unwrap();
    assert_eq!(bytes.len(), 109);
    assert!(&bytes[..4] == b"PWC1");
    bytes[..4].copy_from_slice(b"PWH1");
    bytes
}

fn write_frame(socket: &mut UnixStream, bytes: &[u8]) {
    socket.write_all(bytes).unwrap();
    socket.shutdown(Shutdown::Write).unwrap();
}

#[test]
fn paired_real_uid_and_exact_command() {
    let Some(uid) = user() else {
        let (client, server) = pair();
        let mut gate = Gate::new(0, Role::Observer, None);
        assert!(gate.issue_to(Command::Status, server).is_err());
        assert!(confirm_pair(client, 0, Command::Status).is_err());
        return;
    };
    let rev = revision("a");
    let mut gate = Gate::new(uid, Role::Operator, Some(rev));
    let mut last_id = 0;
    for command in [
        Command::Start(rev),
        Command::ApplyProfile(rev),
        Command::Stop,
        Command::Status,
    ] {
        let (client, server) = pair();
        let attempt = gate.issue_to(command, server).unwrap();
        let id = confirm_pair(client, uid, command).unwrap();
        let authorized = attempt.receive().unwrap();
        assert_eq!(authorized.id(), id);
        assert!(authorized.command() == command);
        assert!(id > last_id);
        last_id = id;
    }
    assert!(gate.issue(Command::Status).is_err());
    assert_eq!(gate.confirm(Command::Status, [7; 32]), Err(Denied));
}

#[test]
fn paired_wrong_user_or_policy_never_gets_a_token() {
    let uid = user().unwrap_or(1);
    let wrong = if uid == 1 { 2 } else { 1 };
    let forged: vpn_helper::PeerCheck = if wrong == 1 { |_| Some(1) } else { |_| Some(2) };
    for (mut gate, command) in [
        (Gate::new(0, Role::Observer, None), Command::Status),
        (Gate::new(wrong, Role::Observer, None), Command::Status),
        (
            Gate::with_peer_check(wrong, Role::Observer, None, forged),
            Command::Status,
        ),
        (Gate::new(uid, Role::Observer, None), Command::Stop),
        (
            Gate::new(uid, Role::Operator, Some(revision("a"))),
            Command::Start(revision("b")),
        ),
    ] {
        let (mut client, server) = pair();
        assert!(gate.issue_to(command, server).is_err());
        assert_eq!(client.read(&mut [0]).unwrap(), 0);
        assert!(gate.issue(Command::Status).is_err());
        assert_eq!(gate.confirm(Command::Status, [7; 32]), Err(Denied));
    }
}

#[test]
fn paired_client_checks_owner_command_and_revision() {
    let Some(uid) = user() else { return };
    let rev = revision("a");
    let mut gate = Gate::new(uid, Role::Operator, Some(rev));
    for (owner, expected) in [
        (uid ^ 1, Command::Start(rev)),
        (uid, Command::ApplyProfile(rev)),
        (uid, Command::Start(revision("b"))),
    ] {
        let (client, server) = pair();
        let attempt = gate.issue_to(Command::Start(rev), server).unwrap();
        assert_eq!(confirm_pair(client, owner, expected), Err(Denied));
        assert!(attempt.receive().is_err());
    }
}

#[test]
fn paired_client_rejects_malformed_challenges() {
    let Some(uid) = user() else { return };
    let mut valid = vec![0; 109];
    valid[..4].copy_from_slice(b"PWC1");
    valid[11] = 1;
    valid[12] = 4;
    valid[77..].fill(42);
    let mut zero_token = valid.clone();
    zero_token[77..].fill(0);
    let mut zero_id = valid.clone();
    zero_id[11] = 0;
    let mut invalid_magic = valid.clone();
    invalid_magic[2] = b'H';
    let mut path = valid.clone();
    path[13..17].copy_from_slice(b"/tmp");
    for bad in [
        invalid_magic,
        zero_id,
        zero_token,
        path,
        valid[..108].to_vec(),
        [valid.as_slice(), b"--config=payload"].concat(),
    ] {
        let (client, mut server) = pair();
        write_frame(&mut server, &bad);
        assert_eq!(confirm_pair(client, uid, Command::Status), Err(Denied));
        assert!(!matches!(server.read(&mut [0]), Ok(1)));
    }
}

#[test]
fn paired_cancellation_disconnect_and_replay_are_final() {
    let Some(uid) = user() else { return };
    let mut gate = Gate::new(uid, Role::Observer, None);
    let (client, server) = pair();
    drop(client);
    assert!(gate.issue_to(Command::Status, server).is_err());

    let (mut client, server) = pair();
    let attempt = gate.issue_to(Command::Status, server).unwrap();
    let old = response(&mut client);
    write_frame(&mut client, &old);
    attempt.cancel();
    let (mut client, server) = pair();
    write_frame(&mut client, &old);
    assert!(gate.receive(server).is_err());

    let (mut client, server) = pair();
    let attempt = gate.issue_to(Command::Status, server).unwrap();
    let mut current = response(&mut client);
    current[77..].copy_from_slice(&old[77..]);
    write_frame(&mut client, &current);
    assert!(attempt.receive().is_err());

    let (mut client, server) = pair();
    let attempt = gate.issue_to(Command::Status, server).unwrap();
    let bytes = response(&mut client);
    write_frame(&mut client, &bytes);
    assert!(attempt.receive().is_ok());
    let (mut other, server) = pair();
    write_frame(&mut other, &bytes);
    assert!(gate.receive(server).is_err());
}

#[test]
fn paired_missing_eof_times_out_and_consumes_attempt() {
    let Some(uid) = user() else { return };
    let mut gate = Gate::new(uid, Role::Observer, None);
    let (mut client, server) = pair();
    let attempt = gate.issue_to(Command::Status, server).unwrap();
    let bytes = response(&mut client);
    client.write_all(&bytes).unwrap();
    assert!(attempt.receive().is_err());
    let (mut other, server) = pair();
    write_frame(&mut other, &bytes);
    assert!(gate.receive(server).is_err());
}
