// SPDX-License-Identifier: AGPL-3.0-only
//! Controller-local approvals for private snapshots under one ordinary UID.
#![forbid(unsafe_code)]

use crate::{pair, process::MAX_PROFILE, sha256, Denied, Revision, Role, Runtime, Session};
use std::cell::Cell;
use std::collections::BTreeMap;
use std::ffi::{OsStr, OsString};
use std::fs::{self, File, Metadata};
use std::io::Write;
use std::os::unix::fs::{FileExt, MetadataExt, OpenOptionsExt};
use std::os::unix::net::UnixStream;
use std::path::{Path, PathBuf};

/// The controller supplies an existing, private directory under trusted parents.
/// Opening a directory never imports approvals from files already present.
pub struct ProfileStore {
    uid: u32,
    root: PathBuf,
    directory: File,
    profiles: BTreeMap<String, Profile>,
}

type ProfileRead = Result<Vec<u8>, Denied>;

struct Profile {
    name: OsString,
    file: File,
    pin: Revision,
    len: usize,
    revoked: Cell<bool>,
}

// Never reopen a snapshot by name. Check that the directory entry still names
// the retained descriptor, including after a read. Reject links and special bits.
pub(crate) fn checked(path: &Path, file: &File, uid: u32, mode: u32) -> Result<Metadata, Denied> {
    let named = fs::symlink_metadata(path).map_err(|_| Denied)?;
    let held = file.metadata().map_err(|_| Denied)?;
    if (named.dev(), named.ino()) != (held.dev(), held.ino())
        || held.uid() != uid
        || held.mode() & 0o7777 != mode
    {
        return Err(Denied);
    }
    Ok(held)
}

// O_NONBLOCK | O_NOFOLLOW from the target fcntl headers. A substituted
// FIFO must not stall admission and the final link must never be followed.
#[cfg(target_os = "macos")]
const READ_FLAGS: i32 = 0x4 | 0x100;
#[cfg(all(target_os = "linux", any(target_arch = "arm", target_arch = "aarch64")))]
const READ_FLAGS: i32 = 0x800 | 0x8000;
#[cfg(all(
    target_os = "linux",
    not(any(target_arch = "arm", target_arch = "aarch64"))
))]
const READ_FLAGS: i32 = 0x800 | 0x20000;
// Unsupported platforms fail pair::check_pair before opening a directory.
#[cfg(not(any(target_os = "linux", target_os = "macos")))]
const READ_FLAGS: i32 = 0;

pub(crate) fn open_readonly(path: &Path) -> Result<File, Denied> {
    File::options()
        .read(true)
        .custom_flags(READ_FLAGS)
        .open(path)
        .map_err(|_| Denied)
}

impl ProfileStore {
    /// Bind the owner to this process's kernel identity, as for command pairs.
    pub fn open(uid: u32, root: &Path) -> Result<Self, Denied> {
        let (local, _peer) = UnixStream::pair().map_err(|_| Denied)?;
        pair::check_pair(&local, uid)?;
        if !root.is_absolute() || !fs::symlink_metadata(root).map_err(|_| Denied)?.is_dir() {
            return Err(Denied);
        }
        let store = Self {
            uid,
            root: root.to_owned(),
            directory: open_readonly(root)?,
            profiles: BTreeMap::new(),
        };
        store.check_directory()?;
        Ok(store)
    }

    fn check_directory(&self) -> Result<(), Denied> {
        if !checked(&self.root, &self.directory, self.uid, 0o700)?.is_dir() {
            return Err(Denied);
        }
        Ok(())
    }

    fn check_file(&self, name: &OsStr, file: &File, len: usize) -> Result<(), Denied> {
        self.check_directory()?;
        let meta = checked(&self.root.join(name), file, self.uid, 0o600)?;
        if !meta.is_file() || meta.nlink() != 1 || meta.len() != len as u64 {
            return Err(Denied);
        }
        Ok(())
    }

    /// Register only after independent local review. The stable ID has the
    /// same hex syntax as a revision but carries no authority on its own.
    pub fn register(&mut self, id: &str, pin: Revision, bytes: &[u8]) -> Result<(), Denied> {
        Revision::parse(id)?;
        if self.profiles.contains_key(id)
            || !(1..=MAX_PROFILE).contains(&bytes.len())
            || !sha256::matches(bytes, pin)
        {
            return Err(Denied);
        }
        self.check_directory()?;
        let mut file = File::options()
            .read(true)
            .write(true)
            .create_new(true)
            .mode(0o600)
            .open(self.root.join(id))
            .map_err(|_| Denied)?;
        self.check_file(OsStr::new(id), &file, 0)?;
        file.write_all(bytes).map_err(|_| Denied)?;
        self.check_file(OsStr::new(id), &file, bytes.len())?;
        self.profiles.insert(
            id.to_owned(),
            Profile {
                name: id.into(),
                file,
                pin,
                len: bytes.len(),
                revoked: Cell::new(false),
            },
        );
        Ok(())
    }

    /// Bind one reviewed file already in this private directory, read-only.
    /// No bytes are loaded until the session confirms Start or ApplyProfile.
    /// Each such operation independently verifies the approved digest.
    pub fn bind_file(&mut self, id: &str, pin: Revision, name: &OsStr) -> Result<(), Denied> {
        Revision::parse(id)?;
        if self.profiles.contains_key(id) || Path::new(name).file_name() != Some(name) {
            return Err(Denied);
        }
        self.check_directory()?;
        let path = self.root.join(name);
        let meta = fs::symlink_metadata(&path).map_err(|_| Denied)?;
        if !meta.is_file() || !(1..=MAX_PROFILE as u64).contains(&meta.len()) {
            return Err(Denied);
        }
        let file = open_readonly(&path)?;
        let len = meta.len() as usize;
        self.check_file(name, &file, len)?;
        self.profiles.insert(
            id.to_owned(),
            Profile {
                name: name.to_owned(),
                file,
                pin,
                len,
                revoked: Cell::new(false),
            },
        );
        Ok(())
    }

    /// Refuse future starts and applies even in already bound sessions.
    /// Finish active sessions separately to stop a running worker immediately.
    pub fn revoke(&self, id: &str) -> Result<(), Denied> {
        self.profiles.get(id).ok_or(Denied)?.revoked.set(true);
        Ok(())
    }

    /// Only Session can deliver bytes to a runtime. It checks the SHA-256
    /// of the exact buffer after admission on every Start and ApplyProfile.
    pub fn session<R: Runtime>(
        &self,
        id: &str,
        pin: Revision,
        role: Role,
        runtime: R,
    ) -> Result<Session<R, impl FnMut() -> ProfileRead + '_>, Denied> {
        let profile = self.profiles.get(id).ok_or(Denied)?;
        if profile.revoked.get() || profile.pin != pin {
            return Err(Denied);
        }
        let load = move || {
            if profile.revoked.get() {
                return Err(Denied);
            }
            self.check_file(&profile.name, &profile.file, profile.len)?;
            let mut bytes = vec![0; profile.len];
            profile
                .file
                .read_exact_at(&mut bytes, 0)
                .map_err(|_| Denied)?;
            self.check_file(&profile.name, &profile.file, profile.len)?;
            Ok(bytes)
        };
        Ok(Session::new(self.uid, role, pin, load, runtime))
    }
}
