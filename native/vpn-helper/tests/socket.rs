// SPDX-License-Identifier: AGPL-3.0-only
#![cfg(unix)]
#![forbid(unsafe_code)]

use std::io::Write;
use std::net::Shutdown;
use std::os::unix::net::UnixStream;
use vpn_helper::{Authorized, Command, Denied, Gate, Revision, Role};

const UID: u32 = 501;
const TOKEN: [u8; 32] = [0x73; 32];
const REV: &str = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef";

fn approved() -> Revision {
    Revision::parse(REV).unwrap()
}

fn gate(role: Role) -> Gate {
    Gate::with_peer_check(UID, role, Some(approved()), |_| Some(UID))
}

// Independent synthetic client. No production client or server is started.
fn frame(id: u64, opcode: u8, profile: Option<&str>, token: [u8; 32]) -> Vec<u8> {
    let mut bytes = b"PWH1".to_vec();
    bytes.extend(id.to_be_bytes());
    bytes.push(opcode);
    bytes.extend(profile.map_or(&[0; 64][..], str::as_bytes));
    bytes.extend(token);
    assert_eq!(bytes.len(), 109);
    bytes
}

fn send(gate: &mut Gate, bytes: &[u8]) -> Result<Authorized, Denied> {
    let (mut client, server) = UnixStream::pair().unwrap();
    client.write_all(bytes).unwrap();
    client.shutdown(Shutdown::Write).unwrap();
    let result = gate.receive(server);
    drop(client);
    result
}

#[test]
fn confirmation_binds_the_revision_and_is_usable_only_once() {
    let (probe, _) = UnixStream::pair().unwrap();
    let uid = vpn_helper::KERNEL_PEER_CHECK(&probe);
    assert_eq!(uid.is_some(), vpn_helper::PEER_UID_SUPPORTED);
    let mut gate = Gate::new(uid.unwrap_or(UID), Role::Operator, Some(approved()));
    let command = Command::ApplyProfile(approved());
    let other = "b".repeat(64);
    let changed = Revision::parse(&other).unwrap();
    assert!(gate.issue(Command::Start(changed)).is_err());
    assert!(gate.issue(Command::ApplyProfile(changed)).is_err());
    let issued = gate.issue(command).unwrap();
    assert!(gate.issue(Command::Status).is_err());
    let id = issued.id();
    let token = issued.into_token();
    assert!(token != [0; 32]);
    let bytes = frame(id, 3, Some(REV), token);
    let result = send(&mut gate, &bytes);
    if uid.is_none() {
        assert!(result.is_err());
        return;
    }
    let authorized = result.unwrap();
    assert_eq!(authorized.id(), id);
    assert!(authorized.command() == command);
    assert!(send(&mut gate, &bytes).is_err());
    assert_eq!(gate.confirm(command, token), Err(Denied));

    let next = gate.issue(command).unwrap();
    let next_id = next.id();
    let next_token = next.into_token();
    assert!(next_id > id && next_token != token);
    assert!(send(&mut gate, &frame(next_id, 3, Some(&other), next_token)).is_err());
    assert!(send(&mut gate, &frame(next_id, 3, Some(REV), next_token)).is_err());
}

#[test]
fn confirmation_rejects_old_tokens_even_when_the_id_restarts() {
    let (probe, _) = UnixStream::pair().unwrap();
    let uid = vpn_helper::KERNEL_PEER_CHECK(&probe).unwrap_or(UID);
    let mut old = Gate::new(uid, Role::Observer, None);
    let issued = old.issue(Command::Status).unwrap();
    let id = issued.id();
    let token = issued.into_token();
    old.cancel();
    assert_eq!(old.confirm(Command::Status, token), Err(Denied));
    assert!(send(&mut old, &frame(id, 4, None, token)).is_err());

    let mut fresh = Gate::new(uid, Role::Observer, None);
    let next = fresh.issue(Command::Status).unwrap();
    assert_eq!(next.id(), id);
    let new_token = next.into_token();
    assert!(token != new_token);
    assert!(send(&mut fresh, &frame(id, 4, None, token)).is_err());
    assert!(send(&mut fresh, &frame(id, 4, None, new_token)).is_err());
}

#[test]
fn confirmation_wrong_uid_does_not_consume_the_attempt() {
    let (probe, _) = UnixStream::pair().unwrap();
    let uid = vpn_helper::KERNEL_PEER_CHECK(&probe).unwrap_or(UID);
    let mut gate = Gate::new(uid ^ 1, Role::Observer, Some(approved()));
    assert!(gate.issue(Command::Start(approved())).is_err());
    assert!(gate.issue(Command::Stop).is_err());
    let issued = gate.issue(Command::Status).unwrap();
    let bytes = frame(issued.id(), 4, None, issued.into_token());
    assert!(send(&mut gate, &bytes).is_err());
    assert!(gate.issue(Command::Status).is_err());
    gate.cancel();
    assert_eq!(gate.issue(Command::Status).unwrap().id(), 2);
}

#[test]
fn admits_only_the_confirmed_operation_once() {
    let mut gate = gate(Role::Operator);
    for (opcode, command, profile) in [
        (1, Command::Start(approved()), Some(REV)),
        (2, Command::Stop, None),
        (3, Command::ApplyProfile(approved()), Some(REV)),
        (4, Command::Status, None),
    ] {
        let token = [opcode; 32];
        let id = gate.confirm(command, token).unwrap();
        assert_eq!(id, u64::from(opcode));
        let bytes = frame(id, opcode, profile, token);
        let authorized = send(&mut gate, &bytes).unwrap();
        assert_eq!(authorized.id(), id);
        assert!(authorized.command() == command);
        assert!(send(&mut gate, &bytes).is_err());
    }
}

