---
layout: guide
lang: it
title: "VPN Gate e server pubblici gratuiti"
description: "Proxy Workbench non include i server VPN Gate: ecco come connettersi invece al nostro elenco di server gratuiti."
entrance: open
order: 42
---

# VPN Gate e server pubblici gratuiti

[English](vpn-gate.md)

Cerchi server gratuiti gestiti da volontari come [VPN Gate](https://www.vpngate.net/) (il progetto dell’Università di Tsukuba) o provi ad aprire un file `.ovpn` di VPN Gate in Proxy Workbench.

Proxy Workbench **non** include server VPN Gate e non può aprire profili `.ovpn`, SoftEther, L2TP/IPsec o MS-SSTP. Usa invece il proprio catalogo di server pubblici gratuiti (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 e altri), aggiornato ogni 3 ore sulla [pagina dei server live](https://proxyworkbench.com/servers.it.html).

1. Apri Proxy Workbench, vai su **Internet** e premi **Connetti**. Consenti una volta i server gratuiti con **Capito, connetti**.
2. Ti serve il Giappone o un altro paese? Premi **Paese** (su Android: **Paesi**), scrivi il nome del paese o `JP` e selezionalo ([Scegli un paese](choose-country.it.md)).
3. Per vedere quali paesi rispondono in questo momento, controlla la [pagina dei server](https://proxyworkbench.com/servers.it.html).
4. Se ti servono proprio i server SoftEther, OpenVPN o L2TP/IPsec di VPN Gate, scaricali direttamente da [vpngate.net](https://www.vpngate.net/) e usa un client compatibile con quei protocolli.

Sia i server volontari di VPN Gate sia i nostri server pubblici gratuiti sono gestiti da sconosciuti che possono vedere quali siti apri. Non usarli mai per password o home banking ([Quanto è sicuro?](is-it-safe.it.md)).

## Se non ha funzionato

- **Un file `.ovpn` viene rifiutato.** Proxy Workbench non supporta OpenVPN o SoftEther. Usa i nostri server gratuiti integrati oppure apri i file di VPN Gate nel client consigliato.
- **Nessun server funzionante nel paese che vuoi.** Premi **Cerca altri** (su Android: **Continua a cercare**), oppure scegli un paese vicino che risponde ora.
- **Ti serve un server stabile ogni giorno.** I server pubblici gratuiti vanno e vengono; valuta [un tuo server](own-server.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
