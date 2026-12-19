// SPDX-License-Identifier: MIT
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
const VERSION: &str = "v1.19.35";

// Raw executable sizes and hashes, never archive pins or a caller-provided digest.
const RELEASES: [(&str, &str, u64, &str); 4] = [
    (
        "darwin",
        "arm64",
        56733090,
        "059cdc6ea7b10b4fdbf61be6541160a833a095f53ba1618aec3363a8c37c0f05",
    ),
    (
        "darwin",
        "amd64",
        60832800,
        "83649fde02efe951e6256e67b657ee69784984480fe9c98710fc599a2ece1c7d",
    ),
    (
        "linux",
        "arm64",
        57344126,
        "482a2c247334e892356598d956d492067d100cc7cc874145b0e0c96e4529db13",
    ),
    (
        "linux",
        "amd64",
        61939838,
        "0f3f476f9d3ae85bc8f95fe397af7ab822a1c4548a66a2e60d5de176d0c92f4a",
    ),
];

pub(crate) fn release() -> Result<(u64, Revision), Denied> {
    #[cfg(all(target_os = "macos", target_arch = "x86_64"))]
    let translated = vpn_helper_peer::rosetta::is_translated();
    #[cfg(not(all(target_os = "macos", target_arch = "x86_64")))]
    let translated = None;
    release_for(std::env::consts::OS, std::env::consts::ARCH, translated)
}

// Mihomo runs in its own process. Match vpn_distribution._target() even
// when the controller, worker or launchd helper itself runs under Rosetta.
fn release_for(os: &str, arch: &str, translated: Option<bool>) -> Result<(u64, Revision), Denied> {
    let (os, arch) = match (os, arch, translated) {
        ("macos", "x86_64", Some(true)) | ("macos", "aarch64", None) => ("darwin", "arm64"),
        ("macos", "x86_64", Some(false)) => ("darwin", "amd64"),
        ("linux", "x86_64", None) => ("linux", "amd64"),
        ("linux", "aarch64", None) => ("linux", "arm64"),
        _ => return Err(Denied),
    };
    let (_, _, size, pin) = RELEASES
        .into_iter()
        .find(|&(system, cpu, _, _)| (system, cpu) == (os, arch))
        .ok_or(Denied)?;
    Ok((size, Revision::parse(pin)?))
}

// Keep the opened descriptor and reject replacement, link, mode and timestamp
// changes between inspection and either invocation. Trust the same UID and
// directory ancestors throughout, as for the profile store.
pub(crate) fn verify_file(
    path: &Path,
    file: &File,
    uid: u32,
    before: &Metadata,
    size: u64,
) -> Result<(), Denied> {
    let held = checked(path, file, uid, before.mode() & 0o7777)?;
    if !held.is_file()
        || held.nlink() != 1
        || held.len() != size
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
    let (size, _) = release()?;
    let _private = ProfileStore::open(uid, root)?;
    if !source.is_absolute() {
        return Err(Denied);
    }
    let before = fs::symlink_metadata(source).map_err(|_| Denied)?;
    let mode = before.mode() & 0o7777;
    if !before.is_file() || before.len() != size || !matches!(mode, 0o500 | 0o700) {
        return Err(Denied);
    }
    let input = open_readonly(source)?;
    let verify = || verify_file(source, &input, uid, &before, size);
    verify()?;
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
    runtime.preflight_dir = Some(root.to_owned());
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
    if !is_worker() {
        return Err(Denied);
    }
    crate::process::serve(Worker)
}

struct Worker;

impl Runtime for Worker {
    fn start(&mut self, snapshot: &[u8]) -> Result<(), Denied> {
        if snapshot != PROFILE || !sha256::matches(snapshot, Revision::parse(PIN)?) {
            return Err(Denied);
        }
        let (size, pin) = release()?;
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
        let verify = || verify_file(&path, &file, uid, &before, size);
        verify()?;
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
    fn only_translated_macos_x86_64_changes_the_core_pin_and_size() {
        for (os, arch, translated, target, cpu) in [
            ("macos", "x86_64", Some(true), "darwin", "arm64"),
            ("macos", "x86_64", Some(false), "darwin", "amd64"),
            ("macos", "aarch64", None, "darwin", "arm64"),
            ("linux", "x86_64", None, "linux", "amd64"),
            ("linux", "aarch64", None, "linux", "arm64"),
        ] {
            let (size, pin) = release_for(os, arch, translated).unwrap();
            assert!(RELEASES.contains(&(
                target,
                cpu,
                size,
                std::str::from_utf8(pin.as_bytes()).unwrap()
            )));
        }
        assert!(release_for("macos", "x86_64", None).is_err());
        assert!(release_for("macos", "x86", Some(true)).is_err());
        assert!(release_for("other", "x86_64", Some(true)).is_err());
    }

    #[test]
    fn release_pins_match_the_current_distribution_manifest() {
        let manifest = include_str!("../../../proxy_workbench/vpn-cores.json");
        let current = manifest.split("\"previous\"").next().unwrap();
        assert!(current.contains(&format!("\"version\": \"{VERSION}\"")));
        for (os, arch, size, hash) in RELEASES {
            let (_, target) = current.split_once(&format!("\"{os}-{arch}\": {{")).unwrap();
            let entry = target.split_once('}').unwrap().0;
            assert!(entry.contains(&format!("\"size\": {size},")));
            assert!(entry.contains(&format!("\"sha256\": \"{hash}\"")));
        }
    }

    #[test]
    fn only_a_complete_pinned_version_token_on_the_first_line_is_accepted() {
        assert!(version_ok(
            b"Mihomo Meta v1.19.35 darwin arm64 with go\nUse tags: with_gvisor\n"
        ));
        for bad in [
            "Mihomo Meta v1.19.350",
            "Mihomo Meta v1.19.35-rc",
            "Mihomo Meta v1.19.34",
            "Other Meta v1.19.35",
            "error\nMihomo Meta v1.19.35",
            "Mihomo Meta\nv1.19.35",
        ] {
            assert!(!version_ok(bad.as_bytes()));
        }
    }

    #[test]
    fn worker_refuses_arbitrary_snapshots_and_reapplication() {
        assert!(sha256::matches(PROFILE, Revision::parse(PIN).unwrap()));
        assert_eq!(
            Worker.start(b"proxy-providers: {x: {type: file, path: /tmp/x}}"),
            Err(Denied)
        );
        assert_eq!(Worker.start(&[PROFILE, b"\n"].concat()), Err(Denied));
        assert_eq!(Worker.apply_profile(PROFILE), Err(Denied));
        assert_eq!(serve_worker(), Err(Denied));
    }
}
