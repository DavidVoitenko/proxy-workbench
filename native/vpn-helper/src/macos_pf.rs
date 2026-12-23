// SPDX-License-Identifier: AGPL-3.0-only
//! Optional administrator-operated filter. Never enable PF or load root rules.
#![forbid(unsafe_code)]
use super::*;
use std::io::{BufRead, IsTerminal};
use std::net::Ipv4Addr;
use std::os::unix::fs::OpenOptionsExt;

pub(in crate::macos) const TOOL: &str = "/sbin/pfctl";
pub(super) const ROUTE: &str = "/sbin/route";
const ANCHOR: &str = "org.proxyworkbench.personal-tun";
const RECEIPT: &str = "pf.expected";
const SHOW: &[&str] = &["-a", ANCHOR, "-s", "rules"];
const DRY: &[&str] = &["-a", ANCHOR, "-n", "-v", "-R", "-o", "none", "-f", "-"];
const LOAD: &[&str] = &["-a", ANCHOR, "-R", "-o", "none", "-f", "-"];
const UNKNOWN: &str = "PF result unknown, use local pf-status and recovery";
const FOREIGN: &str = "PF anchor or receipt mismatch, inspect locally";

pub(in crate::macos) trait Backend {
    fn pf(&mut self, args: &[&str], input: Option<&str>) -> Result<String, Denied>;
    fn tunnel(&mut self, pid: i32) -> Result<u32, Denied>;
    fn confirm_release(&mut self) -> Result<(), Denied> {
        Err(Denied)
    }
}

pub(in crate::macos) struct System;
impl Backend for System {
    fn pf(&mut self, args: &[&str], input: Option<&str>) -> Result<String, Denied> {
        run_read(TOOL, args, input)
    }

    fn tunnel(&mut self, pid: i32) -> Result<u32, Denied> {
        let n = launchd::utun(pid).ok_or(Denied)?;
        for (af, addr) in [("-inet", "192.0.2.1"), ("-inet6", "2001:db8::1")] {
            route(&read(ROUTE, &["-n", "get", af, addr])?, addr, n)?;
        }
        Ok(n)
    }

    fn confirm_release(&mut self) -> Result<(), Denied> {
        // The offline command may predate this activation. Require a fresh
        // human decision on the terminal while the verified receipt is held.
        if !std::io::stdin().is_terminal() || !std::io::stderr().is_terminal() {
            return Err(Denied);
        }
        let started = std::time::SystemTime::now();
        let challenge = started
            .duration_since(std::time::UNIX_EPOCH)
            .map_err(|_| Denied)?
            .subsec_nanos()
            % 1_000_000;
        eprint!("Direct traffic may resume for all users. Type RELEASE {challenge:06} within 60 seconds: ");
        let (send, receive) = std::sync::mpsc::channel();
        std::thread::spawn(move || {
            let accepted = confirmation(std::io::stdin().lock(), challenge);
            let _ = send.send(accepted);
        });
        let limit = Duration::from_secs(60);
        if receive.recv_timeout(limit) == Ok(true)
            && started.elapsed().is_ok_and(|age| age <= limit)
        {
            Ok(())
        } else {
            Err(Denied)
        }
    }
}

fn confirmation(input: impl BufRead, challenge: u32) -> bool {
    let mut line = Vec::new();
    input.take(32).read_until(b'\n', &mut line).is_ok()
        && line == format!("RELEASE {challenge:06}\n").as_bytes()
}

pub(in crate::macos) fn ensure_clear(root: &Path, io: &mut impl Backend) -> Result<(), Denied> {
    if !absent(&root.join(RECEIPT))? || !io.pf(SHOW, None)?.is_empty() {
        return Err(Denied);
    }
    Ok(())
}

fn route(text: &str, addr: &str, n: u32) -> Result<(), Denied> {
    let field = |key| {
        let mut values = text
            .lines()
            .filter_map(|line| line.trim().strip_prefix(key));
        let value = values.next().ok_or(Denied)?.trim();
        if values.next().is_some() {
            return Err(Denied);
        }
        Ok(value)
    };
    let flags = field("flags:")?
        .strip_prefix('<')
        .and_then(|s| s.strip_suffix('>'))
        .ok_or(Denied)?;
    if field("route to:")? != addr
        || field("interface:")? != format!("utun{n}")
        || !flags.split(',').any(|s| s == "UP")
        || flags
            .split(',')
            .any(|s| matches!(s, "REJECT" | "BLACKHOLE"))
    {
        return Err(Denied);
    }
    Ok(())
}