#[test]
fn peer_identity_is_mandatory_even_with_the_right_token() {
    let bytes = frame(1, 4, None, TOKEN);
    // The kernel check sees this test process, never UID 501 claimed below.
    let (probe, _) = UnixStream::pair().unwrap();
    let real = vpn_helper::KERNEL_PEER_CHECK(&probe).unwrap_or(0);
    let not_me = if real == UID { UID + 1 } else { UID };
    let mut kernel = Gate::new(not_me, Role::Observer, None);
    kernel.confirm(Command::Status, TOKEN).unwrap();
    assert!(send(&mut kernel, &bytes).is_err());
    for mut gate in [
        Gate::with_peer_check(UID, Role::Observer, None, |_| None),
        Gate::with_peer_check(UID, Role::Observer, None, |_| Some(UID + 1)),
    ] {
        gate.confirm(Command::Status, TOKEN).unwrap();
        assert!(send(&mut gate, &bytes).is_err());
    }
    let mut gate = gate(Role::Observer);
    gate.confirm(Command::Status, TOKEN).unwrap();
    let mut claims = br#"{"uid":501,"role":"operator","confirmed":true}"#.to_vec();
    claims.extend(bytes);
    assert!(send(&mut gate, &claims).is_err());
}

#[test]
fn role_and_profile_are_checked_at_confirmation() {
    let mut observer = gate(Role::Observer);
    for command in [
        Command::Start(approved()),
        Command::ApplyProfile(approved()),
        Command::Stop,
    ] {
        assert_eq!(observer.confirm(command, TOKEN), Err(Denied));
    }
    assert_eq!(observer.confirm(Command::Status, [0; 32]), Err(Denied));
    assert_eq!(observer.confirm(Command::Status, TOKEN), Ok(1));
    assert!(send(&mut observer, &frame(1, 4, None, TOKEN)).is_ok());

    let other = Revision::parse(&"b".repeat(64)).unwrap();
    let mut operator = gate(Role::Operator);
    let mut no_profile = Gate::new(UID, Role::Operator, None);
    for g in [&mut operator, &mut no_profile] {
        assert_eq!(g.confirm(Command::Start(other), TOKEN), Err(Denied));
        assert_eq!(g.confirm(Command::ApplyProfile(other), TOKEN), Err(Denied));
    }
    for bad in [
        "a".repeat(63),
        "a".repeat(65),
        "A".repeat(64),
        "z".repeat(64),
        "../x".repeat(16),
        "a\0".repeat(32),
        "á".repeat(32),
    ] {
        assert!(Revision::parse(&bad).is_err());
    }
}

#[test]
fn cannot_replace_or_revive_an_operation() {
    let mut gate = gate(Role::Operator);
    let bytes = frame(1, 2, None, TOKEN);
    assert!(send(&mut gate, &bytes).is_err());
    assert_eq!(gate.confirm(Command::Stop, TOKEN), Ok(1));
    assert_eq!(gate.confirm(Command::Status, [3; 32]), Err(Denied));
    gate.cancel();
    assert!(send(&mut gate, &bytes).is_err());
    assert_eq!(gate.confirm(Command::Stop, [4; 32]), Ok(2));
    assert!(send(&mut gate, &frame(1, 2, None, [4; 32])).is_err());
    assert!(send(&mut gate, &frame(2, 2, None, [4; 32])).is_err());
}

fn rejects_once(bad: &[u8]) {
    let mut gate = gate(Role::Operator);
    gate.confirm(Command::Start(approved()), TOKEN).unwrap();
    assert!(send(&mut gate, bad).is_err());
    let valid = frame(1, 1, Some(REV), TOKEN);
    assert!(send(&mut gate, &valid).is_err());
}

#[test]
fn checks_every_byte_and_every_truncation() {
    let bytes = frame(1, 1, Some(REV), TOKEN);
    for offset in 0..bytes.len() {
        rejects_once(&bytes[..offset]);
        let mut changed = bytes.clone();
        changed[offset] ^= 1;
        rejects_once(&changed);
    }
}

#[test]
fn rejects_other_commands_paths_arguments_configs_and_extra_frames() {
    rejects_once(&frame(1, 3, Some(REV), TOKEN));
    rejects_once(&frame(1, 1, Some(&"b".repeat(64)), TOKEN));
    rejects_once(&frame(1, 1, Some(&"../x".repeat(16)), TOKEN));
    rejects_once(&frame(1, 255, Some(REV), TOKEN));
    let bytes = frame(1, 1, Some(REV), TOKEN);
    for extra in [
        &b"\0"[..],
        b"--config=/tmp/other",
        br#"{"password":"example"}"#,
        &bytes,
    ] {
        let mut with_extra = bytes.clone();
        with_extra.extend(extra);
        rejects_once(&with_extra);
    }
    let mut gate = gate(Role::Operator);
    gate.confirm(Command::Stop, TOKEN).unwrap();
    assert!(send(&mut gate, &frame(1, 2, Some(REV), TOKEN)).is_err());
}

#[test]
fn complete_frame_without_eof_times_out() {
    let mut gate = gate(Role::Observer);
    gate.confirm(Command::Status, TOKEN).unwrap();
    let (mut client, server) = UnixStream::pair().unwrap();
    client.write_all(&frame(1, 4, None, TOKEN)).unwrap();
    assert!(gate.receive(server).is_err());
    drop(client);
    assert!(send(&mut gate, &frame(1, 4, None, TOKEN)).is_err());
}
