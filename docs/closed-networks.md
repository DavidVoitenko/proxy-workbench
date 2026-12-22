# Tests against closed networks

[Русский](closed-networks.ru.md)

Before a release the button **Connect** is pressed behind filters of our own. One Linux computer plays a person's machine, a filter in the middle and an open side with own sites and own servers. The real desktop application and the real code of the Android app run in it, and nothing leaves that computer.

## The filters

- **Names and freeze.** Listed names are dropped, connections to large hosting networks stop after 16 to 20 KB, OpenVPN, plain WireGuard and QUIC are recognised.
- **Its mobile form.** Only approved addresses with approved names open, and only port 443.
- **Reassembling.** Divided first bytes are put together before they are judged, datagrams are nearly closed, borrowed names are reset after some seconds. In its hard phase only approved sites open.
- **Entropy and poison.** Wrong DNS answers, resets by name with a penalty of three minutes, suspicion against bytes without any form, and an examination of suspicious servers.

Each rule names its source, a paper or a report, in `packaging/closed_networks/profiles`. The same files say what is simplified or guessed.

## What a result means

A pass means that the program got through **this imitation**. It is no promise for any real network: filters differ from place to place and from day to day, and nobody has published all their rules. A failure is worth more, because it shows a fault that can be repaired.

What no imitation shows: which servers and hosts a network closes today, how long free servers live, and networks that judge the address of the subscriber.

## Run it

The workflow `Closed networks` runs it on GitHub and prints a table. How to run it on an own Linux machine, and what each column means: [`packaging/closed_networks/README.md`](https://github.com/DavidVoitenko/proxy-workbench/blob/main/packaging/closed_networks/README.md).
