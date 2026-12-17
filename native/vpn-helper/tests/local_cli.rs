// SPDX-License-Identifier: MIT
#![forbid(unsafe_code)]
#![cfg(unix)]

use std::fs::{self, DirBuilder, File, Permissions};
use std::io::{Read, Write};
use std::os::fd::OwnedFd;
use std::os::unix::fs::{symlink, DirBuilderExt, OpenOptionsExt, PermissionsExt};
use std::os::unix::net::{UnixDatagram, UnixStream};
use std::path::Path;
use std::process::{Child, Command, Output, Stdio};
use std::time::{Duration, Instant};
use vpn_helper::KERNEL_PEER_CHECK;

const WAIT: Duration = Duration::from_secs(5);
const READY: &[u8] = b"1 Running\n2 Running\n3 Running\n";

fn ordinary_user() -> bool {
    let (a, _b) = UnixStream::pair().unwrap();
    KERNEL_PEER_CHECK(&a)
        .is_some_and(|uid| uid != 0 && !(cfg!(target_os = "linux") && uid == 65534))
}

fn cli() -> Command {
    let mut cli = Command::new(env!("CARGO_BIN_EXE_vpn-helper"));
    cli.env("TMPDIR", env!("CARGO_TARGET_TMPDIR"))
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped());
    cli
}

fn finish(mut child: Child) -> Output {
    let root = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("vpn-helper-{}", child.id()));
    let deadline = Instant::now() + WAIT;
    while child.try_wait().unwrap().is_none() {
        if Instant::now() >= deadline {
            let _ = child.kill();
            let _ = child.wait();
            panic!("local controller did not finish");
        }
        std::thread::sleep(Duration::from_millis(10));
    }
    let output = child.wait_with_output().unwrap();
    assert!(!root.try_exists().unwrap());
    output
}

#[test]
fn local_runs_the_pinned_plan_and_confirms_cleanup() {
    let output = finish(cli().arg("local").spawn().unwrap());
    if !ordinary_user() {
        assert!(!output.status.success());
        return;
    }
    assert!(output.status.success(), "{output:?}");
    assert_eq!(output.stdout, [READY, b"4 Stopped\nClosed\n"].concat());
    assert!(output.stderr.is_empty());
}

#[test]
fn inherited_owner_loss_or_data_ends_the_live_session() {
    if !ordinary_user() {
        return;
    }
    for data in [false, true] {
        let mut command = cli();
        command.args(["local", "--owner-stdin"]);
        run_while_owned(command, data);
    }
}

fn run_while_owned(mut command: Command, data: bool) {
    let (mut owner, control) = UnixStream::pair().unwrap();
    let (mut report, output) = UnixStream::pair().unwrap();
    report.set_read_timeout(Some(WAIT)).unwrap();
    let child = command
        .stdin(OwnedFd::from(control))
        .stdout(OwnedFd::from(output))
        .spawn()
        .unwrap();
    drop(command); // Release the launcher's copy of the output socket before reading EOF.
    let mut ready = [0; READY.len()];
    report.read_exact(&mut ready).unwrap();
    assert_eq!(ready, READY);
    if data {
        owner.write_all(b"start").unwrap();
    } else {
        drop(owner);
    }
    let output = finish(child);
    assert!(output.status.success(), "{output:?}");
    let mut end = String::new();
    report.read_to_string(&mut end).unwrap();
    assert_eq!(end, "OwnerLost\n");
    assert!(output.stderr.is_empty());
}

#[test]
fn invalid_options_and_missing_or_invalid_owner_never_start() {
    let (dead, other) = UnixStream::pair().unwrap();
    drop(other);
    let (datagram, _other) = UnixDatagram::pair().unwrap();
    let (mut owner, noisy) = UnixStream::pair().unwrap();
    owner.write_all(b"x").unwrap();
    for input in [
        Stdio::null(),
        Stdio::from(OwnedFd::from(dead)),
        Stdio::from(OwnedFd::from(noisy)),
        Stdio::from(OwnedFd::from(datagram)),
    ] {
        let output = finish(
            cli()
                .args(["local", "--owner-stdin"])
                .stdin(input)
                .spawn()
                .unwrap(),
        );
        assert!(!output.status.success());
        assert!(output.stdout.is_empty());
    }
    for args in [
        &[][..],
        &["local", "--exec"],
        &["local", "--owner-stdin", "extra"],
        &["local", "--owner-stdin", "--profile", "/tmp/file"],
        &["local", "--owner-stdin", "--sha256", PROFILE_PIN],
        &["local", "--profile", "/tmp/file", "--sha256", PROFILE_PIN],
    ] {
        let output = finish(cli().args(args).spawn().unwrap());
        assert!(!output.status.success());
        assert!(output.stdout.is_empty());
    }
}

const PROFILE: &[u8] = b"{\"proxies\":[],\"label\":\"private-test\"}\n";
const PROFILE_PIN: &str = "64146156642e8d6bb054e6b118bfa3b532542dd63c5f8ec77084cb54d9ad6d2c";

fn profile_command(path: &Path, pin: &str) -> Command {
    let mut command = cli();
    command
        .args(["local", "--owner-stdin", "--profile"])
        .arg(path)
        .args(["--sha256", pin]);
    command
}

fn refused(mut command: Command) {
    let (_owner, control) = UnixStream::pair().unwrap();
    let output = finish(command.stdin(OwnedFd::from(control)).spawn().unwrap());
    assert!(!output.status.success());
    assert!(output.stdout.is_empty());
    let error = String::from_utf8(output.stderr).unwrap();
    assert!(!error.contains("private-test") && !error.contains(PROFILE_PIN));
}

#[test]
fn reviewed_file_needs_a_matching_pin_private_source_and_live_owner() {
    if !ordinary_user() {
        return;
    }
    let dir =
        Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("profile-{}", std::process::id()));
    DirBuilder::new().mode(0o700).create(&dir).unwrap();
    let path = dir.join("private-test ; $profile.json");
    File::options()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&path)
        .unwrap()
        .write_all(PROFILE)
        .unwrap();
    run_while_owned(profile_command(&path, PROFILE_PIN), false);
    assert_eq!(fs::read(&path).unwrap(), PROFILE);
    assert_eq!(fs::read_dir(&dir).unwrap().count(), 1);
    let no_owner = finish(profile_command(&path, PROFILE_PIN).spawn().unwrap());
    assert!(!no_owner.status.success() && no_owner.stdout.is_empty());
    refused(profile_command(&path, &"0".repeat(64)));
    refused(profile_command(&path, &PROFILE_PIN.to_uppercase()));
    let mut extra = profile_command(&path, PROFILE_PIN);
    extra.args(["--exec", "private-test"]);
    refused(extra);
    let other = dir.join("other");
    symlink(&path, &other).unwrap();
    refused(profile_command(&other, PROFILE_PIN));
    fs::remove_file(&other).unwrap();
    fs::hard_link(&path, &other).unwrap();
    refused(profile_command(&path, PROFILE_PIN));
    fs::remove_file(&other).unwrap();
    fs::set_permissions(&path, Permissions::from_mode(0o640)).unwrap();
    refused(profile_command(&path, PROFILE_PIN));
    assert_eq!(fs::read(&path).unwrap(), PROFILE);
    fs::remove_file(&path).unwrap();
    fs::remove_dir(dir).unwrap();
}
