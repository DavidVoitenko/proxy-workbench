// SPDX-License-Identifier: AGPL-3.0-only
//! Kernel-reported peer UID and private worker process supervision.
//!
//! Peer identity interface:
//!
//! ```text
//! pub const SUPPORTED: bool;
//! pub fn peer_uid(stream: &std::os::unix::net::UnixStream) -> Option<u32>;
//! ```
//!
//! `peer_uid` has the `vpn_helper::PeerCheck` signature. It never reads or
//! writes stream data and never consults the client's payload. It returns
//! `Some(uid)` only when the kernel reports the effective UID of the peer for
//! this exact socket, and `None` on every error, short answer, sentinel value
//! or unsupported platform (fail closed).
//!
//! Why a separate crate: stable `UnixStream::peer_cred` is still unstable
//! (E0658 on Rust 1.99.1), and the parent crate keeps `#![forbid(unsafe_code)]`.
//! This seam holds the platform calls, including one UID lookup per platform,
//! declared by hand from the system headers instead of depending on `libc`, so
//! that a fresh build needs no network and no cached crates. Each declaration
//! below was checked against the `libc` 0.2.189 definitions.
//!
//! Platforms:
//! * macOS: `getpeereid(2)`; `uid_t` and `gid_t` are `u32`.
//! * Linux on x86, x86_64, arm, aarch64, riscv64 and loongarch64:
//!   `getsockopt(SOL_SOCKET = 1, SO_PEERCRED = 17)` into `struct ucred`.
//!   MIPS, PowerPC and SPARC use different constants and are not enabled.
//! * Everything else, including Android and the BSDs: always `None`.
//!
//! Both kernels record the credentials when the connection is made
//! (`connect` or `socketpair`), not when this function runs. See
//! `docs/development/vpn-helper.md` for what that does and does not prove.
#![cfg(unix)]
#![deny(unsafe_op_in_unsafe_fn, missing_docs)]
#![warn(clippy::undocumented_unsafe_blocks)]

use std::os::unix::net::UnixStream;

pub mod group;
#[cfg(target_os = "macos")]
pub mod launchd;
#[cfg(target_os = "macos")]
pub mod rosetta;
mod stream;
pub use stream::is_stream;

/// Whether this build can ask the kernel for a peer UID at all.
/// When `false`, [`peer_uid`] always returns `None`.
pub const SUPPORTED: bool = imp::SUPPORTED;

/// Effective UID of the peer process recorded by the kernel for this
/// connected stream, or `None` if it cannot be established with certainty.
pub fn peer_uid(stream: &UnixStream) -> Option<u32> {
    let uid = imp::peer_uid(stream)?;
    // (uid_t)-1 is "no identity" on both kernels: never a real principal.
    (uid != u32::MAX).then_some(uid)
}

#[cfg(target_os = "macos")]
mod imp {
    use std::os::fd::{AsFd, AsRawFd};
    use std::os::raw::c_int;
    use std::os::unix::net::UnixStream;

    pub const SUPPORTED: bool = true;

    unsafe extern "C" {
        // <unistd.h>: int getpeereid(int, uid_t *, gid_t *);
        fn getpeereid(socket: c_int, euid: *mut u32, egid: *mut u32) -> c_int;
    }

    pub fn peer_uid(stream: &UnixStream) -> Option<u32> {
        let fd = stream.as_fd();
        let mut uid = u32::MAX;
        let mut gid = u32::MAX;
        // SAFETY: `fd` is borrowed from `stream`, so the descriptor stays open
        // for the duration of the call. Both out-pointers refer to distinct,
        // aligned, writable `u32` locals, matching `uid_t`/`gid_t` on Darwin.
        // The function does not retain the pointers after it returns.
        let rc = unsafe { getpeereid(fd.as_raw_fd(), &mut uid, &mut gid) };
        (rc == 0).then_some(uid)
    }
}

#[cfg(all(
    target_os = "linux",
    any(
        target_arch = "x86",
        target_arch = "x86_64",
        target_arch = "arm",
        target_arch = "aarch64",
        target_arch = "riscv64",
        target_arch = "loongarch64"
    )
))]
mod imp {
    use std::mem::size_of;
    use std::os::fd::{AsFd, AsRawFd};
    use std::os::raw::{c_int, c_void};
    use std::os::unix::net::UnixStream;

