// SPDX-License-Identifier: MIT
//! Administrator-only command. No elevation, sockets, paths or arbitrary job names.
#![forbid(unsafe_code)]
use super::*;
use std::ffi::OsString;
use std::io::{Read, Write};

#[path = "macos_pf.rs"]
pub(super) mod pf;

const CTL: &str = "/bin/launchctl";
const TARGET: &str = "system/org.proxyworkbench.personal-tun";
const MISSING: &str =
    "Could not find service \"org.proxyworkbench.personal-tun\" in domain for system";
const ROOT_CORES: &[&str] = &["-ww", "-x", "-U", "0", "-o", "uid=,comm="];

struct Request<'a> {
    action: &'a str,
    team: &'a str,
    helper: Revision,
    profile: Revision,
    runs: &'a str,
    reviewed: Option<u64>,
    desktop: Option<Revision>,
    running: Option<(&'a str, Revision)>,
}

impl<'a> Request<'a> {
    fn needs_core(&self) -> bool {
        !matches!(self.action, "pf-status" | "pf-release")
    }

    fn parse(args: &[&'a str]) -> Result<Self, Denied> {
        let (fields, options) = match args {
            ["pf-status", team, helper] => (
                ["pf-status", *team, *helper, *helper, "0", "-", "-"],
                &[][..],
            ),
            ["pf-release", team, helper, "--accept-direct"] => (
                ["pf-release", *team, *helper, *helper, "0", "-", "-"],
                &[][..],
            ),
            [action @ ("approve-install" | "pf-arm" | "status" | "start" | "stop"), team, helper, profile, runs, pid, start, options @ ..] => {
                (
                    [*action, *team, *helper, *profile, *runs, *pid, *start],
                    options,
                )
            }
            _ => return Err(Denied),
        };
        let [action, team, helper, profile, runs, pid, start] = fields;
        let (desktop, options) = match options {
            ["--desktop-sha256", app, tail @ ..] if action != "stop" => {
                (Some(Revision::parse(app)?), tail)
            }
            _ if action != "approve-install" => (None, options),
            _ => return Err(Denied),
        };
        let stamp = match (action, options) {
            ("start" | "approve-install", ["--reviewed-at", time])
            | ("pf-arm", ["--reviewed-at", time, "--accept-disconnect"]) => Some(*time),
            ("pf-status" | "pf-release" | "status" | "stop", []) => None,
            _ => return Err(Denied),
        };
        let reviewed = stamp
            .map(|text| {
                let time = text.parse::<u64>().map_err(|_| Denied)?;
                (time.to_string() == text).then_some(time).ok_or(Denied)
            })
            .transpose()?;
        if !desktop::team_valid(team)
            || runs.parse::<u32>().map_err(|_| Denied)?.to_string() != runs
        {
            return Err(Denied);
        }
        let running = match (pid, start) {
            ("-", "-") if !matches!(action, "stop" | "pf-arm") => None,
            _ if !matches!(action, "start" | "approve-install") && runs != "0" => {
                let n = pid.parse::<u32>().map_err(|_| Denied)?;
                if !(2..=99999).contains(&n) || n.to_string() != pid {
                    return Err(Denied);
                }
                Some((pid, Revision::parse(start)?))
            }
            _ => return Err(Denied),
        };
        Ok(Self {
            action,
            team,
            helper: Revision::parse(helper)?,
            profile: Revision::parse(profile)?,
            runs,
            reviewed,
            desktop,
            running,
        })
    }

    fn fresh(&self) -> Result<(), Denied> {
        if let Some(reviewed) = self.reviewed {
            let now = std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map_err(|_| Denied)?
                .as_secs();
            if !matches!(now.checked_sub(reviewed), Some(0..=120)) {
                return Err(Denied);
            }
        }
        Ok(())
    }

    fn job(output: &str) -> Result<(&str, Option<&str>), Denied> {
        let mut lines = output.lines();
        if lines.next() != Some(&format!("{TARGET} = {{")) || lines.next_back() != Some("}") {
            return Err(Denied);
        }
        let first = lines.clone().next().ok_or(Denied)?;
        let indent = &first[..first.len() - first.trim_start().len()];
        if indent.is_empty() || !indent.bytes().all(|b| matches!(b, b' ' | b'\t')) {
            return Err(Denied);
        }
        let mut fields = std::collections::HashMap::new();
        let mut args = Vec::new();
        let mut inside = false;
        for line in lines {
            if !inside && line.trim().is_empty() {
                continue;
            }
            let row = line.strip_prefix(indent).ok_or(Denied)?;
            if inside {
                if row == "}" {
                    inside = false;
                } else {
                    args.push(row.strip_prefix(indent).ok_or(Denied)?);
                }
            } else if let Some((key, value)) = row.split_once(" = ") {
                if matches!(
                    key,
                    "type" | "path" | "program" | "arguments" | "runs" | "state" | "pid"
                ) {
                    if fields.insert(key, value).is_some() {
                        return Err(Denied);
                    }
                    inside = key == "arguments" && value == "{";
                }
            }
        }
        let helper = format!("{ROOT}/{HELPER}");
        let get = |key| fields.get(key).copied();
        if inside
            || args != [helper.as_str(), "macos-service"]
            || get("program") != Some(helper.as_str())
            || get("type") != Some("LaunchDaemon")
            || get("path") != Some(PLIST)
        {
            return Err(Denied);
        }
        let runs = get("runs").ok_or(Denied)?;
        if runs.parse::<u32>().map_err(|_| Denied)?.to_string() != runs {
            return Err(Denied);
        }
        match (get("pid"), get("state")) {
            (Some(pid), Some("running")) => Ok((runs, Some(pid))),
            (None, Some("not running" | "exited")) => Ok((runs, None)),
            _ => Err(Denied),
        }
    }

    fn observe(
        &self,
        read: &mut impl FnMut(&str, &[&str]) -> Result<String, Denied>,
    ) -> Result<(), Denied> {
        self.fresh()?;
        if Self::job(&read(CTL, &["print", TARGET])?)? != (self.runs, self.running.map(|p| p.0)) {
            return Err(Denied);
        }
        if let Some((pid, pin)) = self.running {
            let ps = read(
                "/bin/ps",
                &["-ww", "-p", pid, "-o", "pid=,uid=,lstart=,comm="],
            )?;
            let fields = ps.split_ascii_whitespace().collect::<Vec<_>>();
            if ps.lines().count() != 1
                || fields.len() != 8
                || fields[..2] != [pid, "0"]
                || fields[7] != format!("{ROOT}/mihomo")
                || !sha256::matches(fields[2..7].join(" ").as_bytes(), pin)
            {
                return Err(Denied);
            }
        }
        Ok(())
    }
}

// A missing job does not rule out an orphaned core. Keep recovery independent
// of the installation files and reject ambiguous or partial observations.
fn no_core(
    inspect: &mut impl FnMut(&str, &[&str]) -> Result<String, Denied>,
) -> Result<(), Denied> {
    let output = inspect("/bin/ps", ROOT_CORES)?;
    if output.is_empty() || !output.ends_with('\n') {
        return Err(Denied);
    }
    let mut launchd = false;
    for line in output.lines() {
        let line = line.trim_start();
        let process = line.strip_prefix("0 ").ok_or(Denied)?.trim();
        launchd |= process == "/sbin/launchd";
        if process.is_empty()
            || Path::new(process)
                .file_name()
                .is_none_or(|name| name == "mihomo")
        {
            return Err(Denied);
        }
    }
    launchd.then_some(()).ok_or(Denied)
}

pub(super) fn check_service_tools() -> Result<(), Denied> {
    for path in [CTL, "/bin/ps"] {
        TrustedFile::open(path.into(), 0, Kind::Executable)?;
    }
    Ok(())
}

pub(super) fn service_generation() -> Result<u32, Denied> {
    serving(&mut read)
}

fn serving(
    inspect: &mut impl FnMut(&str, &[&str]) -> Result<String, Denied>,
) -> Result<u32, Denied> {
    no_core(inspect)?;
    let job = inspect(CTL, &["print", TARGET])?;
    let (runs, pid) = Request::job(&job)?;
    if runs == "0" || pid != Some(&std::process::id().to_string()) {
        return Err(Denied);
    }
    runs.parse().map_err(|_| Denied)
}

fn stopped(
    inspect: &mut impl FnMut(&str, &[&str]) -> Result<String, Denied>,
) -> Result<Option<u32>, Denied> {
    no_core(inspect)?;
    let job = inspect(CTL, &["print", TARGET])?;
    if job == MISSING {
        return Ok(None);
    }
    let (runs, pid) = Request::job(&job)?;
    if pid.is_some() {
        return Err(Denied);
    }
    Ok(Some(runs.parse().map_err(|_| Denied)?))
}

// Mihomo inherits the approved profile as its standard input. Reject another
// inode even when the path, PID and replacement bytes look identical.
fn descriptors(output: &str, pid: &str, core: &Metadata, profile: &Metadata) -> Result<(), Denied> {
    let mut lines = output.lines();
    if lines.next() != Some(&format!("p{pid}")) {
        return Err(Denied);
    }
    let mut input = false;
    let mut binary = false;
    while let Some(fd) = lines.next() {
        let device = lines
            .next()
            .and_then(|d| d.strip_prefix("D0x"))
            .and_then(|d| u64::from_str_radix(d, 16).ok())
            .ok_or(Denied)?;
        let inode = lines
            .next()
            .and_then(|i| i.strip_prefix('i'))
            .and_then(|i| i.parse::<u64>().ok())
            .ok_or(Denied)?;
        let observed = (device, inode);
        match fd {
            "f0" if !input && observed == (profile.dev(), profile.ino()) => input = true,
            "ftxt" => binary |= observed == (core.dev(), core.ino()),
            _ => return Err(Denied),
        }
    }
    if input && binary {
        Ok(())
    } else {
        Err(Denied)
    }
}

fn read(tool: &str, args: &[&str]) -> Result<String, Denied> {
    run_read(tool, args, None)
}

fn checked_output(
    job: bool,
    code: Option<i32>,
    text: String,
    diagnostic: &str,
) -> Result<String, Denied> {
    if job
        && code == Some(113)
        && text.is_empty()
        && diagnostic
            .strip_prefix("Bad request.\n")
            .unwrap_or(diagnostic)
            .trim_end_matches('\n')
            == MISSING
    {
        return Ok(MISSING.into());
    }
    if code != Some(0) || text.len() > 65536 || !diagnostic.is_empty() || (job && text == MISSING) {
        return Err(Denied);
    }
    Ok(text)
}

#[test]
fn only_the_exact_service_lookup_failure_means_unloaded() {
    for diagnostic in [MISSING.to_owned(), format!("Bad request.\n{MISSING}\n")] {
        assert_eq!(
            checked_output(true, Some(113), String::new(), &diagnostic),
            Ok(MISSING.into())
        );
        for code in [None, Some(1), Some(0)] {
            assert!(checked_output(true, code, String::new(), &diagnostic).is_err());
        }
        assert!(checked_output(true, Some(113), "partial".into(), &diagnostic).is_err());
        assert!(checked_output(false, Some(113), String::new(), &diagnostic).is_err());
    }
    assert!(checked_output(true, Some(0), MISSING.into(), "").is_err());
    assert!(checked_output(true, Some(113), String::new(), "no access").is_err());
}

fn run_read(tool: &str, args: &[&str], input: Option<&str>) -> Result<String, Denied> {
    let job = tool == CTL && args == ["print", TARGET];
    let mut child = Command::new(tool)
        .env_clear()
        .env("LC_ALL", "C")
        .current_dir("/")
        .args(args)
        .stdin(if input.is_some() {
            Stdio::piped()
        } else {
            Stdio::null()
        })
        .stderr(if job { Stdio::piped() } else { Stdio::null() })
        .stdout(Stdio::piped())
        .spawn()
        .map_err(|_| Denied)?;
    if let Some(data) = input {
        // Only compact, generated PF input. Fits in an empty Darwin pipe.
        if data.len() > 4096
            || child
                .stdin
                .take()
                .ok_or(Denied)?
                .write_all(data.as_bytes())
                .is_err()
        {
            let _ = child.kill();
            let _ = child.wait();
            return Err(Denied);
        }
    }
    let stdout = child.stdout.take().ok_or(Denied)?;
    let stderr = child.stderr.take();
    let (send, recv) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let mut text = String::new();
        let mut diagnostic = String::new();
        let result = stdout.take(65537).read_to_string(&mut text).and_then(|_| {
            if let Some(err) = stderr {
                err.take(1025).read_to_string(&mut diagnostic)?;
            }
            Ok((text, diagnostic))
        });
        let _ = send.send(result);
    });
    let deadline = Instant::now() + Duration::from_secs(2);
    loop {
        match child.try_wait() {
            Ok(Some(status)) => {
                let (text, diagnostic) = recv
                    .recv_timeout(deadline.saturating_duration_since(Instant::now()))
                    .map_err(|_| Denied)?
                    .map_err(|_| Denied)?;
                return checked_output(job, status.code(), text, &diagnostic);
            }
            Ok(None) if Instant::now() < deadline => std::thread::sleep(Duration::from_millis(10)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(Denied);
            }
        }
    }
}

