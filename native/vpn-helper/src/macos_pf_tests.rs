// SPDX-License-Identifier: AGPL-3.0-only
#![forbid(unsafe_code)]
use super::*;

#[test]
fn terminal_confirmation_requires_the_current_digits_and_a_complete_line() {
    assert!(confirmation(&b"RELEASE 032100\n"[..], 32100));
    for entry in [
        "",
        "yes\n",
        "RELEASE 032100",
        "RELEASE 032101\n",
        "RELEASE 32100\n",
        "RELEASE 032100 extra\n",
    ] {
        assert!(!confirmation(entry.as_bytes(), 32100));
    }
}

// The first line that `pfctl -s rules` prints with Apple's own /etc/pf.conf.
const SCRUB: &str = "scrub-anchor \"com.apple/*\" all fragment reassemble\n";

#[test]
fn the_hook_follows_scrub_lines_and_precedes_every_filter_rule() {
    struct Listing(String);
    impl Backend for Listing {
        fn pf(&mut self, args: &[&str], _: Option<&str>) -> Result<String, Denied> {
            Ok(match args {
                ["-s", "info"] => "Status: Enabled for 1 day".into(),
                ["-s", "rules"] => self.0.clone(),
                _ => panic!(),
            })
        }
        fn tunnel(&mut self, _: i32) -> Result<u32, Denied> {
            panic!()
        }
    }
    let hook = format!("anchor \"{ANCHOR}\" out on ! lo0 all\n");
    let apple = "anchor \"com.apple/*\" all\n";
    for (root, accepted) in [
        (format!("{hook}{apple}"), true),
        (format!("{SCRUB}{hook}{apple}"), true),
        (format!("no scrub on lo0 all\n{SCRUB}{hook}"), true),
        (format!("{SCRUB}{apple}{hook}"), false),
        (format!("{SCRUB}pass out quick all\n{hook}"), false),
        (format!("{SCRUB}{hook}{apple}{hook}"), false),
        (SCRUB.into(), false),
        (String::new(), false),
    ] {
        assert_eq!(
            ready(&mut Listing(root.clone())).is_ok(),
            accepted,
            "{root}"
        );
    }
}

#[derive(Default)]
struct Fake {
    live: String,
    fault: &'static str,
    writes: usize,
    routes: usize,
}

impl Backend for Fake {
    fn pf(&mut self, args: &[&str], input: Option<&str>) -> Result<String, Denied> {
        let expanded = |data: &str| {
            let (prefix, list) = data.split_once("proto { ").unwrap();
            let (base, block) = prefix.rsplit_once('\n').unwrap();
            let ids = list.strip_suffix(" } all\n").unwrap().split(", ");
            let mut result = format!("{base}\n");
            for proto in ids {
                assert_ne!(proto, "6");
                result.push_str(&format!("{block}proto {proto} all\n"));
            }
            result
        };
        match (args, input) {
            (["-s", "info"], None) if self.fault == "disabled" => Ok("Status: Disabled".into()),
            (["-s", "info"], None) => Ok("Status: Enabled for 1 day".into()),
            (["-s", "rules"], None) if self.fault == "late" => Ok(format!(
                "pass quick all\nanchor \"{ANCHOR}\" out on ! lo0 all"
            )),
            (["-s", "rules"], None) => Ok(format!(
                "{SCRUB}anchor \"{ANCHOR}\" out on ! lo0 all\nblock out all\n"
            )),
            (SHOW, None) => Ok(self.live.clone()),
            (DRY, Some(data)) => {
                assert!(data
                    .lines()
                    .all(|l| l.starts_with("block drop out quick on ! utun7 ")));
                assert!(data.contains("inet6 all"));
                assert!(data.contains("inet from any to ! 93.184.216.34"));
                assert!(data.contains("inet proto tcp from any to 93.184.216.34 port != 8443"));
                assert!(!data.contains("secret"));
                if self.fault == "dry" {
                    return Err(Denied);
                }
                Ok(expanded(data))
            }
            (LOAD, Some(data)) => {
                self.writes += 1;
                if data.is_empty() {
                    self.live.clear();
                } else {
                    assert!(self.live.is_empty());
                    self.live = expanded(data);
                }
                if self.fault == "lost" {
                    return Err(Denied);
                }
                Ok(String::new())
            }
            _ => panic!("unexpected PF call"),
        }
    }

    fn confirm_release(&mut self) -> Result<(), Denied> {
        if self.fault == "hook-change" {
            self.fault = "late";
        }
        (self.fault != "cancel").then_some(()).ok_or(Denied)
    }

