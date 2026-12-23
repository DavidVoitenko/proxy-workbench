// SPDX-License-Identifier: AGPL-3.0-only
//! Local controller and separate macOS launchd entry point.
#![forbid(unsafe_code)]
#![cfg(unix)]

mod local;

use std::path::Path;
use vpn_helper::Revision;

fn main() -> Result<(), &'static str> {
    if vpn_helper::preflight::is_worker() {
        return vpn_helper::preflight::serve_worker().map_err(|_| "worker failed");
    }
    if vpn_helper::is_worker() {
        return local::run(false, None, None);
    }
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    match args.as_slice() {
        #[cfg(target_os = "macos")]
        [cmd] if cmd == "macos-service" => vpn_helper::macos_service().map_err(|_| "service refused"),
        #[cfg(target_os = "macos")]
        [cmd, rest @ ..] if cmd == "macos-control" => vpn_helper::macos_control(rest),
        [cmd] if cmd == "local" => local::run(false, None, None),
        [cmd, flag, path] if cmd == "local" && flag == "--preflight" => {
            local::run(false, None, Some(Path::new(path)))
        }
        [cmd, owner] if cmd == "local" && owner == "--owner-stdin" => local::run(true, None, None),
        [cmd, owner, profile, path, sha, pin]
            if cmd == "local"
                && owner == "--owner-stdin"
                && profile == "--profile"
                && sha == "--sha256" =>
        {
            let pin =
                Revision::parse(pin.to_str().ok_or("invalid pin")?).map_err(|_| "invalid pin")?;
            local::run(true, Some((Path::new(path), pin)), None)
        }
        _ => Err("usage: vpn-helper local [--preflight CORE | --owner-stdin [--profile PATH --sha256 HEX]]"),
    }
}