fn control(
    request: Request<'_>,
    install: &Installation<'_>,
    mut inspect: impl FnMut(&str, &[&str]) -> Result<String, Denied>,
    mut call: impl FnMut(Command) -> Result<(), Denied>,
    firewall: &mut impl pf::Backend,
) -> Result<&'static str, &'static str> {
    let (root, uid) = (install.root, install.uid);
    request
        .fresh()
        .map_err(|_| "preview expired, review again")?;
    directory(root, uid, false).map_err(|_| "untrusted installation")?;
    let helper = TrustedFile::open(root.join(HELPER), uid, Kind::Executable)
        .map_err(|_| "untrusted helper")?;
    helper.file.try_lock().map_err(|_| "control busy")?;
    helper
        .pinned(request.helper, 64 * 1024 * 1024)
        .map_err(|_| "helper changed")?;
    let mut cmd = Command::new(CODESIGN);
    let requirement = desktop::requirement(request.team);
    cmd.env_clear()
        .current_dir("/")
        .args(["--verify", "--strict", "-R", &requirement])
        .arg(std::process::id().to_string());
    call(cmd).map_err(|_| "signature unverified")?;
    helper.check().map_err(|_| "helper changed")?;
    if !request.needs_core() {
        return pf::recover(root, uid, request.action == "pf-release", firewall, || {
            helper.check()?;
            stopped(&mut inspect)
        });
    }
    let plist = install
        .plist()
        .map_err(|_| "untrusted or unexpected plist")?;
    let release = install.release.ok_or("unsupported core")?;
    let (core, digest, profile, pin) =
        installed(root, uid, release).map_err(|_| "invalid core or profile")?;
    if pin != request.profile {
        return Err("profile changed");
    }
    let changed = "job or process changed";
    request.observe(&mut inspect).map_err(|_| changed)?;
    if let Some((pid, _)) = request.running {
        let output = inspect(
            "/usr/sbin/lsof",
            &["-nP", "-a", "-p", pid, "-d", "0,txt", "-FpfDi"],
        )
        .map_err(|_| "cannot inspect open files")?;
        descriptors(&output, pid, &core.original, &profile.original)
            .map_err(|_| "open core or profile mismatch")?;
    }
    let mut stable = || {
        if matches!(request.action, "approve-install" | "start") {
            no_core(&mut inspect)?;
        }
        request.observe(&mut inspect)?;
        for file in [&helper, &plist, &core, &digest, &profile] {
            file.check()?;
        }
        request.fresh()
    };
    let guard = "check PF anchor and receipt before starting or approving";
    let pairing_error = "signed Desktop installation approval unverified";
    if request.action == "approve-install" {
        let app = request.desktop.ok_or(pairing_error)?;
        desktop::approve(
            install,
            request.team,
            (request.helper, pin, app),
            &helper,
            call,
            || {
                pf::ensure_clear(root, firewall)?;
                stable()
            },
        )
        .map_err(|_| "approval unconfirmed, check installed status and PF")?;
        return Ok("approved signed Desktop installation, observed stopped");
    }
    // Damage to Desktop must never prevent stopping the verified running job.
    let pairing = if request.action != "stop" {
        let pairing = desktop::Pairing::open(install).map_err(|_| pairing_error)?;
        if pairing.launcher_pin() != request.desktop
            || (request.desktop.is_some() && pairing.requirement() != requirement)
        {
            return Err(pairing_error);
        }
        pairing
            .verify(&helper, pin, &mut call)
            .map_err(|_| pairing_error)?;
        Some(pairing)
    } else {
        None
    };
    if request.action == "start" {
        pf::ensure_clear(root, firewall).map_err(|_| guard)?;
    }
    let mut verify = || {
        stable()?;
        if let Some(pairing) = &pairing {
            pairing.check()?;
        }
        Ok(())
    };
    verify().map_err(|_: Denied| changed)?;
    if request.action == "pf-arm" {
        let pid = request
            .running
            .ok_or(changed)?
            .0
            .parse()
            .map_err(|_| changed)?;
        let bytes = profile
            .read(profile.original.len())
            .map_err(|_| "profile changed")?;
        return pf::arm(root, uid, pid, &bytes, firewall, verify);
    }
    let mut command = Command::new(CTL);
    command.env_clear().current_dir("/");
    match request.action {
        "start" => command.args(["kickstart", TARGET]),
        "stop" => command.args(["kill", "SIGTERM", TARGET]),
        _ => {
            return Ok(
                match (request.desktop.is_some(), request.running.is_some()) {
                    (true, true) => "verified signed Desktop installation, observed running",
                    (true, false) => "verified signed Desktop installation, observed stopped",
                    (false, true) => "verified standalone installation, observed running",
                    (false, false) => "verified standalone installation, observed stopped",
                },
            )
        }
    };
    call(command).map_err(|_| "launchctl result unknown, check status")?;
    Ok("request accepted, check status")
}

