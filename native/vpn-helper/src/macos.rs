// SPDX-License-Identifier: AGPL-3.0-only
//! Fixed launchd job. No socket, request parser, owner session or caller paths.
#![forbid(unsafe_code)]

use crate::{preflight, process::MAX_PROFILE, sha256, store, Denied, Revision};
use std::fs::{self, DirBuilder, File, Metadata};
use std::io::{ErrorKind, Seek};
use std::os::unix::fs::{DirBuilderExt, FileExt, MetadataExt};
use std::os::unix::process::CommandExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::time::{Duration, Instant};
use vpn_helper_peer::launchd;

const ROOT: &str = "/Library/PrivilegedHelperTools/ProxyWorkbench";
const HELPER: &str = "vpn-helper";
const CODESIGN: &str = "/usr/bin/codesign";
const PLIST: &str = "/Library/LaunchDaemons/org.proxyworkbench.personal-tun.plist";
// Exact output of vpn_macos_service._launchd(), including disabled automatic startup.
const PLIST_PIN: &str = "5e922c5f04a6232489d2cb22b14ead1916d5749d19bc66735c09edc357fe4048";
const APP: &str = "/Applications/Proxy Workbench.app";
const DEVELOPER_ID: &str = concat!(
    "=anchor apple generic and certificate 1[field.1.2.840.113635.100.6.2.6] exists ",
    "and certificate leaf[field.1.2.840.113635.100.6.1.13] exists"
);

/// Only a system launchd job installed at the fixed path may enter this mode.
/// Success replaces this process, keeping launchd's PID and termination path.
pub fn macos_service() -> Result<(), Denied> {
    let root = Path::new(ROOT);
    let path = std::env::current_exe().map_err(|_| Denied)?;
    if !std::env::args_os().skip(1).eq(["macos-service"])
        || launchd::identity() != (0, 0, 1)
        || path != root.join(HELPER)
    {
        return Err(Denied);
    }
    // Establish trust from / downwards before opening any descendant.
    for parent in [
        root.parent().ok_or(Denied)?,
        Path::new("/Library/LaunchDaemons"),
        Path::new("/bin"),
        Path::new("/usr/bin"),
        Path::new("/sbin"),
    ] {
        for dir in parent.ancestors().collect::<Vec<_>>().into_iter().rev() {
            directory(dir, 0, false)?;
        }
    }
    let _codesign = TrustedFile::open(CODESIGN.into(), 0, Kind::Executable)?;
    let _pfctl = TrustedFile::open(control::pf::TOOL.into(), 0, Kind::Executable)?;
    control::check_service_tools()?;
    start(
        &Installation::system(true)?,
        invoke,
        &mut control::pf::System,
        control::service_generation,
    )
}

struct Installation<'a> {
    root: &'a Path,
    uid: u32,
    core: Option<(TrustedFile, Revision)>,
    plist: &'a Path,
    app: &'a Path,
}

impl Installation<'static> {
    fn system(with_core: bool) -> Result<Self, Denied> {
        Ok(Self {
            root: Path::new(ROOT),
            uid: 0,
            // PF recovery must still work when the core cannot be identified.
            core: with_core
                .then(|| system_core(Path::new(ROOT), 0))
                .transpose()?,
            plist: Path::new(PLIST),
            app: Path::new(APP),
        })
    }
}

impl Installation<'_> {
    fn plist(&self) -> Result<TrustedFile, Denied> {
        let file = TrustedFile::open(self.plist.into(), self.uid, Kind::Cache)?;
        file.pinned(Revision::parse(PLIST_PIN)?, 65536)?;
        Ok(file)
    }
}

// An inaccessible file or dangling link must never select an unguarded mode.
fn absent(path: &Path) -> Result<bool, Denied> {
    match fs::symlink_metadata(path) {
        Err(err) if err.kind() == ErrorKind::NotFound => Ok(true),
        Ok(_) => Ok(false),
        _ => Err(Denied),
    }
}

