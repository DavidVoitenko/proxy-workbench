// SPDX-License-Identifier: AGPL-3.0-only
//! A descriptor inherited from outside Rust can also be a datagram socket.
//! Such a pair may report peer credentials but has no reliable EOF on close.

use std::os::unix::net::UnixStream;

/// Require SOCK_STREAM for a silent lifetime or confirmation channel.
pub fn is_stream(socket: &UnixStream) -> bool {
    #[cfg(any(target_os = "linux", target_os = "macos"))]
    if super::SUPPORTED {
        use std::os::fd::AsRawFd;
        use std::os::raw::{c_int, c_void};

        #[cfg(target_os = "macos")]
        let (level, option) = (0xffff, 0x1008); // SOL_SOCKET, SO_TYPE
        #[cfg(target_os = "linux")]
        let (level, option) = (1, 3); // asm-generic on supported targets
        const SOCK_STREAM: c_int = 1;

        unsafe extern "C" {
            fn getsockopt(
                socket: c_int,
                level: c_int,
                name: c_int,
                value: *mut c_void,
                len: *mut u32,
            ) -> c_int;
        }

        let mut kind: c_int = 0;
        let expected = std::mem::size_of::<c_int>() as u32;
        let mut len = expected;
        // SAFETY: socket remains borrowed for the call. The kernel writes at
        // most len bytes into kind and retains neither pointer. Both platforms
        // use u32 socklen_t and return a C int for SO_TYPE.
        let rc = unsafe {
            getsockopt(
                socket.as_raw_fd(),
                level,
                option,
                (&mut kind as *mut c_int).cast(),
                &mut len,
            )
        };
        return rc == 0 && len == expected && kind == SOCK_STREAM;
    }
    let _ = socket;
    false
}
