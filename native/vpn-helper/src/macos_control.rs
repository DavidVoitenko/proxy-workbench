// SPDX-License-Identifier: MIT
//! Administrator-only command. No elevation, sockets, paths or arbitrary job names.
#![forbid(unsafe_code)]
use super::*;
use std::ffi::OsString;
use std::io::{Read, Write};

#[path = "macos_pf.rs"]
mod pf;

const CTL: &str = "/bin/launchctl";
const TARGET: &str = "system/org.proxyworkbench.personal-tun";
const PLIST: &str = "/Library/LaunchDaemons/org.proxyworkbench.personal-tun.plist";
// Exact output of vpn_macos_service._launchd(), including disabled automatic startup.
const PLIST_PIN: &str = "5e922c5f04a6232489d2cb22b14ead1916d5749d19bc66735c09edc357fe4048";

struct Request<'a> {
    action: &'a str,
    team: &'a str,
    helper: Revision,
    profile: Revision,
    runs: &'a str,
    running: Option<(&'a str, Revision)>,
}

impl<'a> Request<'a> {
    fn parse(args: &[&'a str]) -> Result<Self, Denied> {
        let fields = match args {
            [action @ ("pf-status" | "pf-release"), team, helper, flags @ ..] => {
                if (*action == "pf-status" && !flags.is_empty())
                    || (*action == "pf-release" && flags != ["--accept-direct"])
                {
                    return Err(Denied);
                }
                [*action, *team, *helper, *helper, "0", "-", "-"]
            }
            ["pf-arm", team, helper, profile, runs, pid, start, "--accept-disconnect"] => {
                ["pf-arm", *team, *helper, *profile, *runs, *pid, *start]
            }
            [action @ ("status" | "start" | "stop"), team, helper, profile, runs, pid, start] => {
                [*action, *team, *helper, *profile, *runs, *pid, *start]
            }
            _ => return Err(Denied),
        };
        let [action, team, helper, profile, runs, pid, start] = fields;
        if team.len() != 10 {
            return Err(Denied);
        };
        if !team
            .bytes()
            .all(|c| c.is_ascii_uppercase() || c.is_ascii_digit())
            || runs.parse::<u32>().map_err(|_| Denied)?.to_string() != runs
        {
            return Err(Denied);
        }
        let running = match (pid, start) {
            ("-", "-") if !matches!(action, "stop" | "pf-arm") => None,
            _ if action != "start" && runs != "0" => {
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
            running,
        })
    }

    fn job(&self, output: &str) -> Result<(), Denied> {
        let mut lines = output.lines();
        if lines.next() != Some(&format!("{TARGET} = {{")) || lines.next_back() != Some("}") {
            return Err(Denied);
        }
        let first = lines.clone().next().ok_or(Denied)?;
        let indent = &first[..first.len() - first.trim_start().len()];
        if indent.is_empty() {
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
            || get("runs") != Some(self.runs)
            || get("pid") != self.running.map(|p| p.0)
        {
            return Err(Denied);
        }
        match (self.running, get("state")) {
            (Some(_), Some("running")) | (None, Some("not running" | "exited")) => Ok(()),
            _ => Err(Denied),
        }
    }

    fn observe(
        &self,
        read: &mut impl FnMut(&str, &[&str]) -> Result<String, Denied>,
    ) -> Result<(), Denied> {
        self.job(&read(CTL, &["print", TARGET])?)?;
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

fn run_read(tool: &str, args: &[&str], input: Option<&str>) -> Result<String, Denied> {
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
        .stderr(Stdio::null())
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
    let (send, recv) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let mut text = String::new();
        let result = stdout.take(65537).read_to_string(&mut text);
        let _ = send.send(result.map(|_| text));
    });
    let deadline = Instant::now() + Duration::from_secs(2);
    loop {
        match child.try_wait() {
            Ok(Some(status)) if status.success() => {
                let text = recv
                    .recv_timeout(deadline.saturating_duration_since(Instant::now()))
                    .map_err(|_| Denied)?
                    .map_err(|_| Denied)?;
                return if text.len() <= 65536 {
                    Ok(text)
                } else {
                    Err(Denied)
                };
            }
            Ok(Some(_)) => return Err(Denied),
            Ok(None) if Instant::now() < deadline => std::thread::sleep(Duration::from_millis(10)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(Denied);
            }
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn control(
    request: Request<'_>,
    root: &Path,
    plist: &Path,
    uid: u32,
    release: (u64, Revision),
    mut inspect: impl FnMut(&str, &[&str]) -> Result<String, Denied>,
    mut call: impl FnMut(Command) -> Result<(), Denied>,
    firewall: &mut impl pf::Backend,
) -> Result<&'static str, &'static str> {
    directory(root, uid, false).map_err(|_| "untrusted installation")?;
    let helper = TrustedFile::open(root.join(HELPER), uid, Kind::Executable)
        .map_err(|_| "untrusted helper")?;
    let check = |file: &TrustedFile, pin: Revision, max: u64| {
        let len = file.original.len();
        len > 0
            && len <= max
            && file
                .read(len)
                .is_ok_and(|bytes| sha256::matches(&bytes, pin))
    };
    if !check(&helper, request.helper, 64 * 1024 * 1024) {
        return Err("helper changed");
    }
    let mut cmd = Command::new(CODESIGN);
    let requirement = format!(
        "{DEVELOPER_ID} and certificate leaf[subject.OU] = \"{}\"",
        request.team
    );
    cmd.env_clear()
        .current_dir("/")
        .args(["--verify", "--strict", "-R", &requirement])
        .arg(std::process::id().to_string());
    call(cmd).map_err(|_| "signature unverified")?;
    // Serialize all PF transitions using the fixed, verified helper inode.
    if request.action.starts_with("pf-") {
        helper.file.try_lock().map_err(|_| "PF control busy")?;
        helper.check().map_err(|_| "helper changed")?;
        if request.action != "pf-arm" {
            return pf::recover(root, uid, request.action == "pf-release", firewall);
        }
    }
    let plist = TrustedFile::open(plist.into(), uid, Kind::Cache).map_err(|_| "untrusted plist")?;
    if !check(&plist, Revision::parse(PLIST_PIN).unwrap(), 65536) {
        return Err("unexpected plist");
    }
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
    request.observe(&mut inspect).map_err(|_| changed)?;
    for file in [&helper, &plist, &core, &digest, &profile] {
        file.check().map_err(|_| "installation changed")?;
    }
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
        return pf::arm(root, uid, pid, &bytes, firewall, || {
            request.observe(&mut inspect)?;
            for file in [&helper, &plist, &core, &digest, &profile] {
                file.check()?;
            }
            Ok(())
        });
    }
    let mut command = Command::new(CTL);
    command.env_clear().current_dir("/");
    match request.action {
        "start" => command.args(["kickstart", TARGET]),
        "stop" => command.args(["kill", "SIGTERM", TARGET]),
        _ => {
            return Ok(if request.running.is_some() {
                "verified installation, observed running"
            } else {
                "verified installation, observed stopped"
            })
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
    if !matches!(request.action, "pf-status" | "pf-release") {
        paths.extend([
            PathBuf::from(PLIST),
            CTL.into(),
            "/bin/ps".into(),
            "/usr/sbin/lsof".into(),
        ]);
    }
    if request.action.starts_with("pf-") {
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
    let result = control(
        request,
        root,
        Path::new(PLIST),
        0,
        preflight::release().map_err(|_| "unsupported core")?,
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
                &root,
                &root.join("job.plist"),
                uid,
                (
                    3,
                    Revision::parse(
                        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",
                    )
                    .unwrap(),
                ),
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
                &mut pf::Unreachable,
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