    fn tunnel(&mut self, pid: i32) -> Result<u32, Denied> {
        assert_eq!(pid, 12345);
        self.routes += 1;
        if self.fault == "changed" && self.routes > 1 {
            return Ok(8);
        }
        Ok(7)
    }
}

#[test]
#[ignore = "tests.vpn.macos.test_macpf204 generates a simulated installation"]
fn pf_handoff() {
    let root = PathBuf::from(std::env::var_os("VPN_PF_FIXTURE").unwrap());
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
    let after_crash = root.join("after-crash");
    let run = |action, io: &mut Fake| {
        let root = if after_crash.exists() {
            &after_crash
        } else {
            &root
        };
        let cmd = load(action);
        let tokens: Vec<_> = cmd.split_whitespace().collect();
        assert_eq!(
            tokens[..2],
            [format!("{ROOT}/{HELPER}"), "macos-control".into()]
        );
        let fields = &tokens[2..];
        if action != "pf-status" {
            assert!(Request::parse(&fields[..fields.len() - 1]).is_err());
        }
        control(
            Request::parse(fields).unwrap(),
            &Installation {
                root,
                plist: &root.join("job.plist"),
                app: &root.join("Desktop.app"),
                uid,
                core: (action == "pf-arm")
                    .then(|| crate::macos::tests::fixture_core(root, uid).unwrap()),
            },
            |tool, args| {
                if action == "pf-release" {
                    return match tool {
                        "/bin/ps" if args == ROOT_CORES => Ok("   0 /sbin/launchd\n".into()),
                        CTL if args == ["print", TARGET] => Ok(MISSING.into()),
                        _ => panic!(),
                    };
                }
                assert_eq!(action, "pf-arm");
                Ok(match tool {
                    CTL if args == ["print", TARGET] => load("running"),
                    "/bin/ps" => load("process"),
                    "/usr/sbin/lsof" => descriptors.clone(),
                    _ => panic!(),
                })
            },
            |cmd| {
                assert_eq!(cmd.get_program(), CODESIGN);
                Ok(())
            },
            io,
        )
    };
    let route_text = "route to: 192.0.2.1\ninterface: utun7\nflags: <UP,DONE>";
    assert!(route(route_text, "192.0.2.1", 7).is_ok());
    assert!(route(route_text, "192.0.2.1", 8).is_err());
    assert!(route(&route_text.replace("DONE", "REJECT"), "192.0.2.1", 7).is_err());
    for bad in [
        "127.0.0.1",
        "10.0.0.1",
        "host",
        "1.1.1.1/8",
        "1.1.1.1\npass all",
    ] {
        assert!(endpoint(
            load("default.json")
                .replace("93.184.216.34", bad)
                .as_bytes()
        )
        .is_err());
    }
    let mut io = Fake::default();
    assert!(run("pf-status", &mut io).is_ok());
    for fault in ["disabled", "late", "dry", "changed"] {
        io.fault = fault;
        io.routes = 0;
        assert!(run("pf-arm", &mut io).is_err());
        assert_eq!(io.writes, 0);
    }
    io.fault = "";
    io.live = "block drop out quick all\n".into();
    assert!(run("pf-arm", &mut io).is_err());
    assert!(run("pf-release", &mut io).is_err());
    assert_eq!(io.writes, 0);
    io.live.clear();
    assert!(run("pf-arm", &mut io).is_ok());
    assert!(run("pf-arm", &mut io).is_err());
    assert!(run("pf-status", &mut io).is_ok());
    io.live.push('x');
    assert!(run("pf-release", &mut io).is_err());
    assert_eq!(io.writes, 1);
    io.live.pop();
    assert!(run("pf-release", &mut io).is_ok());
    io.fault = "lost";
    assert!(run("pf-arm", &mut io).is_err());
    assert!(!io.live.is_empty());
    fs::create_dir(&after_crash).unwrap();
    for name in [HELPER, RECEIPT] {
        fs::copy(root.join(name), after_crash.join(name)).unwrap();
    }
    assert!(run("pf-status", &mut io).is_ok());
    assert!(run("pf-release", &mut io).is_err());
    assert!(io.live.is_empty());
    assert!(run("pf-release", &mut io).is_ok());
    assert!(run("pf-status", &mut io).is_ok());
    assert_eq!(io.writes, 4);
}

