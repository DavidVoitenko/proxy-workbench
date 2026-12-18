// SPDX-License-Identifier: MIT
#![forbid(unsafe_code)]
use super::*;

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
                "anchor \"{ANCHOR}\" out on ! lo0 all\nblock out all\n"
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
#[ignore = "tests.test_macpf204 generates a simulated installation"]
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
            root,
            &root.join("job.plist"),
            uid,
            (
                3,
                Revision::parse("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
                    .unwrap(),
            ),
            |tool, args| {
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
