// SPDX-License-Identifier: AGPL-3.0-only
//! Read-only Darwin translation status for the current process.

use std::mem::size_of;
use std::os::raw::{c_char, c_int, c_void};

// <sys/sysctl.h>
unsafe extern "C" {
    fn sysctlbyname(
        name: *const c_char,
        oldp: *mut c_void,
        oldlenp: *mut usize,
        newp: *mut c_void,
        newlen: usize,
    ) -> c_int;
}

/// Whether this process runs under Rosetta, or `None` if indeterminate.
pub fn is_translated() -> Option<bool> {
    let mut flag: c_int = -1;
    let mut len = size_of::<c_int>();
    // SAFETY: The name is NUL-terminated. Both writable locals stay alive
    // for the call, len bounds the output and the null input requests a read.
    let status = unsafe {
        sysctlbyname(
            c"sysctl.proc_translated".as_ptr(),
            (&mut flag as *mut c_int).cast(),
            &mut len,
            std::ptr::null_mut(),
            0,
        )
    };
    let errno = std::io::Error::last_os_error().raw_os_error();
    decode(status, errno, len, flag)
}

fn decode(status: c_int, errno: Option<c_int>, len: usize, flag: c_int) -> Option<bool> {
    const ENOENT: c_int = 2; // Darwin <sys/errno.h>
    match status {
        // Intel systems predating this key report ENOENT.
        -1 if errno == Some(ENOENT) => Some(false),
        0 if len == size_of::<c_int>() && matches!(flag, 0 | 1) => Some(flag == 1),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_a_complete_flag_or_a_missing_key_is_decisive() {
        let len = size_of::<c_int>();
        assert_eq!(decode(0, None, len, 1), Some(true));
        assert_eq!(decode(0, None, len, 0), Some(false));
        assert_eq!(decode(-1, Some(2), len, -1), Some(false));
        assert_eq!(decode(-1, Some(1), len, 1), None);
        assert_eq!(decode(-1, None, len, 0), None);
        assert_eq!(decode(1, Some(2), len, 0), None);
        // A stale errno cannot make a malformed successful reply valid.
        for (size, flag) in [(0, 0), (len - 1, 1), (len + 1, 0), (len, -1), (len, 2)] {
            assert_eq!(decode(0, Some(2), size, flag), None);
        }
    }
}
