# Our keys in the applications of other people

Somebody sends a key to a relative, and the relative opens it in v2rayNG, sing-box or Hiddify. Whether that works is
decided by programs that we do not write and that renew themselves. So we try it, on machines of GitHub and with a server
that lives for some minutes.

| Part | When | What |
| --- | --- | --- |
| `iphone.py` | every day | The newest sing-box, the newest trial version and the oldest one that we promise read every published profile for iPhone and every profile that the present source makes. Each opens a page through a server. A refusal is red, and so is a warning about something that sing-box is going to drop |
| `cores.py` | once a week and before a release | sing-box, Xray and Mihomo on Linux and Windows |
| `phone.py` | the same | v2rayNG, sing-box and Hiddify in the Android emulator |
| `table.py` | after them | Puts the results together as `proxy_workbench/unblock/sharing/app_proof_table.py`, which the window shows beside an application, and turns red when something that opened stops opening |

On Linux and for the phone the server is another machine: a container with systemd and SSH (`own_server.sh`). Our own
command `proxy-workbench unblock server install` puts the server there, as a person does it. Windows has no second machine,
so the same configuration runs beside the programs.

The page stands at 11.11.11.80. It has to look like a place in the internet, because v2rayNG sends addresses of documentation
and every other special network past the VPN by its own rules. Only the own server has this address, and the machines of the check
drop its whole network, so nobody else is asked. Without the tunnel the page is nowhere, and the checks look at that too. After every success the same key with a wrong part has to open nothing. The
picture is read by ZXing, a reader that many applications on phones have too, and its text has to be the very same link.

`pins.json` has the versions with their SHA-256. To take new ones, change the version, the address and the sum together and
look at the result of the next run.

What this does not say: nothing about the iPhone app itself, because there is no iPhone here, and nothing about a real
network. Karing has no package for the processor of the emulator. The applications inside which Mihomo or Xray work are
named only when their own window was opened here.
