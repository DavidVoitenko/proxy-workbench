---
layout: guide
lang: it
title: "Xbox tramite VPN: hotspot, cavo o router"
description: "Xbox non ha un’impostazione proxy. Puoi usare un hotspot di Windows, un cavo dal computer o un router."
entrance: open
order: 19
---

# Xbox tramite VPN: hotspot, cavo o router

[English](xbox.md)

Xbox Series X|S e Xbox One non hanno un’impostazione proxy nel menu di rete. In Impostazioni → Generali → Impostazioni di rete → Impostazioni avanzate trovi solo IP, DNS, indirizzo MAC alternativo, porta alternativa e tag QoS. Non puoi inserire un indirizzo e una porta da un telefono o computer. Usa un computer Windows con la VPN attiva per tutto il computer oppure un router.

**Cosa serve:** una Xbox Series X|S o Xbox One e un computer Windows con Proxy Workbench oppure un router con un tuo server.

**Il pulsante che ti serve: Tutto il computer**

## Hotspot mobile su un computer Windows

Su Windows 11 24H2 o successivo, Proxy Workbench può avviare una rete Wi-Fi temporanea con la VPN con un solo pulsante:

1. Chiudi Proxy Workbench e riaprilo come amministratore.
2. Connettiti tramite un server, attiva **Tutto il computer** e **Nascondi sempre il mio indirizzo**, e rimuovi eventuali eccezioni per le app.
3. Apri **Tutti i metodi e le impostazioni → Connetti un telefono, una TV, una console o un router → TV e console** e premi **Condividi la VPN tramite Wi-Fi**.
4. Sulla Xbox collegati alla rete Wi-Fi mostrata con la nuova password e imposta manualmente i DNS `1.1.1.1` e `1.0.0.1` nelle impostazioni di rete della console.
5. Quando hai finito, premi **Disattiva la condivisione Wi-Fi e ripristina le impostazioni**. Ripristina le impostazioni DNS precedenti sulla Xbox. Mentre la condivisione è attiva, se la VPN si interrompe il traffico dalla console si ferma.

Nelle versioni precedenti di Windows puoi provare manualmente l’hotspot mobile integrato:

1. Apri Proxy Workbench su Windows e scegli **Internet** a sinistra. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download). Premi **Connetti**.
2. Apri **Tutti i metodi e le impostazioni** e attiva **Tutto il computer**. Quando Windows chiede il permesso, premi **Sì** e attendi **Tutti i browser e le app**. Vedi [scegliere cosa passa dalla VPN](whole-computer.it.md).
3. In Windows apri Impostazioni → Rete e Internet → Hotspot mobile. Scegli la connessione Internet da condividere, seleziona Wi-Fi, annota il nome della rete e la password, poi attiva Hotspot mobile.
4. Sulla Xbox premi il pulsante Xbox, apri Profilo e sistema → Impostazioni → Generali → Impostazioni di rete e collegati a quella rete Wi-Fi di Windows.

In alcune versioni di Windows, l’hotspot mobile condivide direttamente l’adattatore Wi-Fi o Ethernet fisico invece del tunnel VPN. Controlla se il negozio o le app Xbox rilevano il paese della VPN. Se Xbox mostra ancora il tuo indirizzo o paese abituale, usa il pulsante qui sopra su Windows 11 24H2+ oppure il cavo Ethernet o un router descritti sotto.

## Cavo Ethernet da un computer Windows

1. Collega la Xbox al computer Windows con un cavo Ethernet. Lascia attivo **Tutto il computer** in Proxy Workbench.
2. In Windows premi Win+R, scrivi `ncpa.cpl` e premi Invio. Apri Proprietà dell’adattatore di rete VPN attivo, vai alla scheda Condivisione, consenti ad altri utenti della rete di collegarsi tramite la connessione Internet di questo computer e scegli l’adattatore Ethernet collegato alla Xbox.
3. Sulla Xbox apri Profilo e sistema → Impostazioni → Generali → Impostazioni di rete → Impostazioni avanzate. Lascia Impostazioni IP e Impostazioni DNS su Automatico.

## Un router

È il modo più affidabile per Xbox e il computer può restare spento. Serve [un tuo server](i-have-a-key.it.md). In Proxy Workbench apri **Tutti i metodi e le impostazioni → Connetti un telefono, una TV, una console o un router** → **Router** e salva un file per WireGuard o OpenClash. Vedi [TV, console o router](tv-console-router.it.md) e [configurare il router](../phone/other-devices.md#router).

Se hai un computer Linux sempre acceso collegato al router con un cavo Ethernet e con Docker, puoi usare anche [VPN per tutta la casa](home-gateway.it.md): imposta IP, gateway e DNS della Xbox in modo che puntino a quel container senza modificare il router. Per il gioco online e la chat vocale su UDP, un tuo server resta migliore di uno gratuito.

## Xbox Cloud Gaming

Secondo i [requisiti di Microsoft](https://support.xbox.com/en-US/help/games-apps/cloud-gaming/getting-started-cloud-gaming), il cloud gaming richiede almeno 20 Mbps in download (fino a 18 Mbps per 1080p e fino a 30 Mbps per 1440p), bassa latenza e poca perdita di pacchetti via Ethernet o Wi-Fi a 5 GHz. Sul computer controlla [Velocità e indirizzo](check-connection.it.md); su Android apri **Altro → Giochi e chiamate** e **Altro → Velocità e indirizzo** ([Android](phone-android.it.md)). I server gratuiti raramente reggono uno streaming stabile; usa [un tuo server](i-have-a-key.it.md).

## Come verificare che funzioni

Esegui Test connessione di rete nelle Impostazioni di rete Xbox, poi apri il negozio o un’app video. Se il negozio o il servizio rileva il paese della VPN e non il tuo indirizzo abituale, il traffico passa dalla VPN.

## Cosa passa e come tornare indietro

- Quando il tunnel di Windows o il router gestisce il traffico della Xbox, il negozio, i video e i download passano dalla VPN; il gioco online e la chat vocale su UDP funzionano meglio con un tuo server sul router.
- Quando hai finito, disattiva Hotspot mobile o la condivisione della connessione Internet in Windows e ricollega Xbox al Wi-Fi di casa.

## Se non ha funzionato

- **Xbox mostra ancora il tuo indirizzo abituale.** L’hotspot mobile di Windows potrebbe aver aggirato la VPN. Condividi la connessione dell’adattatore VPN tramite cavo Ethernet o usa un router.
- **Il gioco online o la chat vocale non funziona.** Spesso dipende da UDP o dal NAT di un server gratuito. Prova un altro server o un tuo server sul router.
- **Internet non funziona dopo aver scollegato il cavo.** Ricollega Xbox al Wi-Fi di casa e controlla che Impostazioni IP e Impostazioni DNS siano su Automatico.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
