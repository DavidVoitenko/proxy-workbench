---
layout: guide
lang: it
title: "Prepara un file del router per il tuo server VPN"
description: "Crea un profilo WireGuard per sei famiglie di router o un profilo VLESS per OpenClash. Controlla il file offline e tieni pronto il ripristino."
entrance: open
order: 34.1
---

# Prepara un file del router per il tuo server VPN

[English](home-router.md)

Ti serve [un tuo server](own-server.it.md) e un profilo client separato per il router. Non usare lo stesso client WireGuard su un telefono nello stesso momento. Tieni gli elenchi pubblici gratuiti fuori dal router. Il comando legge un solo file locale e non può verificare chi possiede il server.

## Prepara il file

1. **Prima salva un backup sul computer.** Annota DNS, percorsi, regole dei dispositivi e impostazioni VPN attuali. Durante i test tieni il computer collegato al router via cavo e usa un nuovo nome per il profilo.
2. Su Linux o macOS con Proxy Workbench installato, salva il tuo profilo personale come `input.conf` in una cartella locale privata. Il limite è 16 KiB. Usa un file normale e tieni la chiave fuori dalla riga di comando.
3. Scegli un nome dalla prima colonna sotto. Per esempio, per Keenetic esegui

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. Apri `router-kit/steps.txt` prima dell’importazione. Il programma controlla il profilo offline, scrive il file da importare con permessi `0600` e lascia il router invariato. Scegli ogni volta una cartella nuova. Tieni privati sia la cartella sia il backup.

WireGuard richiede un file client standard con una sola interfaccia, un solo peer, un indirizzo IPv4 e `AllowedIPs = 0.0.0.0/0`. Se includi un indirizzo IPv6, aggiungi anche `::/0`. Un profilo solo IPv4 può comunque includere `::/0` per evitare che il traffico IPv6 aggiri il tunnel. Script, domini di ricerca, AmneziaWG e percorsi sovrapposti vengono rifiutati. Il programma scrive un `home.conf` pulito e lo ricontrolla. Verifica nella guida del tuo modello il supporto a IPv6, DNS e campi extra prima di importare.

VLESS è per `openwrt` con [OpenClash](https://github.com/vernesong/OpenClash) e un core Mihomo compatibile. Salva nel file di input un singolo link VLESS con verifica del certificato TLS oppure Reality. Il comando genera `home.yaml`. In OpenClash usa **Config Manage → Upload**. Controlla le impostazioni di routing e DNS prima di attivarlo. È un pacchetto separato per OpenWrt: nessun altro router nella tabella accetta VLESS con questo comando.

## Dove importare WireGuard

Segui la guida del produttore per il tuo modello. Se il client indicato o la voce di importazione manca, fermati qui.

| Nome | Importazione e instradamento |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) con [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). In Network → Interfaces aggiungi un’interfaccia WireGuard VPN chiamata `pwhome`. Usa Load configuration. Controlla la zona del firewall, il forwarding e Route Allowed IPs. Una rotta predefinita può influire su tutta la casa. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) con WireGuard. In Other connections → WireGuard seleziona Import from a file. Controlla [l’accesso a internet tramite il tunnel](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) e le priorità di connessione. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) con `wg-import config-file`. Carica `home.conf` in Files, poi esegui il comando di importazione indicato in `steps.txt`. Dopo l’importazione elimina il file caricato. Controlla indirizzo dell’interfaccia, rotte, firewall e source NAT. La sola importazione non instrada la TV. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) con WireGuard Client. In VPN → VPN Client scegli WireGuard, importa il file e imposta la regola per il dispositivo in VPN Director. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). In VPN → WireGuard Client aggiungi un profilo manualmente e carica il file. Scegli profilo e dispositivi in VPN Dashboard. |
| `fritzbox` | [FRITZ!OS con importazione WireGuard da provider](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). In Internet → Consenti accesso → VPN (WireGuard) aggiungi una connessione di rete. Scegli una configurazione esistente per la parte remota e importa il file. Controlla quali dispositivi la useranno. |

## Controlla e annulla

Prima di attivare, controlla DNS, IPv6 e l’opzione per bloccare il traffico se il tunnel cade, altrimenti il router potrebbe inviarlo direttamente. Se possibile comincia con un solo dispositivo. [Controlla il suo indirizzo](check-connection.it.md) e verifica che una pagina nuova smetta di caricarsi quando disconnetti il server VPN.

Per annullare, rimuovi la nuova regola del dispositivo, disattiva ed elimina il nuovo profilo, poi ripristina rotte, firewall e DNS originali. Su OpenWrt, `ifdown pwhome` ferma solo l’interfaccia creata con quel nome. Per OpenClash fermalo e ripristina il file e la modalità precedenti. Su MikroTik controlla il nome dell’interfaccia prima di disattivarla. Il ripristino del backup completo annulla anche le modifiche successive e riavvia il router. Leggi prima i passaggi dedicati in `steps.txt`.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
