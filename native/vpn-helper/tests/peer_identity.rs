// SPDX-License-Identifier: AGPL-3.0-only
//! Real kernel peer identity through `Gate::new`. No mock peer check here.
//! Sockets are a `socketpair` and one filesystem socket in a private 0700
//! directory. Long Cargo target paths use a short local socket directory.
#![cfg(unix)]
#![forbid(unsafe_code)]

use std::fs::{DirBuilder, File};
use std::io::Write;
use std::net::Shutdown;
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::{DirBuilderExt, MetadataExt};
use std::os::unix::net::{UnixListener, UnixStream};
use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};
use vpn_helper::{Authorized, Command, Denied, Gate, Role, PEER_UID_SUPPORTED};

const TOKEN: [u8; 32] = [0x5a; 32];

fn private_dir(name: &str) -> PathBuf {
    static NEXT: AtomicUsize = AtomicUsize::new(0);
    let n = NEXT.fetch_add(1, Ordering::Relaxed);
    let leaf = format!("pwb-peer-{name}-{}-{n}", std::process::id());
    let mut dir = PathBuf::from(env!("CARGO_TARGET_TMPDIR")).join(&leaf);
    // macOS reserves 104 bytes for sun_path, including the terminating NUL.
    // Count filesystem bytes, not characters. Keep the exclusive mkdir below.
    if name == "listen" && dir.join("s").as_os_str().as_bytes().len() >= 104 {
        dir = PathBuf::from("/tmp").join(leaf);
    }
    DirBuilder::new().mode(0o700).create(&dir).unwrap();
    dir
}

/// Effective UID taken from the owner of a freshly created file: an
/// independent kernel answer that uses no foreign function call.
fn effective_uid() -> u32 {
    let dir = private_dir("owner");
    let path = dir.join("f");
    File::create(&path).unwrap();
    let uid = std::fs::metadata(&path).unwrap().uid();
    std::fs::remove_dir_all(&dir).unwrap();
    uid
}

/// A UID this process certainly does not run as.
fn other_uid(me: u32) -> u32 {
    if me == 0 {
        1
    } else {
        me - 1
    }
}

fn status_frame(id: u64) -> Vec<u8> {
    let mut bytes = b"PWH1".to_vec();
    bytes.extend(id.to_be_bytes());
    bytes.push(4);
    bytes.extend([0; 64]);
    bytes.extend(TOKEN);
    bytes
}

fn over(
    client: &mut UnixStream,
    server: UnixStream,
    gate: &mut Gate,
    id: u64,
) -> Result<Authorized, Denied> {
    client.write_all(&status_frame(id)).unwrap();
    client.shutdown(Shutdown::Write).unwrap();
    gate.receive(server)
}

fn over_pair(gate: &mut Gate, id: u64) -> Result<Authorized, Denied> {
    let (mut client, server) = UnixStream::pair().unwrap();
    over(&mut client, server, gate, id)
}

#[test]
fn kernel_uid_matches_an_independent_source() {
    let (a, b) = UnixStream::pair().unwrap();
    let check = vpn_helper::KERNEL_PEER_CHECK;
    if PEER_UID_SUPPORTED {
        assert_eq!(check(&a), Some(effective_uid()));
        assert_eq!(check(&b), Some(effective_uid()));
    } else {
        assert_eq!(check(&a), None);
    }
}

#[test]
fn socket_pair_with_the_real_uid_is_admitted() {
    let mut gate = Gate::new(effective_uid(), Role::Observer, None);
    let id = gate.confirm(Command::Status, TOKEN).unwrap();
    let result = over_pair(&mut gate, id);
    if PEER_UID_SUPPORTED {
        let authorized = result.unwrap();
        assert_eq!(authorized.id(), id);
        assert!(authorized.command() == Command::Status);
    } else {
        assert!(result.is_err(), "unsupported platform must deny");
    }
}

#[test]
fn socket_pair_with_a_wrong_uid_is_refused_without_consuming_the_attempt() {
    let me = effective_uid();
    let mut gate = Gate::new(other_uid(me), Role::Observer, None);
    let id = gate.confirm(Command::Status, TOKEN).unwrap();
    for _ in 0..3 {
        assert!(over_pair(&mut gate, id).is_err());
    }
    // The pending operation is intact: a fresh confirmation is still refused.
    assert_eq!(gate.confirm(Command::Status, [1; 32]), Err(Denied));
}

#[test]
fn connected_filesystem_socket_reports_the_real_uid() {
    let dir = private_dir("listen");
    let path = dir.join("s");
    let listener = UnixListener::bind(&path).unwrap();
    let mut client = UnixStream::connect(&path).unwrap();
    let (server, _) = listener.accept().unwrap();
    drop(listener);
    std::fs::remove_dir_all(&dir).unwrap();

    let me = effective_uid();
    // The inherited-pair protocol must not deliver even to this same-UID
    // connection with a named endpoint. Legacy admission still works below.
    let mut paired = Gate::new(me, Role::Observer, None);
    for endpoint in [&server, &client] {
        assert!(paired
            .issue_to(Command::Status, endpoint.try_clone().unwrap())
            .is_err());
    }
    let mut wrong = Gate::new(other_uid(me), Role::Observer, None);
    wrong.confirm(Command::Status, TOKEN).unwrap();
    let mut right = Gate::new(me, Role::Observer, None);
    let id = right.confirm(Command::Status, TOKEN).unwrap();

    let (mut c2, s2) = UnixStream::pair().unwrap();
    assert!(over(&mut c2, s2, &mut wrong, 1).is_err());
    let result = over(&mut client, server, &mut right, id);
    assert_eq!(result.is_ok(), PEER_UID_SUPPORTED);
}

#[test]
fn payload_cannot_claim_an_identity() {
    // Root is claimed in every way a frame could carry it; the kernel decides.
    let me = effective_uid();
    let mut gate = Gate::new(other_uid(me), Role::Operator, None);
    let id = gate.confirm(Command::Status, TOKEN).unwrap();
    let (mut client, server) = UnixStream::pair().unwrap();
    client.write_all(b"uid=0\0").unwrap();
    client.write_all(&other_uid(me).to_be_bytes()).unwrap();
    assert!(over(&mut client, server, &mut gate, id).is_err());
}
