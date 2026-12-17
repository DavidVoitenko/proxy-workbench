// SPDX-License-Identifier: MIT
//! Local controller for one built-in, disposable snapshot.
#![forbid(unsafe_code)]
#![cfg(unix)]

mod local;

fn main() -> Result<(), &'static str> {
    if vpn_helper::is_worker() || std::env::args_os().skip(1).eq(["local"]) {
        local::run(false)
    } else if std::env::args_os().skip(1).eq(["local", "--owner-stdin"]) {
        local::run(true)
    } else {
        Err("usage: vpn-helper local [--owner-stdin]")
    }
}
