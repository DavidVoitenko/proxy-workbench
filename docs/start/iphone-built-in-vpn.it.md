---
layout: guide
lang: it
title: "VPN integrata di iPhone: cosa sa fare e cosa no"
description: "Perché le Impostazioni di iPhone supportano un server IKEv2 personale, ma non VLESS, WireGuard o elenchi pubblici di server."
entrance: open
order: 14.9
---

# VPN integrata di iPhone: cosa sa fare e cosa no

[English](iphone-built-in-vpn.md)

Vuoi usare una VPN su iPhone solo tramite la sezione integrata **Impostazioni → VPN** o un profilo `.mobileconfig`, senza installare alcuna app dall’App Store.

## VPN Gate

I server sono gestiti da sconosciuti che possono vedere e registrare gli indirizzi dei siti. L2TP/IPsec usa una cifratura datata e una chiave condivisa nota a tutti.

[Senza app né App Store](https://proxyworkbench.com/iphone.it.html#builtin) · Mostra l’ultimo controllo

Controlla la data. L’elenco non si aggiorna da solo. Scarica il profilo in Safari, aprilo e tocca Consenti. In Impostazioni apri Profilo scaricato. Non è firmato. Prima di installarlo verifica che contenga solo connessioni VPN Gate, senza certificati né gestione del dispositivo.

In Generali → VPN e gestione dispositivo → VPN, scegli un server e attiva la VPN. Se la connessione cade, i dati potrebbero passare fuori dalla VPN. Scegli un altro server a mano. Per eliminare tutte le voci apri Proxy Workbench · VPN Gate e tocca Rimuovi profilo.

Su [VPN Gate](https://www.vpngate.net/en/) scegli un server L2TP/IPsec e leggi le condizioni del gestore. Nell’elenco VPN aggiungi una configurazione L2TP. Inserisci l’indirizzo del server e i [dati di accesso](https://www.vpngate.net/en/howto_l2tp.aspx). Scegli se far passare tutto il traffico dalla VPN e salva.

## IKEv2

[Un server IKEv2 personale per i dispositivi Apple](iphone-own-server.it.md)

**Telefono e altri dispositivi → iPhone e Apple TV → VPN integrata**

Per il tuo server consigliamo la VPN integrata. Dopo la configurazione questo computer non ti servirà più. Usa solo un profilo del tuo server. Controlla l’indirizzo e i certificati prima di installarlo. Scegli un profilo IKEv2 in formato XML di massimo 256 KB.

**Mostra codice QR** · Un solo download sulla rete di casa entro 5 minuti. Non mostrare il codice ad altri. Apri il link del codice in Safari sulla stessa rete. Se compare un avviso, confronta l’indirizzo e l’impronta del certificato. Consenti il download. Entro 8 minuti vai su Impostazioni → Profilo scaricato → Installa.

**Annulla il download** · [sing-box](iphone-auto-switch.it.md)

- **Cosa sa fare:** connettersi al **tuo server IKEv2** (per esempio strongSwan) aggiunto a mano o tramite profilo `.mobileconfig`, con cifratura moderna (come AES-256-GCM e SHA2-256), nome utente e password (EAP), certificato o chiave condivisa, MOBIKE e regole On-Demand. iPhone accetta anche un profilo `.mobileconfig` per il DNS cifrato (`proxy-workbench unblock share --dns`), ma il solo DNS non è una VPN.
- **Cosa non sa fare:** il client integrato di Apple non supporta `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` né `WireGuard`.

1. Se hai già un tuo server IKEv2, apri **Impostazioni → Generali → VPN e gestione dispositivo → VPN → Aggiungi configurazione VPN**, scegli **IKEv2**, inserisci Server, ID remoto, ID locale e credenziali o certificato, poi attivala.
2. Se il tuo server IKEv2 ti fornisce un file `.mobileconfig`, aprilo in **Safari** (gli altri browser lo salvano soltanto), tocca **Consenti** e entro 8 minuti apri **Impostazioni → Profilo scaricato → Installa** ([Apple](https://support.apple.com/102400)).
3. Per usare il nostro elenco pubblico di server o una chiave VLESS, Trojan, Shadowsocks o WireGuard su iPhone senza computer, installa invece un’app gratuita dall’App Store: vedi [Il tuo iPhone: il metodo giusto per te](iphone.it.md) e [Cinque app gratuite per iPhone](iphone-apps.it.md).
4. Se non puoi installare app e hai un computer sullo stesso Wi-Fi, usa il proxy Wi-Fi su una riga o il profilo DNS cifrato: vedi [DNS cifrato e proxy Wi-Fi](iphone-dns-proxy.it.md).

## Se non ha funzionato

- **La connessione IKEv2 integrata resta su Connessione in corso o cade.** La rete potrebbe bloccare IKEv2 (UDP 500/4500), oppure il server usa algoritmi vecchi non più accettati dalle versioni recenti di iOS. Passa a un protocollo mascherato in [Hiddify o Karing](iphone.it.md).
- **Il file `.mobileconfig` scaricato è sparito.** Installalo entro 8 minuti in **Impostazioni → Profilo scaricato**. Rimuovi i vecchi profili in **Impostazioni → Generali → VPN e gestione dispositivo**.
- **Non sai quale opzione sia adatta al tuo iPhone.** Rispondi a tre brevi domande in [Il tuo iPhone: il metodo giusto per te](iphone.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
