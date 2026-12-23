// SPDX-License-Identifier: AGPL-3.0-only
#![forbid(unsafe_code)]

use super::*;
use std::io::Read;
use std::os::unix::fs::{symlink, PermissionsExt};
use std::sync::atomic::{AtomicUsize, Ordering};

const CORE_PIN: &str = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad";

pub(super) fn fixture_core(root: &Path, uid: u32) -> Result<(TrustedFile, Revision), Denied> {
    let file = TrustedFile::open(root.join(preflight::CORE), uid, Kind::Executable)?;
    if file.original.len() != 3 {
        return Err(Denied);
    }
    Ok((file, Revision::parse(CORE_PIN)?))
}

struct Fixture {
    root: PathBuf,
    uid: u32,
}

fn mode(path: &Path, mode: u32) {
    fs::set_permissions(path, fs::Permissions::from_mode(mode)).unwrap();
}

impl Fixture {
    fn new() -> Self {
        static NEXT: AtomicUsize = AtomicUsize::new(0);
        let root = std::env::temp_dir().join(format!(
            "vpn-service-{}-{}",
            std::process::id(),
            NEXT.fetch_add(1, Ordering::Relaxed)
        ));
        DirBuilder::new().mode(0o700).create(&root).unwrap();
        let uid = fs::metadata(&root).unwrap().uid();
        let fixture = Self { root, uid };
        fixture.write(HELPER, b"fixture", 0o755);
        fixture.write("job.plist", include_bytes!("macos_test.plist"), 0o644);
        fixture.write(preflight::CORE, b"abc", 0o500);
        fixture.write("default.json", preflight::PROFILE, 0o600);
        fixture.write(
            "default.sha256",
            format!("{}\n", preflight::PIN).as_bytes(),
            0o600,
        );
        fixture
    }

    fn write(&self, name: &str, data: &[u8], bits: u32) {
        let path = self.root.join(name);
        fs::write(&path, data).unwrap();
        mode(&path, bits);
    }

    fn run(&self, on_step: impl FnMut(Step) -> Result<(), Denied>) -> Result<(), Denied> {
        self.run_with_core(Some(fixture_core(&self.root, self.uid)?), on_step)
    }

    fn run_with_core(
        &self,
        core: Option<(TrustedFile, Revision)>,
        mut on_step: impl FnMut(Step) -> Result<(), Denied>,
    ) -> Result<(), Denied> {
        let run = self.root.join("run");
        start(
            &Installation {
                root: &self.root,
                uid: self.uid,
                core,
                plist: &self.root.join("job.plist"),
                app: &self.root.join("Desktop.app"),
            },
            |step, cmd, input| {
                let args = cmd.get_args().collect::<Vec<_>>();
                if step == Step::Signature {
                    assert_eq!(cmd.get_program(), CODESIGN);
                    assert_eq!(
                        args,
                        [
                            "--verify",
                            "--strict",
                            "-R",
                            DEVELOPER_ID,
                            &std::process::id().to_string()
                        ]
                    );
                    assert!(DEVELOPER_ID.contains("anchor apple generic"));
                    assert!(DEVELOPER_ID.contains("113635.100.6.1.13] exists"));
                    assert!(input.is_none());
                } else {
                    assert_eq!(cmd.get_program(), self.root.join("mihomo"));
                    assert_eq!(cmd.get_current_dir(), Some(run.as_path()));
                    assert_eq!(cmd.get_envs().count(), 4);
                    assert!(cmd.get_envs().all(|(_, v)| v == Some(run.as_os_str())));
                    let mut expected = vec!["-d", run.to_str().unwrap(), "-f", "-"];
                    if step == Step::Test {
                        expected.insert(0, "-t");
                    }
                    assert_eq!(args, expected);
                    let mut bytes = vec![];
                    input.unwrap().read_to_end(&mut bytes).unwrap();
                    assert_eq!(bytes, preflight::PROFILE);
                }
                on_step(step)
            },
            &mut control::pf::Clear,
            || Ok(1),
        )
    }

    fn denied(&self) {
        assert_eq!(
            self.run(|s| {
                assert_ne!(s, Step::Run);
                Ok(())
            }),
            Err(Denied)
        );
    }
}

impl Drop for Fixture {
    fn drop(&mut self) {
        fs::remove_dir_all(&self.root).unwrap();
    }
}

#[test]
fn recovery_without_a_core_pin_cannot_start_the_service() {
    let core = Installation::system(false).unwrap().core;
    assert!(core.is_none());
    assert_eq!(
        Fixture::new().run_with_core(core, |_| panic!("unexpected command")),
        Err(Denied)
    );
}