// The reviewed file and digest already came from the privileged fixed directory.
// Consume only the single canonical HTTPS proxy entry. No text from credentials,
// names or arbitrary JSON values is ever interpolated into a PF rule.
fn endpoint(bytes: &[u8]) -> Result<(Ipv4Addr, u16), Denied> {
    let text = std::str::from_utf8(bytes).map_err(|_| Denied)?;
    let once = |key: &str| text.matches(key).count() == 1;
    if bytes.len() > 65536
        || !once(r#""proxies":[{"#)
        || !once(r#""server":"#)
        || !once(r#""port":"#)
        || !once(r#""dns-mode":"native""#)
        || !once(r#""strict-route":true"#)
    {
        return Err(Denied);
    }
    let (_, tail) = text
        .split_once(r#""proxies":[{"name":"exit-"#)
        .ok_or(Denied)?;
    let (id, rest) = tail.split_once("\",").ok_or(Denied)?;
    Revision::parse(id)?;
    let (credentials, rest) = rest.split_once(r#""port":"#).ok_or(Denied)?;
    let (port, rest) = rest.split_once(r#","server":""#).ok_or(Denied)?;
    let (host, rest) = rest
        .split_once(r#"","skip-cert-verify":false,"tls":true,"type":"http""#)
        .ok_or(Denied)?;
    let (user, _) = rest.split_once(r#"}],"proxy-groups":["#).ok_or(Denied)?;
    // Reject unescaped delimiters, including additional objects or fields.
    let quoted = |s: &str| {
        let mut escape = false;
        for c in s.chars() {
            if escape {
                escape = false;
            } else if c == '\\' {
                escape = true;
            } else if c == '"' || c.is_control() {
                return false;
            }
        }
        !escape
    };
    if !credentials.is_empty() || !user.is_empty() {
        let password = credentials
            .strip_prefix(r#""password":""#)
            .and_then(|v| v.strip_suffix("\","))
            .ok_or(Denied)?;
        let name = user
            .strip_prefix(r#","username":""#)
            .and_then(|v| v.strip_suffix('"'))
            .ok_or(Denied)?;
        if !quoted(password) || !quoted(name) {
            return Err(Denied);
        }
    }
    let ip = host.parse::<Ipv4Addr>().map_err(|_| Denied)?;
    let number = port.parse::<u16>().map_err(|_| Denied)?;
    let [a, b, c, _] = ip.octets();
    if number == 0
        || port != number.to_string()
        || ip.is_private()
        || ip.is_loopback()
        || ip.is_link_local()
        || ip.is_documentation()
        || a == 0
        || a >= 224
        || matches!(
            (a, b, c),
            (100, 64..=127, _) | (192, 0, 0) | (192, 88, 99) | (198, 18..=19, _)
        )
        || host == "168.63.129.16"
    {
        return Err(Denied);
    }
    Ok((ip, number))
}

fn rules((ip, port): (Ipv4Addr, u16), n: u32) -> String {
    // PF has no negated protocol selector. Expand non-TCP protocol numbers
    // explicitly, so no passing rule can override a site's stricter policy.
    let other = (1..=255)
        .filter(|&p| p != 6)
        .map(|p| p.to_string())
        .collect::<Vec<_>>()
        .join(", ");
    let block = format!("block drop out quick on ! utun{n}");
    format!(
        "{block} inet6 all\n\
        {block} inet from any to ! {ip}\n\
        {block} inet proto tcp from any to {ip} port != {port}\n\
        {block} inet proto tcp from any to {ip} user != 0\n\
        {block} inet proto tcp from any to {ip} user = unknown\n\
        {block} inet all fragment\n\
        {block} proto {{ {other} }} all\n"
    )
}

fn ready(io: &mut impl Backend) -> Result<(), Denied> {
    let enabled = io.pf(&["-s", "info"], None)?;
    let root = io.pf(&["-s", "rules"], None)?;
    // PF lists normalization before filtering, and /etc/pf.conf of every Mac has a
    // scrub-anchor. Those lines pass or skip nothing, so the hook follows them.
    let first = root
        .lines()
        .find(|line| !line.starts_with("scrub") && !line.starts_with("no scrub"))
        .ok_or(Denied)?
        .replace("! ", "!");
    if !enabled
        .lines()
        .next()
        .is_some_and(|s| s.starts_with("Status: Enabled "))
        || first != format!("anchor \"{ANCHOR}\" out on !lo0 all")
        || root.matches(ANCHOR).count() != 1
    {
        return Err(Denied);
    }
    Ok(())
}

fn listing(text: &str) -> bool {
    text.lines().count() == 260 && text.lines().all(|l| l.starts_with("block drop out quick "))
}

pub(super) fn arm(
    root: &Path,
    uid: u32,
    pid: i32,
    profile: &[u8],
    io: &mut impl Backend,
    mut stable: impl FnMut() -> Result<(), Denied>,
) -> Result<&'static str, &'static str> {
    let route_error = "cannot verify the job's utun and both routes";
    let exit = endpoint(profile).map_err(|_| "invalid installed HTTPS exit")?;
    let n = io.tunnel(pid).map_err(|_| route_error)?;
    let source = rules(exit, n);
    ready(io).map_err(|_| "enabled PF and dedicated first hook required")?;
    if !io.pf(SHOW, None).map_err(|_| FOREIGN)?.is_empty() {
        return Err(FOREIGN);
    }
    let expected = io
        .pf(DRY, Some(&source))
        .map_err(|_| "PF syntax check failed")?;
    if !listing(&expected) {
        return Err("unrecognized PF syntax check");
    }
    if io.tunnel(pid) != Ok(n) {
        return Err(route_error);
    }
    stable().map_err(|_| "job changed")?;
    ready(io).map_err(|_| "PF changed")?;
    if !io.pf(SHOW, None).map_err(|_| FOREIGN)?.is_empty() {
        return Err(FOREIGN);
    }
    // Reserve ownership before loading. A lost reply can always be reconciled
    // without the service, original export or any functioning network.
    let mut file = fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(root.join(RECEIPT))
        .map_err(|_| FOREIGN)?;
    file.write_all(expected.as_bytes())
        .and_then(|_| file.sync_all())
        .map_err(|_| FOREIGN)?;
    let receipt = TrustedFile::open(root.join(RECEIPT), uid, Kind::Private).map_err(|_| FOREIGN)?;
    if receipt.read(expected.len() as u64).map_err(|_| FOREIGN)? != expected.as_bytes() {
        return Err(FOREIGN);
    }
    if io.tunnel(pid) != Ok(n) {
        return Err(route_error);
    }
    stable().map_err(|_| "job changed")?;
    ready(io).map_err(|_| "PF changed")?;
    if !io.pf(SHOW, None).map_err(|_| UNKNOWN)?.is_empty() {
        return Err(FOREIGN);
    }
    receipt.check().map_err(|_| FOREIGN)?;
    io.pf(LOAD, Some(&source)).map_err(|_| UNKNOWN)?;
    if io.pf(SHOW, None).map_err(|_| UNKNOWN)? != expected
        || ready(io).is_err()
        || io.tunnel(pid) != Ok(n)
        || stable().is_err()
        || receipt.check().is_err()
    {
        return Err(UNKNOWN);
    }
    Ok("PF anchor matches, traffic protection unverified")
}

pub(super) fn recover(
    root: &Path,
    uid: u32,
    release: bool,
    io: &mut impl Backend,
    mut stopped: impl FnMut() -> Result<Option<u32>, Denied>,
) -> Result<&'static str, &'static str> {
    let current = io.pf(SHOW, None).map_err(|_| UNKNOWN)?;
    let path = root.join(RECEIPT);
    if current.is_empty() && absent(&path).map_err(|_| FOREIGN)? {
        return Ok("PF anchor empty");
    }
    let receipt = TrustedFile::open(path.clone(), uid, Kind::Private).map_err(|_| FOREIGN)?;
    let len = receipt.original.len();
    if !(1..=65536).contains(&len) {
        return Err(FOREIGN);
    }
    let expected = receipt.read(len).map_err(|_| FOREIGN)?;
    if !listing(std::str::from_utf8(&expected).map_err(|_| FOREIGN)?)
        || (!current.is_empty() && current.as_bytes() != expected)
    {
        return Err(FOREIGN);
    }
    let hook = "PF disabled or hook changed, anchor still present";
    if !current.is_empty() {
        ready(io).map_err(|_| hook)?;
    }
    if !release {
        if current.is_empty() {
            return Err("PF anchor empty, use pf-release to clear receipt");
        }
        return Ok("PF anchor matches, tunnel and traffic protection unverified");
    }
    let busy = "stop the job and verify core exit before release";
    let state = stopped().map_err(|_| busy)?;
    io.confirm_release()
        .map_err(|_| "direct traffic not confirmed at terminal")?;
    if stopped() != Ok(state) {
        return Err(busy);
    }
    if !current.is_empty() {
        ready(io).map_err(|_| hook)?;
    }
    if io.pf(SHOW, None).map_err(|_| UNKNOWN)? != current {
        return Err(FOREIGN);
    }
    receipt.check().map_err(|_| FOREIGN)?;
    if !current.is_empty() {
        io.pf(LOAD, Some("")).map_err(|_| UNKNOWN)?;
    }
    if !io.pf(SHOW, None).map_err(|_| UNKNOWN)?.is_empty() || stopped() != Ok(state) {
        return Err(UNKNOWN);
    }
    receipt.check().map_err(|_| FOREIGN)?;
    fs::remove_file(path).map_err(|_| "anchor empty, receipt cleanup failed")?;
    Ok("PF anchor empty, direct traffic possible")
}

#[cfg(test)]
pub(in crate::macos) struct Clear;
#[cfg(test)]
impl Backend for Clear {
    fn pf(&mut self, args: &[&str], input: Option<&str>) -> Result<String, Denied> {
        assert_eq!((args, input), (SHOW, None));
        Ok(String::new())
    }
    fn tunnel(&mut self, _: i32) -> Result<u32, Denied> {
        panic!()
    }
}

#[cfg(test)]
#[path = "macos_pf_tests.rs"]
mod tests;
