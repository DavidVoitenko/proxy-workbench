// SPDX-License-Identifier: MIT
//! Controller-local approvals for disposable snapshots under one ordinary UID.
#![forbid(unsafe_code)]

use crate::{pair, process::MAX_PROFILE, sha256, Denied, Revision, Role, Runtime, Session};
use std::cell::Cell;
use std::collections::BTreeMap;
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
    file: File,
    pin: Revision,
    len: usize,
    revoked: Cell<bool>,
}

// Never reopen a snapshot by name. Check that the directory entry still names
// the retained descriptor, including after a read. Reject links and special bits.
fn checked(path: &Path, file: &File, uid: u32, mode: u32) -> Result<Metadata, Denied> {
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
            directory: File::open(root).map_err(|_| Denied)?,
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

    fn check_file(&self, id: &str, file: &File, len: usize) -> Result<(), Denied> {
        self.check_directory()?;
        let meta = checked(&self.root.join(id), file, self.uid, 0o600)?;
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
        self.check_file(id, &file, 0)?;
        file.write_all(bytes).map_err(|_| Denied)?;
        self.check_file(id, &file, bytes.len())?;
        self.profiles.insert(
            id.to_owned(),
            Profile {
                file,
                pin,
                len: bytes.len(),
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
        let (id, profile) = self.profiles.get_key_value(id).ok_or(Denied)?;
        if profile.revoked.get() || profile.pin != pin {
            return Err(Denied);
        }
        let load = move || {
            if profile.revoked.get() {
                return Err(Denied);
            }
            self.check_file(id, &profile.file, profile.len)?;
            let mut bytes = vec![0; profile.len];
            profile
                .file
                .read_exact_at(&mut bytes, 0)
                .map_err(|_| Denied)?;
            self.check_file(id, &profile.file, profile.len)?;
            Ok(bytes)
        };
        Ok(Session::new(self.uid, role, pin, load, runtime))
    }
}