    pub const SUPPORTED: bool = true;

    // asm-generic/socket.h, used by every architecture enabled above.
    const SOL_SOCKET: c_int = 1;
    const SO_PEERCRED: c_int = 17;

    // <sys/socket.h>: struct ucred { pid_t pid; uid_t uid; gid_t gid; };
    #[repr(C)]
    #[allow(dead_code)] // pid and gid are written by the kernel, never trusted.
    struct Ucred {
        pid: i32,
        uid: u32,
        gid: u32,
    }

    unsafe extern "C" {
        // int getsockopt(int, int, int, void *, socklen_t *); socklen_t = u32.
        fn getsockopt(
            socket: c_int,
            level: c_int,
            name: c_int,
            value: *mut c_void,
            len: *mut u32,
        ) -> c_int;
    }

    pub fn peer_uid(stream: &UnixStream) -> Option<u32> {
        let fd = stream.as_fd();
        let mut cred = Ucred {
            pid: 0,
            uid: u32::MAX,
            gid: u32::MAX,
        };
        let expected = u32::try_from(size_of::<Ucred>()).ok()?;
        let mut len = expected;
        // SAFETY: `fd` is borrowed from `stream` and stays open for the call.
        // `cred` is a `repr(C)` value of exactly `len` bytes; the kernel writes
        // at most `len` bytes into it and stores the written size in `len`.
        // Every bit pattern is valid for its integer fields. Neither pointer is
        // retained after the call.
        let rc = unsafe {
            getsockopt(
                fd.as_raw_fd(),
                SOL_SOCKET,
                SO_PEERCRED,
                (&mut cred as *mut Ucred).cast::<c_void>(),
                &mut len,
            )
        };
        (rc == 0 && len == expected).then_some(cred.uid)
    }
}

#[cfg(not(any(
    target_os = "macos",
    all(
        target_os = "linux",
        any(
            target_arch = "x86",
            target_arch = "x86_64",
            target_arch = "arm",
            target_arch = "aarch64",
            target_arch = "riscv64",
            target_arch = "loongarch64"
        )
    )
)))]
mod imp {
    use std::os::unix::net::UnixStream;

    pub const SUPPORTED: bool = false;

    pub fn peer_uid(_: &UnixStream) -> Option<u32> {
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs::File;
    use std::io::{Read, Write};
    use std::os::fd::OwnedFd;
    use std::os::unix::fs::MetadataExt;
    use std::os::unix::net::UnixDatagram;

    /// Owner of a file this process just created: the kernel's effective UID,
    /// obtained without any foreign call.
    fn own_uid() -> u32 {
        let dir = std::env::temp_dir().join(format!("vpn-helper-peer-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("owner");
        File::create(&path).unwrap();
        let uid = std::fs::metadata(&path).unwrap().uid();
        std::fs::remove_file(&path).unwrap();
        std::fs::remove_dir(&dir).unwrap();
        uid
    }

    #[test]
    fn both_ends_of_a_real_pair_report_this_process() {
        let (a, b) = UnixStream::pair().unwrap();
        if SUPPORTED {
            let uid = own_uid();
            assert_eq!(peer_uid(&a), Some(uid));
            assert_eq!(peer_uid(&b), Some(uid));
        } else {
            assert_eq!(peer_uid(&a), None);
        }
    }

    #[test]
    fn reads_no_stream_data() {
        let (mut client, server) = UnixStream::pair().unwrap();
        client.write_all(b"uid=0").unwrap();
        let _ = peer_uid(&server);
        let mut buf = [0; 5];
        (&server).read_exact(&mut buf).unwrap();
        assert_eq!(&buf, b"uid=0");
    }

    #[test]
    fn unconnected_socket_and_non_socket_fail_closed() {
        let unconnected = UnixStream::from(OwnedFd::from(UnixDatagram::unbound().unwrap()));
        assert_eq!(peer_uid(&unconnected), None);
        let file = UnixStream::from(OwnedFd::from(File::open("/dev/null").unwrap()));
        assert_eq!(peer_uid(&file), None);
    }
}
