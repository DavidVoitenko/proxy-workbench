// SPDX-License-Identifier: AGPL-3.0-only
//! Compatibility entry point for the one-shot local session.
#![forbid(unsafe_code)]
#![cfg(unix)]

#[path = "../src/local.rs"]
mod local;

fn main() -> Result<(), &'static str> {
    local::run(false, None, None)
}
