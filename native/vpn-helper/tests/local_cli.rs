// SPDX-License-Identifier: AGPL-3.0-only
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
use vpn_helper::{preflight, KERNEL_PEER_CHECK};

const MAC_COMPATIBLE: u64 = 60890144;
const LINUX_COMPATIBLE: u64 = 61997182;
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

fn finish(child: Child) -> Output {
    finish_before(child, WAIT)
}

fn finish_before(mut child: Child, timeout: Duration) -> Output {
    let root = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("vpn-helper-{}", child.id()));
    let deadline = Instant::now() + timeout;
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

#[test]
fn preflight_accepts_no_other_arguments_or_caller_profile() {
    for args in [
        &["--preflight"][..],
        &["--preflight", "relative-core"],
        &["--preflight", "/tmp/missing", "--exec", "other"],
        &["--preflight", "/tmp/missing", "--cpu", "compatible"],
        &["--preflight", "/tmp/missing", "--sha256", PROFILE_PIN],
        &["--owner-stdin", "--preflight", "/tmp/missing"],
        &[
            "--preflight",
            "/tmp/missing",
            "--profile",
            "/tmp/file",
            "--sha256",
            PROFILE_PIN,
        ],
    ] {
        let mut command = cli();
        command.arg("local").args(args);
        refused(command);
    }
}

#[test]
fn preflight_wrong_digest_has_no_success_receipt_and_cleans_up() {
    if !ordinary_user() {
        return;
    }
    const MAC_ARM: u64 = 56733090;
    const MAC_INTEL: u64 = 60832800;
    const LINUX_AMD64: u64 = 61939838;
    let size = match (std::env::consts::OS, std::env::consts::ARCH) {
        ("macos", "aarch64") => MAC_ARM,
        #[cfg(target_os = "macos")]
        ("macos", "x86_64") if vpn_helper_peer::rosetta::is_translated().unwrap() => MAC_ARM,
        ("macos", "x86_64") => MAC_INTEL,
        ("linux", "aarch64") => 57344126,
        ("linux", "x86_64") => LINUX_AMD64,
        _ => return,
    };
    let dir = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("core-{}", std::process::id()));
    DirBuilder::new().mode(0o700).create(&dir).unwrap();
    let path = dir.join("private-test");
    File::options()
        .write(true)
        .create_new(true)
        .mode(0o700)
        .open(&path)
        .unwrap()
        .set_len(size)
        .unwrap();
    let link = dir.join("link");
    symlink(&path, &link).unwrap();
    let assert_failure = |file: &Path, failure: &str| {
        let child = cli()
            .args(["local", "--preflight"])
            .arg(file)
            .spawn()
            .unwrap();
        let output = finish_before(child, Duration::from_secs(22));
        assert!(!output.status.success());
        assert!(output.stdout.is_empty());
        let error = String::from_utf8(output.stderr).unwrap();
        assert!(!error.contains("private-test"));
        assert!(error.contains(failure), "{error}");
    };
    // A symlink fails staging. A correctly sized, unpinned file reaches
    // the supervised worker and cannot acknowledge Start.
    assert_failure(&link, "runtime unavailable");
    assert_failure(&path, "denied");
    assert_eq!(fs::metadata(&path).unwrap().len(), size);
    // Only the matching native x86-64 build may reach the supervised hash.
    // ARM64 and Rosetta must reject both Intel releases before staging.
    for (length, allowed) in [
        (MAC_COMPATIBLE, size == MAC_INTEL),
        (LINUX_COMPATIBLE, size == LINUX_AMD64),
        (
            if size == MAC_INTEL {
                MAC_ARM
            } else {
                MAC_INTEL
            },
            false,
        ),
        (size + 1, false),
    ] {
        File::options()
            .write(true)
            .open(&path)
            .unwrap()
            .set_len(length)
            .unwrap();
        assert_failure(
            &path,
            if allowed {
                "denied"
            } else {
                "runtime unavailable"
            },
        );
    }
    fs::remove_file(link).unwrap();
    fs::remove_file(path).unwrap();
    fs::remove_dir(dir).unwrap();
}

#[test]
#[ignore = "requires the owner-installed pinned Mihomo in VPN_HELPER_TEST_CORE"]
fn installed_core_preflight_confirms_only_after_shutdown() {
    let path = std::env::var_os("VPN_HELPER_TEST_CORE").expect("VPN_HELPER_TEST_CORE");
    let child = cli()
        .args(["local", "--preflight"])
        .arg(path)
        .spawn()
        .unwrap();
    let output = finish_before(child, Duration::from_secs(22));
    assert!(output.status.success(), "{output:?}");
    assert_eq!(output.stdout, b"Preflight OK\n");
    assert!(output.stderr.is_empty());
}

#[test]
#[ignore = "requires the owner-installed pinned Mihomo in VPN_HELPER_TEST_CORE"]
fn installed_core_preflight_rejects_a_different_build_after_staging() {
    // Model a substitution between controller and supervisor. Even a valid
    // image for this host cannot acknowledge Start in the other build's role.
    let path = std::env::var_os("VPN_HELPER_TEST_CORE").expect("VPN_HELPER_TEST_CORE");
    let dir = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("swap-{}", std::process::id()));
    DirBuilder::new().mode(0o700).create(&dir).unwrap();
    let staged = dir.join(preflight::CORE);
    let size = fs::copy(path, &staged).unwrap();
    fs::set_permissions(&staged, Permissions::from_mode(0o500)).unwrap();
    let role = match size {
        MAC_COMPATIBLE | LINUX_COMPATIBLE => "vpn_helper_preflight_supervisor_v1",
        _ => "vpn_helper_compatible_supervisor_v1",
    };
    let (mut client, input) = UnixStream::pair().unwrap();
    let (_control, output) = UnixStream::pair().unwrap();
    let child = cli()
        .arg(role)
        .current_dir(&dir)
        .stdin(OwnedFd::from(input))
        .stdout(OwnedFd::from(output))
        .spawn()
        .unwrap();
    client.write_all(&[1]).unwrap();
    client
        .write_all(&(preflight::PROFILE.len() as u32).to_be_bytes())
        .unwrap();
    client.write_all(preflight::PROFILE).unwrap();
    client
        .set_read_timeout(Some(Duration::from_secs(22)))
        .unwrap();
    let ack = client.read(&mut [0]);
    drop(client);
    let result = finish(child);
    fs::remove_dir_all(dir).unwrap();
    assert_eq!(ack.unwrap(), 0);
    assert_eq!(result.status.code(), Some(76));
}