fn directory(path: &Path, uid: u32, private: bool) -> Result<(), Denied> {
    let meta = fs::symlink_metadata(path).map_err(|_| Denied)?;
    let mode = meta.mode() & 0o7777;
    if !meta.is_dir() || mode & 0o7022 != 0 || (private && mode != 0o700) {
        return Err(Denied);
    }
    let file = store::open_readonly(path)?;
    if !store::checked(path, &file, uid, mode)?.is_dir() || !launchd::no_extended_acl(&file) {
        return Err(Denied);
    }
    Ok(())
}

enum Kind {
    Executable,
    Private,
    Cache,
}

struct TrustedFile {
    path: PathBuf,
    file: File,
    original: Metadata,
}

impl TrustedFile {
    fn open(path: PathBuf, uid: u32, kind: Kind) -> Result<Self, Denied> {
        let original = fs::symlink_metadata(&path).map_err(|_| Denied)?;
        let mode = original.mode() & 0o7777;
        let allowed = match kind {
            Kind::Executable => mode & 0o7022 == 0 && mode & 0o100 != 0,
            Kind::Private => mode == 0o600,
            Kind::Cache => mode & 0o7133 == 0,
        };
        if !allowed || original.uid() != uid || !original.is_file() || original.nlink() != 1 {
            return Err(Denied);
        }
        let file = store::open_readonly(&path)?;
        if !launchd::no_extended_acl(&file) {
            return Err(Denied);
        }
        let entry = Self {
            path,
            file,
            original,
        };
        entry.check()?;
        Ok(entry)
    }

    fn check(&self) -> Result<(), Denied> {
        preflight::verify_file(&self.path, &self.file, self.original.uid(), &self.original)
    }

    fn read(&self, len: u64) -> Result<Vec<u8>, Denied> {
        if self.original.len() != len {
            return Err(Denied);
        }
        let mut bytes = vec![0; len as usize];
        self.file.read_exact_at(&mut bytes, 0).map_err(|_| Denied)?;
        self.check()?;
        Ok(bytes)
    }

