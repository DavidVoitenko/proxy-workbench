// SPDX-License-Identifier: AGPL-3.0-only
#![forbid(unsafe_code)]
#![cfg(unix)]

use std::process::{Command, Stdio};

#[test]
fn service_rejects_direct_invocation_and_any_options_without_echoing_input() {
    for args in [
        &["macos-service"][..],
        &["macos-service", "--profile", "private-test-value"],
        &["macos-service", "--owner-stdin"],
        &["macos-service", "local"],
    ] {
        let output = Command::new(env!("CARGO_BIN_EXE_vpn-helper"))
            .args(args)
            .stdin(Stdio::null())
            .output()
            .unwrap();
        assert!(!output.status.success());
        assert!(output.stdout.is_empty());
        assert!(!String::from_utf8_lossy(&output.stderr).contains("private-test-value"));
        if cfg!(target_os = "macos") && args.len() == 1 {
            assert_eq!(output.stderr, b"Error: \"service refused\"\n");
        }
    }
}