#[test]
#[ignore = "requires the owner-installed pinned Mihomo in VPN_HELPER_TEST_CORE"]
fn installed_core_preflight_matches_the_service_loader() {
    let source = std::env::var_os("VPN_HELPER_TEST_CORE").expect("VPN_HELPER_TEST_CORE");
    let f = Fixture::new();
    let path = f.root.join(preflight::CORE);
    mode(&path, 0o700);
    fs::copy(source, path).unwrap();
    let core = Some(system_core(&f.root, f.uid).unwrap());
    // The fixture intercepts every command, including both core invocations.
    let mut steps = Vec::new();
    f.run_with_core(core, |step| {
        steps.push(step);
        Ok(())
    })
    .unwrap();
    assert_eq!(steps, [Step::Signature, Step::Test, Step::Run]);
}

#[test]
fn mock_launch_checks_signature_then_tests_and_executes_the_same_bytes() {
    let f = Fixture::new();
    for _ in 0..2 {
        let mut steps = Vec::new();
        f.run(|s| {
            steps.push(s);
            Ok(())
        })
        .unwrap();
        assert_eq!(steps, [Step::Signature, Step::Test, Step::Run]);
        assert_eq!(
            fs::metadata(f.root.join("run")).unwrap().mode() & 0o7777,
            0o700
        );
    }
}

#[test]
fn failed_signature_or_test_prevents_handoff() {
    for fail in [Step::Signature, Step::Test, Step::Run] {
        let f = Fixture::new();
        let mut last = None;
        assert_eq!(
            f.run(|s| {
                last = Some(s);
                if s == fail {
                    Err(Denied)
                } else {
                    Ok(())
                }
            }),
            Err(Denied)
        );
        assert_eq!(last, Some(fail));
        assert_eq!(f.root.join("run").exists(), fail != Step::Signature);
    }
}

#[test]
fn rejects_bad_digest_profile_or_core() {
    let f = Fixture::new();
    for line in [
        preflight::PIN.to_string(),
        format!("{}\r\n", preflight::PIN),
        format!("{} ", preflight::PIN),
        format!("{}\n", preflight::PIN.to_uppercase()),
        format!("{CORE_PIN}\n"),
    ] {
        f.write("default.sha256", line.as_bytes(), 0o600);
        f.denied();
    }
    for data in [b"".as_slice(), b"other", b"abd"] {
        let f = Fixture::new();
        mode(&f.root.join(preflight::CORE), 0o700);
        f.write(preflight::CORE, data, 0o700);
        f.denied();
    }
    let f = Fixture::new();
    f.write("default.json", &[preflight::PROFILE, b"\n"].concat(), 0o600);
    f.denied();
    f.write("default.json", b"", 0o600);
    f.denied();
}

#[test]
fn rejects_permissions_links_and_special_files() {
    let mut f = Fixture::new();
    f.uid = f.uid.wrapping_add(1);
    f.denied();
    for (name, bits) in [
        ("", 0o775),
        (HELPER, 0o4755),
        (preflight::CORE, 0o600),
        (preflight::CORE, 0o522),
        ("default.json", 0o640),
        ("default.sha256", 0o400),
    ] {
        let f = Fixture::new();
        mode(&f.root.join(name), bits);
        f.denied();
    }
    for name in [HELPER, preflight::CORE, "default.json", "default.sha256"] {
        let f = Fixture::new();
        let path = f.root.join(name);
        let copy = f.root.join("copy");
        fs::hard_link(&path, &copy).unwrap();
        f.denied();
        fs::remove_file(&path).unwrap();
        symlink(&copy, &path).unwrap();
        f.denied();
        fs::remove_file(&path).unwrap();
        fs::create_dir(&path).unwrap();
        f.denied();
    }
    let f = Fixture::new();
    let run = f.root.join("run");
    symlink(&f.root, &run).unwrap();
    f.denied();
    fs::remove_file(&run).unwrap();
    fs::create_dir(&run).unwrap();
    mode(&run, 0o755);
    f.denied();
    mode(&run, 0o700);
    symlink(f.root.join("default.json"), run.join("cache.db")).unwrap();
    f.denied();
}

#[test]
fn the_core_selected_before_signature_check_cannot_be_replaced() {
    let f = Fixture::new();
    let path = f.root.join(preflight::CORE);
    let mut signatures = 0;
    assert_eq!(
        f.run(|step| {
            assert_eq!(step, Step::Signature);
            signatures += 1;
            let new = f.root.join("new");
            fs::copy(&path, &new).unwrap();
            fs::rename(new, &path).unwrap();
            Ok(())
        }),
        Err(Denied)
    );
    assert_eq!(signatures, 1);
}

#[test]
fn detects_replacement_even_with_identical_bytes_after_test() {
    for name in [
        HELPER,
        "job.plist",
        preflight::CORE,
        "default.json",
        "default.sha256",
    ] {
        let f = Fixture::new();
        assert_eq!(
            f.run(|s| {
                assert_ne!(s, Step::Run);
                if s == Step::Test {
                    let path = f.root.join(name);
                    let new = f.root.join("new");
                    fs::copy(&path, &new).unwrap();
                    fs::rename(new, path).unwrap();
                }
                Ok(())
            }),
            Err(Denied)
        );
    }
}
