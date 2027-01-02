# The laboratory of closed networks

One Linux computer plays four machines in four network namespaces:

```
person ──── filter ──── world ──── servers
```

- **person** has only the program under test, an empty data folder and an ordinary line: 30 Mbit/s, 60 ms.
- **filter** is a program of ours, `filter/`. Every packet of the person passes it. It puts TCP streams together, decrypts
  the first QUIC packets and decides by the rules of a profile from `profiles/`.
- **world** has every address of the internet and answers as DNS, as encrypted DNS, as web sites and as the hosts of the
  lists and of the component. Its certificates come from an authority that only these namespaces trust.
- **servers** runs own servers of the kinds in the public lists: VLESS with REALITY (tcp, xhttp, grpc), VLESS and VMess over
  WebSocket and TLS, Trojan, Shadowsocks (2022 and AEAD), AnyTLS, Hysteria2 (plain and masked), TUIC, WireGuard, AmneziaWG,
  and open HTTP and SOCKS5 proxies. ShadowTLS, Snell, Mieru and VLESS over XHTTP behind a delivery network came later. They
  are asked one by one (`kinds`) and stand in no list.

The namespaces have no way out. Only `setup.sh` uses the network, for pinned downloads.

`lab.py` starts the real program, presses its one button and waits up to 90 seconds. Then it opens four sites three times,
loads a page of 1 MB and one that takes twelve seconds, asks a site for the address that it sees, and reads in the log of the filter what went out openly.

| Application | What runs |
| --- | --- |
| `computer-with-core` | the desktop application without a window, through the HTTP interface of its own page. The component is inside the package, as `packaging/pack_core.py` puts it there |
| `computer` | the same without the component, as a source archive or a package of pip has it |
| `phone` | all Java classes of the Android app in Robolectric, and its real Go core with a real TUN device. `CoreProcess.java` is replaced, because a computer has no local sockets of Android |
| `kinds` | no application: the bare core with one server at a time, to see what the filter lets through |

| Servers | Meaning |
| --- | --- |
| `all` | the lists open and hold a few living servers among dead ones; those in the package live too |
| `packed` | the lists hold only dead servers; those in the package live |
| `closed` | the hosts of the lists and of the component are closed by name and by address; the servers in the package live |
| `own` | one own server (VLESS with REALITY), no consent to strangers |
| `none` | no server answers. The address need not be hidden |
| `strict` | only where nothing but approved sites opens: the same as `all`, with "Always hide my address" |

Everywhere but in `none` the person wants a hidden address, because what the strictest press opens the ordinary one opens too.
A network of approved sites is the exception. Nobody there tells the program its own address, so the promise has nothing to
compare with and takes no server. Ordinary people have this setting off, so there the other presses are made without it.

Tor, its bridges, WARP and Psiphon need their own real networks, so nothing here says anything about them.

## The memory of hosting companies

`one-hosting` is no imitation of a whole network. The addresses of one hosting company are closed there and those of
another stop after ten packets. The program connects once, and the next day the list has other servers of the same
companies. `remembers` is the program as it is, and `forgets` is the same program without this memory: the table says how
long both need for the first server that works.

## The last table

`docs/_data/closed_networks.json` is the table that the page about networks shows. `report.py results --strict` compares a
new run with it and ends red when a way passes no longer, or when a site has seen an address that was to be hidden. What
passed the last time gets a second try before it counts as lost. Two filters reset connections by dice, so there two lost pages of twelve
are forgiven (`RESETS` in `report.py`). To take over a new table, put the file
`closed_networks.json` of the artifact `table` in its place and say in the commit what has changed.

## What a result means

That the program did it **against this imitation**. The rules come from papers and reports, and each profile names the source
of every number and what is simplified. Real filters differ from place to place and from day to day, and they know rules that
nobody has published. A pass here is a reason to try, never a promise. A failure is worth more: it shows a fault that can be
repaired.

## Run it

`.github/workflows/closed-networks.yml` runs it on machines of GitHub, once a week and for every branch of a release. On an
own Linux machine with root:

```sh
packaging/closed_networks/setup.sh /tmp/tools phone
sudo --preserve-env=PATH,JAVA_HOME "$(which python3)" packaging/closed_networks/lab.py --work /tmp/lab --out results \
  --core /tmp/tools/mihomo --archives /tmp/tools/archives --tools /tmp/tools \
  --run kinds:names-and-freeze:all --run computer:names-and-freeze:all --run phone:names-and-freeze:closed
python3 packaging/closed_networks/report.py results
```

The tests of the filter need neither root nor Linux: `cd packaging/closed_networks/filter && go test .`
