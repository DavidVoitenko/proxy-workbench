// SPDX-License-Identifier: AGPL-3.0-only
//! Optional pairing of the separate system helper and a reviewed Desktop build.
#![forbid(unsafe_code)]
use super::*;
use std::io::Write;
use std::os::unix::fs::OpenOptionsExt;

// The Python handoff test compares the entire requirement with the one used
// by desktop_updates_macos, including both signed version fields.
const VERSION: &str = "4.3.0";
const FILE: &str = "desktop.approved";

pub(super) fn team_valid(team: &str) -> bool {
    team.len() == 10
        && team
            .bytes()
            .all(|c| c.is_ascii_uppercase() || c.is_ascii_digit())
}

pub(super) fn requirement(team: &str) -> String {
    format!("{DEVELOPER_ID} and certificate leaf[subject.OU] = \"{team}\"")
}

fn application(team: &str) -> String {
    format!(
        "{} and identifier \"org.proxyworkbench.app\" \
         and info[CFBundleIdentifier] = \"org.proxyworkbench.app\" \
         and info[CFBundleExecutable] = \"Proxy Workbench\" \
         and info[CFBundleName] = \"Proxy Workbench\" \
         and info[CFBundleShortVersionString] = \"{VERSION}\" \
         and info[CFBundleVersion] = \"{VERSION}\"",
        requirement(team)
    )
}

fn hex(pin: &Revision) -> &str {
    // Revision::parse permits lowercase hex only.
    std::str::from_utf8(pin.as_bytes()).unwrap()
}

struct Reviewed<'a> {
    install: &'a Installation<'a>,
    team: String,
    helper: Revision,
    profile: Revision,
    core: Revision,
    launcher: TrustedFile,
    app: Revision,
}

impl<'a> Reviewed<'a> {
    fn new(
        install: &'a Installation<'a>,
        team: &str,
        helper: Revision,
        profile: Revision,
        app: Revision,
    ) -> Result<Self, Denied> {
        if !team_valid(team) {
            return Err(Denied);
        }
        let contents = install.app.join("Contents");
        let bin = contents.join("MacOS");
        for path in [install.app, &contents, &bin] {
            directory(path, install.uid, false)?;
        }
        let launcher =
            TrustedFile::open(bin.join("Proxy Workbench"), install.uid, Kind::Executable)?;
        launcher.pinned(app, 64 * 1024 * 1024)?;
        Ok(Self {
            install,
            team: team.into(),
            helper,
            profile,
            core: install.core.as_ref().ok_or(Denied)?.1,
            launcher,
            app,
        })
    }

    fn record(&self) -> String {
        format!(
            "pwb-desktop-v1 {} {} {} {} {} {PLIST_PIN} {VERSION}\n",
            self.team,
            hex(&self.helper),
            hex(&self.profile),
            hex(&self.app),
            hex(&self.core)
        )
    }

    fn verify(
        &self,
        helper: &TrustedFile,
        profile: Revision,
        mut call: impl FnMut(Command) -> Result<(), Denied>,
    ) -> Result<(), Denied> {
        if profile != self.profile {
            return Err(Denied);
        }
        helper.pinned(self.helper, 64 * 1024 * 1024)?;
        let mut disk = Command::new(CODESIGN);
        disk.env_clear()
            .current_dir("/")
            .args(["--verify", "--strict", "-R", &requirement(&self.team)])
            .arg(&helper.path);
        call(disk)?;
        let mut app = Command::new(CODESIGN);
        app.env_clear()
            .current_dir("/")
            .args([
                "--verify",
                "--strict",
                "--deep",
                "-R",
                &application(&self.team),
            ])
            .arg(self.install.app);
        call(app)?;
        helper.check()?;
        self.launcher.check()
    }
}

pub(super) struct Pairing<'a> {
    path: PathBuf,
    binding: Option<(TrustedFile, Reviewed<'a>)>,
}

impl<'a> Pairing<'a> {
    pub(super) fn open(install: &'a Installation<'a>) -> Result<Self, Denied> {
        let path = install.root.join(FILE);
        if absent(&path)? {
            return Ok(Self {
                path,
                binding: None,
            });
        }
        let file = TrustedFile::open(path.clone(), install.uid, Kind::Private)?;
        let len = file.original.len();
        if len > 512 {
            return Err(Denied);
        }
        let bytes = file.read(len)?;
        let text = std::str::from_utf8(&bytes).map_err(|_| Denied)?;
        let fields = text.split(' ').collect::<Vec<_>>();
        let [_, team, helper, profile, app, _, _, _] = fields.as_slice() else {
            return Err(Denied);
        };
        let approved = Reviewed::new(
            install,
            team,
            Revision::parse(helper)?,
            Revision::parse(profile)?,
            Revision::parse(app)?,
        )?;
        if approved.record() != text {
            return Err(Denied);
        }
        Ok(Self {
            path,
            binding: Some((file, approved)),
        })
    }

    pub(super) fn requirement(&self) -> String {
        self.binding
            .as_ref()
            .map_or_else(|| DEVELOPER_ID.into(), |(_, r)| requirement(&r.team))
    }

    pub(super) fn launcher_pin(&self) -> Option<Revision> {
        self.binding.as_ref().map(|(_, approved)| approved.app)
    }

    pub(super) fn verify(
        &self,
        helper: &TrustedFile,
        profile: Revision,
        call: impl FnMut(Command) -> Result<(), Denied>,
    ) -> Result<(), Denied> {
        if let Some((_, approved)) = &self.binding {
            approved.verify(helper, profile, call)?;
        }
        self.check()
    }

    pub(super) fn check(&self) -> Result<(), Denied> {
        if let Some((file, approved)) = &self.binding {
            file.check()?;
            approved.launcher.check()
        } else {
            absent(&self.path)?.then_some(()).ok_or(Denied)
        }
    }
}

pub(super) fn approve(
    install: &Installation<'_>,
    team: &str,
    pins: (Revision, Revision, Revision),
    helper: &TrustedFile,
    call: impl FnMut(Command) -> Result<(), Denied>,
    mut stable: impl FnMut() -> Result<(), Denied>,
) -> Result<(), Denied> {
    let path = install.root.join(FILE);
    if !absent(&path)? {
        return Err(Denied);
    }
    let approved = Reviewed::new(install, team, pins.0, pins.1, pins.2)?;
    approved.verify(helper, pins.1, call)?;
    stable()?;
    approved.launcher.check()?;
    let record = approved.record();
    // Never overwrite or fall back on a truncated approval after a lost reply.
    let mut out = File::options()
        .write(true)
        .create_new(true)
        .mode(0o600)
        .open(&path)
        .map_err(|_| Denied)?;
    out.write_all(record.as_bytes())
        .and_then(|_| out.sync_all())
        .map_err(|_| Denied)?;
    let saved = TrustedFile::open(path, install.uid, Kind::Private)?;
    if saved.read(record.len() as u64)? != record.as_bytes() {
        return Err(Denied);
    }
    stable()?;
    approved.launcher.check()?;
    saved.check()
}
