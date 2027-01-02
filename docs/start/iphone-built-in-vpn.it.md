---
layout: guide
lang: it
title: "VPN integrata di iPhone: cosa sa fare e cosa no"
description: "Installa un profilo VPN Gate in Safari, cambia server a mano o rimuovi il profilo. Scopri quando usare il tuo server IKEv2."
entrance: open
order: 14.9
---

# VPN integrata di iPhone: cosa sa fare e cosa no

[English](iphone-built-in-vpn.md)

Se puoi installare un’app, prova prima il [profilo automatico](iphone-auto-switch.it.md): cambia server quando uno smette di funzionare. Puoi usare anche [il tuo server IKEv2](iphone-own-server.it.md). L’opzione VPN Gate qui sotto non richiede né app né account sviluppatore.

## Trasferire il tuo profilo IKEv2 con un codice QR

1. Collega iPhone e computer alla stessa rete di casa. In Proxy Workbench apri **Telefono e altri dispositivi → iPhone e Apple TV → VPN integrata**.
2. Se nell’app hai già configurato un server IKEv2, seleziona il dispositivo. Altrimenti scegli il tuo file XML `.mobileconfig` esistente fino a 256 KB. I profili possono contenere password e certificati: usa solo un file del tuo server.
3. Premi **Mostra codice QR** e tieni il codice privato. Entro cinque minuti usa la fotocamera per aprirlo in Safari. Se il browser mostra un avviso sul certificato, confronta l’indirizzo e l’impronta SHA-256 con lo schermo del computer. Annulla se sono diversi o se non puoi verificarli. Il link si chiude dopo il primo download.
4. Consenti il download, apri Impostazioni → Profilo scaricato e controlla indirizzo del server, certificati e regole on-demand. Installa il profilo entro otto minuti e attiva la VPN. Da quel momento puoi spegnere il computer.

Premi **Annulla il download** per revocare il link. Per rimuovere un profilo installato apri Impostazioni → Generali → VPN e gestione dispositivo, seleziona il profilo e tocca Rimuovi profilo.

## Prima di connetterti a VPN Gate

I volontari che gestiscono i server [VPN Gate](https://www.vpngate.net/en/) sono sconosciuti: possono vedere gli indirizzi dei siti e il traffico non cifrato. VPN Gate [conserva i registri di connessione per almeno tre mesi](https://www.vpngate.net/en/about_abuse.aspx). L2TP/IPsec usa una cifratura datata e una chiave condivisa pubblica. Evita di inviare password o dati bancari tramite questa connessione.

Quando attivi questa VPN, il profilo chiede al telefono di far passare tutto il traffico dal server scelto. Se la connessione cade, i dati potrebbero passare fuori dalla VPN. Il telefono non cambia server né aggiorna questo elenco da solo.

## Installare e scegliere un server

1. In **Safari** apri [Senza app né App Store](https://proxyworkbench.com/iphone.it.html#builtin). Espandi la sezione e tocca «Mostra l’ultimo controllo». Controlla la data e i paesi. Se il profilo non è disponibile, vedi la configurazione manuale qui sotto.
2. Tocca «Scarica il profilo VPN». Se Safari salva `iphone-builtin.mobileconfig`, aprilo in Download. Tocca **Consenti**. Entro [8 minuti](https://support.apple.com/102400) apri **Impostazioni → Profilo scaricato**.
3. Il profilo non è firmato. Verifica che “Proxy Workbench · VPN Gate” elenchi solo connessioni VPN, senza certificati né gestione del dispositivo. Tocca **Installa** e conferma con il codice dell’iPhone.
4. Apri **Impostazioni → Generali → VPN e gestione dispositivo → VPN**. Scegli VPN Gate 01 e attiva la VPN. Per cambiare server a mano, disattivala, scegli un’altra voce e riconnettiti. Le lettere indicano il paese di uscita rilevato durante il controllo.

Per disconnetterti, disattiva la VPN. Per eliminare tutte le voci di questo profilo vai su **Impostazioni → Generali → VPN e gestione dispositivo**, seleziona “Proxy Workbench · VPN Gate” e tocca **Rimuovi profilo**.

## Se non ha funzionato

- **Profilo assente o data vecchia.** Il controllo automatico usa l’[elenco VPN Gate](https://www.vpngate.net/api/iphone/) e salta i server riservati al solo uso accademico. Verifica indirizzo di uscita, paese, risposta del sito e velocità due volte, a un minuto di distanza. Se meno di tre server superano il test, resta disponibile il profilo precedente. Un server può comunque smettere di funzionare in seguito. Per aggiornare l’elenco sul telefono, scarica e installa il nuovo profilo.
- **Configurare una connessione a mano.** Su [VPN Gate](https://www.vpngate.net/en/) trova un server pubblico indicato come L2TP/IPsec e leggi le condizioni del gestore. Nell’elenco VPN tocca “Aggiungi configurazione VPN”, scegli L2TP e inserisci l’indirizzo del server. Nome account, password e chiave segreta condivisa [pubblici](https://www.vpngate.net/en/howto_l2tp.aspx) sono tutti `vpn`. Scegli se far passare tutto il traffico dalla VPN e salva.
- **Nessuna connessione.** Alcune reti bloccano L2TP/IPsec o IKEv2. Prova un altro server, il [proxy Wi-Fi](iphone-dns-proxy.it.md) o un’[app per iPhone](iphone.it.md). VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC e WireGuard richiedono un’app. Il solo DNS cifrato non sostituisce una VPN.

## Cosa supporta iOS

[Apple elenca](https://support.apple.com/guide/platform-support/sup7e57396ba/web) L2TP, IPsec e IKEv2. Da iOS 17 a iOS 27 lo [schema dei profili Apple](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.vpn.managed.yaml) consente più voci VPN (`com.apple.vpn.managed`) in un solo profilo installato manualmente. Un controllo effettuato su Linux non garantisce che il tuo iPhone riesca a connettersi.

Per L2TP su IPsec, [Apple documenta](https://support.apple.com/guide/deployment/depae3d361d0/web) una password MS-CHAPv2 e una chiave segreta condivisa. Il telefono negozia la cifratura con il server: il profilo L2TP non può imporre un algoritmo specifico. Il controllo usa AES-128 o AES-256 con SHA-1. Apple non conferma esplicitamente Connetti su richiesta per questa configurazione L2TP, quindi connettiti manualmente.

Per le connessioni automatiche usa un profilo IKEv2 compatibile proveniente da un server di cui ti fidi. Per la configurazione manuale scegli IKEv2 in “Aggiungi configurazione VPN” e inserisci indirizzo del server, ID remoto e account. Sui sistemi attuali usa AES e SHA-2. A partire da iOS 26, Apple ha rimosso DES, 3DES e SHA-1 dalle impostazioni dei profili IKEv2.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