pub fn macos_control(args: &[OsString]) -> Result<(), &'static str> {
    let (real, effective, _) = launchd::identity();
    if (real, effective) != (0, 0) {
        return Err("administrator required");
    }
    let root = Path::new(ROOT);
    let untrusted_path = "untrusted installation";
    if std::env::current_exe().map_err(|_| untrusted_path)? != root.join(HELPER) {
        return Err(untrusted_path);
    }
    let values = args
        .iter()
        .map(|arg| arg.to_str())
        .collect::<Option<Vec<_>>>()
        .ok_or("invalid request")?;
    let request = Request::parse(&values).map_err(|_| "invalid request")?;
    let mut paths = vec![root.join(HELPER), CODESIGN.into()];
    if request.action != "pf-status" {
        paths.extend([CTL.into(), "/bin/ps".into()]);
    }
    if request.needs_core() {
        paths.extend([PathBuf::from(PLIST), "/usr/sbin/lsof".into()]);
    }
    if request.action.starts_with("pf-") || matches!(request.action, "start" | "approve-install") {
        paths.push(pf::TOOL.into());
        if request.action == "pf-arm" {
            paths.push(pf::ROUTE.into());
        }
    }
    for path in paths {
        for parent in path
            .ancestors()
            .skip(1)
            .collect::<Vec<_>>()
            .into_iter()
            .rev()
        {
            directory(parent, 0, false).map_err(|_| untrusted_path)?;
        }
        if path != Path::new(PLIST) {
            TrustedFile::open(path, 0, Kind::Executable).map_err(|_| untrusted_path)?;
        }
    }
    let install = Installation::system(request.needs_core()).map_err(|_| "unsupported core")?;
    let result = control(
        request,
        &install,
        read,
        |cmd| invoke(Step::Signature, cmd, None),
        &mut pf::System,
    )?;
    println!("{result}");
    Ok(())
}

