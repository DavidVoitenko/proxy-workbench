---
layout: guide
lang: it
title: "Passa da un’altra app VPN"
description: "Porta in Proxy Workbench link di server compatibili, abbonamenti ed eccezioni dei siti."
entrance: both
order: 4.5
---

# Passa da un’altra app VPN

[English](move-from-another-app.md)

Stai passando a Proxy Workbench da un’altra app VPN o proxy e vuoi portare con te i tuoi server e gli elenchi di siti senza interrompere la connessione.

**Cosa si trasferisce:** link (`vless://`, `vmess://`, `ss://` incluso Outline, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, `vpn://` di AmneziaVPN), abbonamenti `https://`, YAML Clash/Mihomo, JSON sing-box, JSON Xray/V2Ray, JSON SIP008, file `.conf` WireGuard/AmneziaWG, elenchi Base64 e `.pwopen`.

**Cosa non si trasferisce:** OpenVPN (`.ovpn`), IKEv2, SoftEther e app VPN commerciali chiuse che accedono solo con email e password. Se un fornitore mette a disposizione un file WireGuard `.conf` nel pannello del tuo account, puoi importare quel file.

1. Nella vecchia app (come Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard o AmneziaVPN), copia i link dei server o l’URL di abbonamento, oppure esporta il file di configurazione. Tieni private le chiavi.
2. Disconnetti e chiudi la vecchia app VPN così le due app non interferiscono tra loro ([Come disattivare o rimuovere qualsiasi VPN](turn-off-vpn.it.md)).
3. Apri Proxy Workbench, vai su **Internet** e premi **Ho un proxy personale**.
4. Incolla i link o l’abbonamento `https://`, oppure premi **Cos'altro posso usare? → Apri il file** per caricare un file `.conf`, YAML o JSON. Su Android apri **Altro → Il mio server o proxy**, poi incolla, **Inquadra un codice QR** oppure **Apri un file**.
5. Premi **Verifica e connetti**. Se avevi eccezioni per siti da aprire direttamente (come la banca), aggiungile in **Tutti i metodi e le impostazioni → Scegliere quali siti passano dalla connessione → Tutti tranne** ([Scegli cosa passa dalla VPN](whole-computer.it.md)).

## Se non ha funzionato

- **L’app non riconosce il file.** Le configurazioni `.ovpn`, IKEv2 e SoftEther non sono supportate dal nostro motore. Controlla se il tuo fornitore offre un’esportazione VLESS, Shadowsocks o WireGuard.
- **Nessun server risponde.** Assicurati che la vecchia VPN sia completamente spenta e che la chiave non sia scaduta ([Collega il tuo server](i-have-a-key.it.md)).
- **Stai spostando Proxy Workbench su un altro computer.** Usa invece [Passa a un nuovo computer](new-computer.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
