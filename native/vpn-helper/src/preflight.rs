// SPDX-License-Identifier: AGPL-3.0-only
//! One-shot check of a fixed synthetic profile by a pinned, supervised Mihomo.
#![forbid(unsafe_code)]

pub use crate::process::is_preflight as is_worker;
use crate::store::{checked, open_readonly};
use crate::{sha256, Denied, ProcessRuntime, ProfileStore, Revision, Runtime, KERNEL_PEER_CHECK};
use std::fs::{self, File, Metadata};
use std::io::{self, Read, Write};
use std::os::unix::fs::{MetadataExt, OpenOptionsExt};
use std::os::unix::net::UnixStream;
use std::path::Path;
use std::process::{Command, Stdio};
use std::time::Duration;

// vpn_devices.render_clash for the HTTP fixture from packaging/vpn_core_lab.py,
// with credentials omitted. No listeners, providers or filesystem references.
pub const PROFILE: &[u8] = include_bytes!("preflight.json");
pub const PIN: &str = "3def35689740cff0cab7af9a2947aac9230ee81b68dd0658f38d0273358cc302";
pub const CORE: &str = "mihomo";
const VERSION: &str = "v1.19.36";

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub(crate) enum Build {
    Standard,
    Compatible,
}

// Raw executable sizes and hashes, never archive pins or a caller-provided digest.
const RELEASES: [(&str, Build, u64, &str); 6] = [
    (
        "darwin-arm64",
        Build::Standard,
        62707602,
        "ab7097e9c93227b6f60db8640b3a5057d87e6120ccaaced8f3a4f2381569618d",
    ),
    (
        "darwin-amd64",
        Build::Standard,
        67137824,
        "a4b9f3608978cf383ec40ab542ffc0112e44e8ecf00ae7c61f57801040449506",
    ),
    (
        "darwin-amd64",
        Build::Compatible,
        67195168,
        "4bdfa50e6260f0a72618efc580674a3d9367bc81ee3d5ebba0ed02a4c400537f",
    ),
    (
        "linux-arm64",
        Build::Standard,
        63111294,
        "12cbf5bb870769a50ca876c75220569ccb415e2aac1c2a0c23c289a1a5c778f5",
    ),
    (
        "linux-amd64",
        Build::Standard,
        68096126,
        "63e07c9ba9de49c6f5433bfeb4690a4b79e7542f1c8f50f14d708b3399fbeff9",
    ),
    (
        "linux-amd64",
        Build::Compatible,
        68161662,
        "9c927c23d633c486dd22badbc093a7f4d1bf95460925e37a0c85cb7fb6efc169",
    ),
];

pub(crate) fn release(size: u64) -> Result<(Build, Revision), Denied> {
    #[cfg(all(target_os = "macos", target_arch = "x86_64"))]
    let translated = vpn_helper_peer::rosetta::is_translated();
    #[cfg(not(all(target_os = "macos", target_arch = "x86_64")))]
    let translated = None;
    release_for(
        std::env::consts::OS,
        std::env::consts::ARCH,
        translated,
        size,
    )
}

// Mihomo runs in its own process. Match vpn_distribution._target() even
// when the controller, worker or launchd helper itself runs under Rosetta.
fn release_for(
    os: &str,
    arch: &str,
    translated: Option<bool>,
    size: u64,
) -> Result<(Build, Revision), Denied> {
    let target = match (os, arch, translated) {
        ("macos", "x86_64", Some(true)) | ("macos", "aarch64", None) => "darwin-arm64",
        ("macos", "x86_64", Some(false)) => "darwin-amd64",
        ("linux", "x86_64", None) => "linux-amd64",
        ("linux", "aarch64", None) => "linux-arm64",
        _ => return Err(Denied),
    };
    // Size identifies one candidate only. Its exact SHA-256 is mandatory.
    let mut candidates = RELEASES
        .into_iter()
        .filter(|&(platform, _, bytes, _)| (platform, bytes) == (target, size));
    let (_, build, _, pin) = candidates.next().ok_or(Denied)?;
    if candidates.next().is_some() {
        return Err(Denied);
    }
    Ok((build, Revision::parse(pin)?))
}

