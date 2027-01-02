# The lasting helper of the whole-computer VPN

The whole-computer mode needs administrator rights. By default the system asks the person at every connection, and nothing stays on
the computer. After an explicit yes a helper takes the place of that question. This page is for people who read or review the
code. The [guide](../start/whole-computer.md#connect-without-a-question-each-time) is for everybody else.

## What is installed

| System | Copy of the program | What starts it | Door |
| --- | --- | --- | --- |
| macOS | `/Library/PrivilegedHelperTools/org.proxyworkbench.helper` | launchd, `/Library/LaunchDaemons/org.proxyworkbench.helper.plist` | `/var/run/org.proxyworkbench.helper.sock` |
| Linux with systemd | `/opt/proxy-workbench-helper` | `proxy-workbench-helper.socket` in `/etc/systemd/system` | `/run/proxy-workbench-helper.sock` |
| Windows | `%ProgramFiles%\proxy-workbench-helper` | the service `ProxyWorkbenchHelper`, started on demand | `\\.\pipe\proxy-workbench-helper` |

The system holds the door and starts one process for each connection. Nothing of the helper runs between two sessions or at the start
of the computer.

## What it does

`elevated_helper.py` and `elevated_helper_windows.py` only replace the question. A session itself is the same `converse` of
`elevated_host.py` as after a question, with the same requests and checks. The first message is one of three words: `session`,
`look` or `leave`. No message has a path, a command or a free text. Installing and renewing are not among the words: they always need
the question of the system.

## What protects it

- The copy, the unit and the folders above them belong to the administrator. If somebody else can write to one of them, nothing is
  installed. On Windows this means: nobody else may delete, rename or give away what lies in the folder of installed programs. The
  helper looks again at its own files at every start.
- On Linux without the AppImage the helper uses the Python of the system, and only when every file of its library belongs to the
  administrator. On macOS and Windows it needs the packaged app.
- The kernel names the account at the other end, and the helper compares it with the one that agreed. The application checks in turn
  that the administrator answers, before it says anything.
- The core arrives as bytes and runs only with the size and the SHA-256 from the helper's own `vpn-cores.json`.
- A session takes the one place first and then looks whether the permission is still there. Taking it away holds the same place. So a
  program that has connected before gets nothing afterwards.
- Time limits hold for half a message too, and a small request cannot grow into a huge configuration.
- When the application ends, falls silent for two minutes or is killed, the tunnel stops and routes, DNS and filters come back. On
  macOS and Linux a second process does this even when the helper itself is killed. On Windows the kernel does it.
- `GENERATION` in `elevated_helper.py` goes up with every repaired fault of this part. An older helper is not used any more then, not
  even by a start with nobody in front of the computer.
- After an update of the program the system asks once more, and the new helper replaces the old one only after it has started in a
  trial.

## What it does not protect from

The border is the account. Any program of the same person can turn this VPN on without a question, lead the computer through a server of
its own or keep it offline while that program runs. That concerns the traffic of everybody on this computer, as with every VPN for the
whole computer. It can also let up to eight devices of the home network send their packets into that VPN, only while the VPN works,
see `elevated_home.py`. It gets no other power: it reads no file, starts no program and becomes no other account. The guide says this before
the yes, and the window the part about the server.

Nobody is asked when nobody has pressed anything. After a restart, in an unfamiliar network and in a search that goes on by itself the
application opens no window of the system (`Promise.alone`). If the whole computer cannot be connected then, the browser alone is
protected, as without the helper.

## How it is checked

`packaging/native_checks/stay_allowed.py` runs in the workflow `stay-allowed.yml` with the finished program on disposable machines: an
ordinary account installs it once and connects without a question, other accounts are refused, a changed core does not run, both sides
are killed, and the settings of the network and the list of files are compared before and after. The window of the system itself cannot
be pressed there, so `sudo` or the administrator of the machine starts the same command.
