// SPDX-License-Identifier: MIT
//! Read-only Darwin process credentials and descriptor ACL checks for launchd.

use std::fs::File;
use std::os::fd::AsRawFd;
use std::os::raw::{c_int, c_void};

// <unistd.h>, <sys/acl.h>. Darwin uid_t is uint32_t, pid_t is int32_t.
unsafe extern "C" {
    fn getuid() -> u32;
    fn geteuid() -> u32;
    fn getppid() -> i32;
    fn acl_get_fd_np(fd: c_int, kind: c_int) -> *mut c_void;
    fn acl_free(acl: *mut c_void) -> c_int;
}

/// Return the real UID, effective UID and parent process ID.
pub fn identity() -> (u32, u32, i32) {
    // SAFETY: These three process queries have no arguments or preconditions.
    unsafe { (getuid(), geteuid(), getppid()) }
}

/// Only accept mode-based permissions. Even a read grant could expose secrets.
pub fn no_extended_acl(file: &File) -> bool {
    const ACL_TYPE_EXTENDED: c_int = 0x100;
    // SAFETY: The file stays open across the query. A non-null result is
    // owned by us and released exactly once below.
    let acl = unsafe { acl_get_fd_np(file.as_raw_fd(), ACL_TYPE_EXTENDED) };
    if acl.is_null() {
        // On this open descriptor ENOENT means there is no extended ACL.
        return std::io::Error::last_os_error().kind() == std::io::ErrorKind::NotFound;
    }
    // SAFETY: Non-null owned value returned by acl_get_fd_np above.
    unsafe { acl_free(acl) };
    false
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::fs::MetadataExt;

    #[test]
    fn process_and_mode_only_descriptor() {
        let path = std::env::temp_dir().join(format!("helper-mode-{}", std::process::id()));
        let f = File::create_new(&path).unwrap();
        let (_, effective, parent) = identity();
        let mode_only = no_extended_acl(&f);
        std::fs::remove_file(path).unwrap();
        assert_eq!(f.metadata().unwrap().uid(), effective);
        assert!(parent > 0);
        assert!(mode_only);
    }
}