// Keep the opened descriptor and reject replacement, link, mode and timestamp
// changes between inspection and either invocation. Trust the same UID and
// directory ancestors throughout, as for the profile store.
pub(crate) fn verify_file(
    path: &Path,
    file: &File,
    uid: u32,
    before: &Metadata,
) -> Result<(), Denied> {
    let held = checked(path, file, uid, before.mode() & 0o7777)?;
    if !held.is_file()
        || held.nlink() != 1
        || held.len() != before.len()
        || (held.dev(), held.ino()) != (before.dev(), before.ino())
        || (held.ctime(), held.ctime_nsec()) != (before.ctime(), before.ctime_nsec())
    {
        return Err(Denied);
    }
    Ok(())
}

/// The controller owns this disposable directory and cleans it after finish.
/// The original path never reaches a child or the command protocol.
pub fn stage(uid: u32, root: &Path, source: &Path) -> Result<ProcessRuntime, Denied> {
    let _private = ProfileStore::open(uid, root)?;
    if !source.is_absolute() {
        return Err(Denied);
    }
    let before = fs::symlink_metadata(source).map_err(|_| Denied)?;
    let mode = before.mode() & 0o7777;
    if !before.is_file() || !matches!(mode, 0o500 | 0o700) {
        return Err(Denied);
    }
    let input = open_readonly(source)?;
    let size = before.len();
    let verify = || verify_file(source, &input, uid, &before);
    verify()?;
    let (build, _) = release(size)?;
    let mut copy = File::options()
        .write(true)
        .create_new(true)
        .mode(0o500)
        .open(root.join(CORE))
        .map_err(|_| Denied)?;
    if io::copy(&mut (&input).take(size + 1), &mut copy).map_err(|_| Denied)? != size {
        return Err(Denied);
    }
    verify()?;
    let mut runtime = ProcessRuntime::new(Duration::from_secs(15))?;
    runtime.preflight = Some((root.to_owned(), build));
    Ok(runtime)
}

fn version_ok(bytes: &[u8]) -> bool {
    let Ok(line) = std::str::from_utf8(bytes) else {
        return false;
    };
    let mut words = line
        .lines()
        .next()
        .unwrap_or_default()
        .split_ascii_whitespace();
    words.next() == Some("Mihomo") && words.next() == Some("Meta") && words.next() == Some(VERSION)
}

/// Called only by the local CLI. Generic runtime users do not opt in implicitly.
pub fn serve_worker() -> Result<(), Denied> {
    let build = crate::process::preflight_build().ok_or(Denied)?;
    crate::process::serve(Worker(build))
}

struct Worker(Build);

impl Runtime for Worker {
    fn start(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        if snapshot != PROFILE || !sha256::matches(snapshot, Revision::parse(PIN)?) {
            return Err(Denied);
        }
        let root = std::env::current_dir().map_err(|_| Denied)?;
        let (local, _other) = UnixStream::pair().map_err(|_| Denied)?;
        let uid = KERNEL_PEER_CHECK(&local).ok_or(Denied)?;
        let _private = ProfileStore::open(uid, &root)?;
        let path = root.join(CORE);
        let before = fs::symlink_metadata(&path).map_err(|_| Denied)?;
        if !before.is_file() || before.mode() & 0o7777 != 0o500 {
            return Err(Denied);
        }
        let file = open_readonly(&path)?;
        let size = before.len();
        let verify = || verify_file(&path, &file, uid, &before);
        verify()?;
        let (build, pin) = release(size)?;
        if build != self.0 {
            return Err(Denied);
        }
        let mut bytes = vec![0; size as usize];
        (&file).read_exact(&mut bytes).map_err(|_| Denied)?;
        if !sha256::matches(&bytes, pin) {
            return Err(Denied);
        }
        drop(bytes);

        let command = || {
            let mut cmd = Command::new(&path);
            cmd.env_clear()
                .current_dir(&root)
                .stdin(Stdio::null())
                .stdout(Stdio::null())
                .stderr(Stdio::null());
            for key in ["HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "TMPDIR"] {
                cmd.env(key, &root);
            }
            cmd
        };
        verify()?;
        let mut version = command()
            .arg("-v")
            .stdout(Stdio::piped())
            .spawn()
            .map_err(|_| Denied)?;
        let mut line = Vec::new();
        let read = version
            .stdout
            .take()
            .ok_or(Denied)?
            .take(4097)
            .read_to_end(&mut line);
        if !version.wait().map_err(|_| Denied)?.success()
            || read.is_err()
            || line.len() > 4096
            || !version_ok(&line)
        {
            return Err(Denied);
        }
        verify()?;
        let mut child = command()
            .args(["-t", "-d"])
            .arg(&root)
            .args(["-f", "-"])
            .stdin(Stdio::piped())
            .spawn()
            .map_err(|_| Denied)?;
        let written = child.stdin.take().ok_or(Denied)?.write_all(snapshot);
        let status = child.wait().map_err(|_| Denied)?;
        if written.is_err() || !status.success() {
            return Err(Denied);
        }
        verify()
    }

