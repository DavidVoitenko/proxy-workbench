// SPDX-License-Identifier: MIT
//! Local controller for a disposable fixture or one owner-approved file.
#![forbid(unsafe_code)]
#![cfg(unix)]

mod local;

use std::path::Path;
use vpn_helper::Revision;

fn main() -> Result<(), &'static str> {
    if vpn_helper::is_worker() {
        return local::run(false, None);
    }
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    match args.as_slice() {
        [cmd] if cmd == "local" => local::run(false, None),
        [cmd, owner] if cmd == "local" && owner == "--owner-stdin" => local::run(true, None),
        [cmd, owner, profile, path, sha, pin]
            if cmd == "local"
                && owner == "--owner-stdin"
                && profile == "--profile"
                && sha == "--sha256" =>
        {
            let pin =
                Revision::parse(pin.to_str().ok_or("invalid pin")?).map_err(|_| "invalid pin")?;
            local::run(true, Some((Path::new(path), pin)))
        }
        _ => Err("usage: vpn-helper local [--owner-stdin [--profile PATH --sha256 HEX]]"),
    }
}
