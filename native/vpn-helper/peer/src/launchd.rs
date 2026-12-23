// SPDX-License-Identifier: AGPL-3.0-only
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

// Darwin <libproc.h> and <sys/proc_info.h>, 64-bit ABI. Require the exact
// socket_fdinfo byte count before decoding any of the fixed-width fields.
unsafe extern "C" {
    fn proc_pidinfo(pid: c_int, flavor: c_int, arg: u64, buf: *mut c_void, len: c_int) -> c_int;
    fn proc_pidfdinfo(pid: c_int, fd: c_int, flavor: c_int, buf: *mut c_void, len: c_int) -> c_int;
}

/// Find the one connected utun kernel control held by this process.
/// A truncated descriptor list, ambiguous sockets or inspection error denies.
pub fn utun(pid: i32) -> Option<u32> {
    const PROC_PIDLISTFDS: i32 = 1;
    const PROC_PIDFDSOCKETINFO: i32 = 3;
    const PROX_FDTYPE_SOCKET: i32 = 2;
    let mut list = vec![[0_i32; 2]; 4096]; // proc_fdinfo (fd, type)
    let size = std::mem::size_of_val(list.as_slice()) as i32;
    // SAFETY: list owns size writable bytes, and the query retains no pointer.
    let used = unsafe { proc_pidinfo(pid, PROC_PIDLISTFDS, 0, list.as_mut_ptr().cast(), size) };
    if used <= 0 || used >= size || used % 8 != 0 {
        return None;
    }
    let mut result = None;
    for &[fd, kind] in &list[..used as usize / 8] {
        if kind != PROX_FDTYPE_SOCKET {
            continue;
        }
        let mut info = [0_u64; 99]; // 792 bytes, aligned for socket_fdinfo
        let len = std::mem::size_of_val(&info) as i32;
        // SAFETY: info owns len writable bytes for the duration of this call.
        let n =
            unsafe { proc_pidfdinfo(pid, fd, PROC_PIDFDSOCKETINFO, info.as_mut_ptr().cast(), len) };
        if n != len {
            return None;
        }
        let bytes = info.map(u64::to_ne_bytes);
        let b = bytes.as_flattened();
        // psi.soi_kind == SOCKINFO_KERN_CTL, then kcsi_name and kcsi_unit.
        if b[256..260] == 6_u32.to_ne_bytes()
            && b[288..].starts_with(b"com.apple.net.utun_control\0")
        {
            let unit = u32::from_ne_bytes(b[284..288].try_into().ok()?);
            if result.replace(unit.checked_sub(1)?).is_some() {
                return None;
            }
        }
    }
    result
}