    fn pinned(&self, pin: Revision, max: u64) -> Result<(), Denied> {
        let len = self.original.len();
        if !(1..=max).contains(&len) || !sha256::matches(&self.read(len)?, pin) {
            return Err(Denied);
        }
        Ok(())
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Step {
    Signature,
    Test,
    Run,
}

// Read the size only from a checked descriptor in the trusted installation.
// Keep both that descriptor and its exact pin through pairing and handoff.
fn system_core(root: &Path, uid: u32) -> Result<(TrustedFile, Revision), Denied> {
    directory(root, uid, false)?;
    let core = TrustedFile::open(root.join(preflight::CORE), uid, Kind::Executable)?;
    let (_, pin) = preflight::release(core.original.len())?;
    Ok((core, pin))
}

fn installed(
    root: &Path,
    uid: u32,
    core: &TrustedFile,
    pin: Revision,
) -> Result<(TrustedFile, TrustedFile, Revision), Denied> {
    core.check()?;
    if !sha256::matches(&core.read(core.original.len())?, pin) {
        return Err(Denied);
    }
    let digest = TrustedFile::open(root.join("default.sha256"), uid, Kind::Private)?;
    let line = digest.read(65)?;
    let hex = line.strip_suffix(b"\n").ok_or(Denied)?;
    let profile_pin = Revision::parse(std::str::from_utf8(hex).map_err(|_| Denied)?)?;
    let profile = TrustedFile::open(root.join("default.json"), uid, Kind::Private)?;
    let len = profile.original.len();
    if !(1..=MAX_PROFILE as u64).contains(&len)
        || !sha256::matches(&profile.read(len)?, profile_pin)
    {
        return Err(Denied);
    }

    Ok((digest, profile, profile_pin))
}

#[path = "macos_control.rs"]
mod control;
#[path = "macos_desktop.rs"]
mod desktop;
pub use control::macos_control;

fn start(
    install: &Installation<'_>,
    mut call: impl FnMut(Step, Command, Option<File>) -> Result<(), Denied>,
    firewall: &mut impl control::pf::Backend,
    mut generation: impl FnMut() -> Result<u32, Denied>,
) -> Result<(), Denied> {
    let (root, uid) = (install.root, install.uid);
    let (core, core_pin) = install.core.as_ref().ok_or(Denied)?;
    directory(root, uid, false)?;
    let helper = TrustedFile::open(root.join(HELPER), uid, Kind::Executable)?;
    // launchctl kickstart may briefly overlap its requesting controller.
    // Only the service waits. An active release/arm cannot race a new core.
    let deadline = Instant::now() + Duration::from_secs(3);
    loop {
        match helper.file.try_lock() {
            Ok(()) => break,
            Err(std::fs::TryLockError::WouldBlock) if Instant::now() < deadline => {
                std::thread::sleep(Duration::from_millis(20));
            }
            Err(_) => return Err(Denied),
        }
    }
    let plist = install.plist()?;
    let runs = generation()?;
    let pairing = desktop::Pairing::open(install)?;
    // Verify the live process, so replacing its on-disk image cannot vouch for it.
    let mut verify = Command::new(CODESIGN);
    verify
        .env_clear()
        .current_dir("/")
        .args(["--verify", "--strict", "-R", &pairing.requirement()])
        .arg(std::process::id().to_string());
    call(Step::Signature, verify, None)?;
    helper.check()?;

    let (digest, profile, profile_pin) = installed(root, uid, core, *core_pin)?;
    pairing.verify(&helper, profile_pin, |cmd| call(Step::Signature, cmd, None))?;

    let run = root.join("run");
    match DirBuilder::new().mode(0o700).create(&run) {
        Ok(()) => (),
        Err(e) if e.kind() == ErrorKind::AlreadyExists => (),
        Err(_) => return Err(Denied),
    }
    for step in [Step::Test, Step::Run] {
        directory(root, uid, false)?;
        directory(&run, uid, true)?;
        for entry in fs::read_dir(&run).map_err(|_| Denied)? {
            TrustedFile::open(entry.map_err(|_| Denied)?.path(), uid, Kind::Cache)?;
        }
        let mut cmd = Command::new(&core.path);
        cmd.env_clear().current_dir(&run);
        for key in ["HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "TMPDIR"] {
            cmd.env(key, &run);
        }
        if step == Step::Test {
            cmd.arg("-t");
        }
        cmd.arg("-d").arg(&run).args(["-f", "-"]);

        // The child's stdin is the original read-only descriptor. Its offsets
        // are shared across clones, so rewind after the completed test.
        let mut input = profile.file.try_clone().map_err(|_| Denied)?;
        input.rewind().map_err(|_| Denied)?;
        if generation()? != runs {
            return Err(Denied);
        }
        control::pf::ensure_clear(root, firewall)?;
        pairing.check()?;
        helper.check()?;
        plist.check()?;
        digest.check()?;
        profile.check()?;
        core.check()?;
        call(step, cmd, Some(input))?;
    }
    Ok(())
}

fn invoke(step: Step, mut cmd: Command, input: Option<File>) -> Result<(), Denied> {
    cmd.stdin(input.map_or_else(Stdio::null, Stdio::from))
        .stdout(Stdio::null())
        .stderr(Stdio::null());
    if step == Step::Run {
        let _ = cmd.exec();
        return Err(Denied);
    }
    let mut child = cmd.spawn().map_err(|_| Denied)?;
    let deadline = Instant::now() + Duration::from_secs(15);
    loop {
        match child.try_wait() {
            Ok(Some(status)) => return status.success().then_some(()).ok_or(Denied),
            Ok(None) if Instant::now() < deadline => std::thread::sleep(Duration::from_millis(10)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(Denied);
            }
        }
    }
}

#[cfg(test)]
#[path = "macos_tests.rs"]
mod tests;