#[test]
#[ignore = "tests.test_sysvpn201 provides a generated private handoff"]
fn python_control_handoff() {
    // All external tools are simulated, including the live PID signature check.
    let root = PathBuf::from(std::env::var_os("VPN_CONTROL_FIXTURE").unwrap());
    let uid = fs::metadata(&root).unwrap().uid();
    let load = |name| fs::read_to_string(root.join(name)).unwrap();
    let core = fs::metadata(root.join("mihomo")).unwrap();
    let profile = fs::metadata(root.join("default.json")).unwrap();
    let descriptors = format!(
        "p12345\nf0\nD0x{:x}\ni{}\nftxt\nD0x{:x}\ni{}\n",
        profile.dev(),
        profile.ino(),
        core.dev(),
        core.ino()
    );
    for action in ["start", "stop", "status"] {
        let input = load(action);
        let tokens: Vec<_> = input.split_whitespace().collect();
        assert_eq!(
            tokens[..2],
            [format!("{ROOT}/{HELPER}"), "macos-control".into()]
        );
        let job = load(if action == "start" {
            "stopped"
        } else {
            "running"
        });
        for variant in [
            "ok",
            "replaced",
            "signature",
            "profile",
            "helper",
            "pid",
            "file",
            "launchctl",
        ] {
            if action == "start" && matches!(variant, "file" | "pid") {
                continue;
            }
            if action == "status" && variant == "launchctl" {
                continue;
            }
            let mut fields = tokens[2..].to_vec();
            if variant == "profile" {
                fields[3] = preflight::PIN;
            }
            if variant == "helper" {
                fields[2] = preflight::PIN;
            }
            let mut calls = 0;
            let mut reads = 0;
            let result = control(
                Request::parse(&fields).unwrap(),
                &Installation {
                    root: &root,
                    plist: &root.join("job.plist"),
                    app: &root.join("Desktop.app"),
                    uid,
                    release: Some((
                        3,
                        Revision::parse(
                            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                        )
                        .unwrap(),
                    )),
                },
                |tool, args| match tool {
                    CTL => {
                        assert_eq!(args, ["print", TARGET]);
                        reads += 1;
                        Ok(if reads == 2 && variant == "replaced" {
                            job.replace("runs = 1", "runs = 2")
                        } else {
                            job.clone()
                        })
                    }
                    "/bin/ps" if args == ROOT_CORES => Ok("   0 /sbin/launchd\n".into()),
                    "/bin/ps" if variant == "pid" => {
                        Ok(load("process").replace("12:34:56", "12:34:57"))
                    }
                    "/bin/ps" => Ok(load("process")),
                    "/usr/sbin/lsof" if variant == "file" => Ok(descriptors.replace("f0", "f1")),
                    "/usr/sbin/lsof" => Ok(descriptors.clone()),
                    _ => panic!(),
                },
                |cmd| {
                    let args = cmd
                        .get_args()
                        .map(|s| s.to_str().unwrap())
                        .collect::<Vec<_>>();
                    assert_eq!(cmd.get_current_dir(), Some(Path::new("/")));
                    if cmd.get_program() == CODESIGN {
                        assert_eq!(args[..3], ["--verify", "--strict", "-R"]);
                        assert_eq!(
                            args[3],
                            format!(
                                "{DEVELOPER_ID} and certificate leaf[subject.OU] = \"AB12345678\""
                            )
                        );
                        assert_eq!(args[4], std::process::id().to_string());
                        if variant == "signature" {
                            return Err(Denied);
                        }
                    } else {
                        assert_eq!(cmd.get_program(), CTL);
                        calls += 1;
                        match action {
                            "start" => assert_eq!(args, ["kickstart", TARGET]),
                            "stop" => assert_eq!(args, ["kill", "SIGTERM", TARGET]),
                            _ => panic!(),
                        }
                        if variant == "launchctl" {
                            return Err(Denied);
                        }
                    }
                    Ok(())
                },
                &mut pf::Clear,
            );
            assert_eq!(
                result.is_ok(),
                variant == "ok",
                "{action} {variant} {result:?}"
            );
            assert_eq!(
                calls,
                usize::from(action != "status" && matches!(variant, "ok" | "launchctl"))
            );
        }
    }
}