#[test]
#[ignore = "tests.vpn.macos.test_macguard155 generates private Desktop handoffs"]
fn macguard_handoff() {
    let root = PathBuf::from(std::env::var_os("VPN_MACGUARD_FIXTURE").unwrap());
    let load = |name| fs::read_to_string(root.join(name)).unwrap();
    let uid = fs::metadata(&root).unwrap().uid();
    let install = Installation {
        root: &root,
        uid,
        plist: &root.join("job.plist"),
        app: &root.join("Proxy Workbench.app"),
        core: Some(crate::macos::tests::fixture_core(&root, uid).unwrap()),
    };
    let launcher = install.app.join("Contents/MacOS/Proxy Workbench");
    let approval = root.join("desktop.approved");
    let receipt = root.join(RECEIPT);
    let helper = root.join(HELPER);
    let core = fs::metadata(root.join("mihomo")).unwrap();
    let profile = fs::metadata(root.join("default.json")).unwrap();
    let fds = format!(
        "p12345\nf0\nD0x{:x}\ni{}\nftxt\nD0x{:x}\ni{}\n",
        profile.dev(),
        profile.ino(),
        core.dev(),
        core.ino()
    );
    let signature = |cmd: &Command, fault: &str| {
        assert_eq!(cmd.get_program(), CODESIGN);
        assert_eq!(cmd.get_current_dir(), Some(Path::new("/")));
        let args = cmd
            .get_args()
            .map(|arg| arg.to_str().unwrap())
            .collect::<Vec<_>>();
        let target = args.last().unwrap();
        let kind = if Path::new(target) == install.app {
            assert_eq!(args[..4], ["--verify", "--strict", "--deep", "-R"]);
            assert_eq!(args[4], load("requirement"));
            "bundle"
        } else {
            assert_eq!(args[..3], ["--verify", "--strict", "-R"]);
            assert_eq!(args[3], desktop::requirement("AB12345678"));
            if Path::new(target) == helper {
                "disk"
            } else {
                assert_eq!(*target, std::process::id().to_string());
                "live"
            }
        };
        (fault != kind).then_some(()).ok_or(Denied)
    };
    let run = |name, fault: &str, io: &mut Fake| {
        let cmd = load(name);
        let tokens: Vec<_> = cmd.split_whitespace().collect();
        assert_eq!(
            tokens[..2],
            [format!("{ROOT}/{HELPER}"), "macos-control".into()]
        );
        let fields = &tokens[2..];
        let mut request = Request::parse(fields).unwrap();
        if matches!(fault, "expired" | "future") {
            request.reviewed = Some(if fault == "expired" { 1 } else { u64::MAX });
        }
        let mut samples = 0;
        let mut writes = 0;
        let result = control(
            request,
            &install,
            |tool, args| match tool {
                CTL => {
                    assert_eq!(args, ["print", TARGET]);
                    samples += 1;
                    if fault == "missing" {
                        return Ok(MISSING.into());
                    }
                    if matches!(name, "stop" | "arm") || fault == "running" {
                        return Ok(load("running"));
                    }
                    let data = load("stopped");
                    Ok(match fault {
                        "replaced" if samples > 1 => data.replace("runs = 1", "runs = 2"),
                        "transition" => data.replace("state = not running", "state = starting"),
                        "unexpected" => data.replace("type = LaunchDaemon", "type = LaunchAgent"),
                        "unknown" => return Err(Denied),
                        _ => data,
                    })
                }
                "/bin/ps" if args == ROOT_CORES => Ok(match fault {
                    "orphan" => format!("0 /sbin/launchd\n0 {ROOT}/mihomo\n"),
                    "truncated" => "0 /sbin/launchd".into(),
                    _ => "   0 /sbin/launchd\n".into(),
                }),
                "/bin/ps" => Ok(load("process")),
                "/usr/sbin/lsof" => Ok(fds.clone()),
                _ => panic!(),
            },
            |cmd| {
                if cmd.get_program() == CODESIGN {
                    return signature(&cmd, fault);
                }
                assert_eq!(cmd.get_program(), CTL);
                assert_eq!(fault, "");
                assert!(matches!(name, "start" | "stop"));
                writes += 1;
                Ok(())
            },
            io,
        );
        assert_eq!(
            writes,
            usize::from(result.is_ok() && matches!(name, "start" | "stop"))
        );
        result
    };
    let service = |fault: &str, io: &mut Fake| {
        let mut signatures = 0;
        let mut runs = 0;
        let mut jobs = 0;
        let result = start(
            &install,
            |step, cmd, _| {
                match step {
                    Step::Signature => {
                        signatures += 1;
                        return signature(&cmd, fault);
                    }
                    Step::Test if fault == "after-test" => fs::write(&receipt, "unknown").unwrap(),
                    Step::Test => (),
                    Step::Run => runs += 1,
                }
                Ok(())
            },
            io,
            || {
                serving(&mut |tool, args| match tool {
                    CTL if args == ["print", TARGET] => {
                        jobs += 1;
                        let pid = std::process::id().to_string();
                        let job = load("running").replace("12345", &pid);
                        Ok(match fault {
                            "wrong-job" => load("stopped"),
                            "new-job" if jobs == 3 => job.replace("runs = 1", "runs = 2"),
                            _ => job,
                        })
                    }
                    "/bin/ps" if args == ROOT_CORES => Ok(match fault {
                        "orphan" => format!("0 /sbin/launchd\n0 {ROOT}/mihomo\n"),
                        _ => "0 /sbin/launchd\n".into(),
                    }),
                    _ => panic!(),
                })
            },
        );
        assert_eq!(runs, usize::from(result.is_ok()));
        if result.is_ok() {
            assert_eq!(signatures, 3);
        }
        result
    };
    let mut io = Fake::default();
    for fault in [
        "expired",
        "future",
        "live",
        "disk",
        "bundle",
        "replaced",
        "orphan",
        "truncated",
    ] {
        assert!(run("approve", fault, &mut io).is_err(), "{fault}");
        assert!(!approval.exists());
    }
    assert!(run("start", "", &mut io).is_err());
    io.live = "foreign".into();
    assert!(run("approve", "", &mut io).is_err());
    assert!(!approval.exists());
    io.live.clear();
    assert!(run("approve", "", &mut io).is_ok());
    let record = fs::read(&approval).unwrap();
    assert_eq!(fs::metadata(&approval).unwrap().mode() & 0o7777, 0o600);
    assert!(run("approve", "", &mut io).is_err());
    assert_eq!(fs::read(&approval).unwrap(), record);
    // A well-formed approval pinned to a different core must fail in both
    // the administrator control path and the independent service entry.
    let mut changed: Vec<_> = std::str::from_utf8(&record).unwrap().split(' ').collect();
    changed[5] = preflight::PIN;
    fs::write(&approval, changed.join(" ")).unwrap();
    assert!(run("start", "", &mut io).is_err());
    assert!(service("", &mut io).is_err());
    fs::write(&approval, &record).unwrap();
    assert!(run("standalone", "", &mut io).is_err());
    assert!(run("status", "", &mut io)
        .unwrap()
        .contains("signed Desktop"));
    for fault in [
        "expired",
        "future",
        "orphan",
        "truncated",
        "bundle",
        "disk",
        "replaced",
    ] {
        assert!(run("start", fault, &mut io).is_err(), "{fault}");
    }
    for fault in ["live", "disk", "bundle", "orphan", "wrong-job", "new-job"] {
        assert!(service(fault, &mut io).is_err());
    }
    let lock = File::open(&helper).unwrap();
    lock.try_lock().unwrap();
    for name in ["start", "arm", "release"] {
        assert_eq!(run(name, "", &mut io), Err("control busy"));
    }
    drop(lock);
    assert!(run("start", "", &mut io).is_ok());
    assert!(service("", &mut io).is_ok());
    assert!(service("after-test", &mut io).is_err());
    assert!(run("start", "", &mut io).is_err());
    fs::remove_file(&receipt).unwrap();
    io.live = "foreign".into();
    assert!(service("", &mut io).is_err());
    assert!(run("start", "", &mut io).is_err());
    io.live.clear();
    fs::write(&approval, &record[..record.len() - 1]).unwrap();
    assert!(run("start", "", &mut io).is_err());
    assert!(service("", &mut io).is_err());
    fs::write(&approval, record).unwrap();
    assert!(run("arm", "", &mut io).is_ok());
    assert!(run("inspect", "", &mut io).is_ok());
    assert!(run("start", "", &mut io).is_err());
    assert!(service("", &mut io).is_err());
    for fault in [
        "running",
        "transition",
        "unexpected",
        "unknown",
        "orphan",
        "truncated",
        "replaced",
    ] {
        assert!(run("release", fault, &mut io).is_err(), "{fault}");
        assert_eq!(io.writes, 1);
    }
    for fault in ["cancel", "disabled", "late", "hook-change"] {
        io.fault = fault;
        assert!(run("release", "", &mut io).is_err());
        assert_eq!(io.writes, 1);
    }
    assert!(run("inspect", "", &mut io).is_err());
    io.fault = "";
    fs::write(&launcher, "new launcher").unwrap();
    assert!(run("status", "", &mut io).is_err());
    assert!(run("stop", "", &mut io).is_ok());
    assert!(run("inspect", "", &mut io).is_ok());
    io.fault = "lost";
    assert!(run("release", "", &mut io).is_err());
    assert!(io.live.is_empty() && receipt.exists());
    assert!(run("release", "running", &mut io).is_err());
    io.fault = "";
    assert!(run("release", "missing", &mut io).is_ok());
    assert_eq!(io.writes, 2);
    assert!(!receipt.exists());
    assert!(run("start", "", &mut io).is_err());
    assert!(service("", &mut io).is_err());
}