    fn apply_profile(&mut self, _: &[u8]) -> Result<(), Denied> {
        Err(Denied)
    }

    fn stop(&mut self) -> Result<(), Denied> {
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_exact_native_sizes_select_a_pin_and_rosetta_remains_arm_only() {
        for (os, arch, translated, target) in [
            ("macos", "x86_64", Some(true), "darwin-arm64"),
            ("macos", "x86_64", Some(false), "darwin-amd64"),
            ("macos", "aarch64", None, "darwin-arm64"),
            ("linux", "x86_64", None, "linux-amd64"),
            ("linux", "aarch64", None, "linux-arm64"),
            ("macos", "x86_64", None, ""),
            ("macos", "x86", Some(true), ""),
            ("linux", "x86_64", Some(false), ""),
            ("other", "x86_64", Some(true), ""),
        ] {
            for (platform, build, size, hash) in RELEASES {
                let pick = |length| release_for(os, arch, translated, length);
                if target == platform {
                    let (selected, pin) = pick(size).unwrap();
                    assert_eq!(selected, build);
                    assert_eq!(pin.as_bytes(), hash.as_bytes());
                } else {
                    assert!(pick(size).is_err());
                }
                assert!(pick(size - 1).is_err());
                assert!(pick(size + 1).is_err());
            }
        }
    }

    #[test]
    fn release_pins_match_the_current_distribution_manifest() {
        let manifest = include_str!("../../../proxy_workbench/vpn-cores.json");
        let current = manifest.split("\"previous\"").next().unwrap();
        assert!(current.contains(&format!("\"version\": \"{VERSION}\"")));
        let (standard, compatible) = current.split_once("\"compatible\": {").unwrap();
        for (platform, build, size, hash) in RELEASES {
            let (section, suffix) = match build {
                Build::Standard => (standard, ""),
                Build::Compatible => (compatible, "-compatible"),
            };
            let (_, target) = section
                .split_once(&format!("\"{platform}{suffix}\": {{"))
                .unwrap();
            let entry = target.split_once('}').unwrap().0;
            assert!(entry.contains(&format!("\"size\": {size},")));
            assert!(entry.contains(&format!("\"sha256\": \"{hash}\"")));
        }
    }

    #[test]
    fn only_a_complete_pinned_version_token_on_the_first_line_is_accepted() {
        assert!(version_ok(
            b"Mihomo Meta v1.19.36 darwin arm64 with go\nUse tags: with_gvisor\n"
        ));
        for bad in [
            "Mihomo Meta v1.19.360",
            "Mihomo Meta v1.19.36-rc",
            "Mihomo Meta v1.19.35",
            "Other Meta v1.19.36",
            "error\nMihomo Meta v1.19.36",
            "Mihomo Meta\nv1.19.36",
        ] {
            assert!(!version_ok(bad.as_bytes()));
        }
    }

    #[test]
    fn worker_refuses_arbitrary_snapshots_and_reapplication() {
        assert!(sha256::matches(PROFILE, Revision::parse(PIN).unwrap()));
        for build in [Build::Standard, Build::Compatible] {
            let mut worker = Worker(build);
            assert_eq!(
                worker.start(b"proxy-providers: {x: {type: file, path: /tmp/x}}"),
                Err(Denied)
            );
            assert_eq!(worker.start(&[PROFILE, b"\n"].concat()), Err(Denied));
            assert_eq!(worker.apply_profile(PROFILE), Err(Denied));
        }
        assert_eq!(serve_worker(), Err(Denied));
    }
}
