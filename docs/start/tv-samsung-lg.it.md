---
layout: guide
lang: it
title: "TV Samsung e LG tramite VPN"
description: "La nostra app VPN non si installa su Tizen o webOS. Usa un gateway di casa, oppure un computer o un telefono vicino alla TV."
entrance: open
order: 20.3
---

# TV Samsung e LG tramite VPN

[English](tv-samsung-lg.md)

Le TV Samsung usano Tizen e le TV LG usano webOS. La nostra app non si può installare su queste TV. Le loro impostazioni di rete permettono di inserire indirizzo, maschera, gateway e DNS ([Samsung](https://www.samsung.com/us/support/troubleshoot/TSG10002209/), [LG](https://www.lg.com/us/support/help-library/lg-tv-how-to-manually-change-the-dns-server-settings--20150576570174)), ma non hanno un menu per il proxy HTTP, quindi non puoi inserire indirizzo e porta del nostro programma.

## Tramite il gateway di casa

**Cosa ti serve:** un computer Linux sempre acceso e collegato al router via cavo. Prima [configura il gateway](home-gateway.it.md): ti mostrerà i quattro numeri per la TV.

1. Samsung: apri Impostazioni → Generali (o Connessione) → Rete → Stato rete → Impostazioni IP. Imposta Impostazione IP e Impostazione DNS su Inserisci manualmente.
2. LG con webOS 6 o successivo: apri Tutte le impostazioni → Generali → Rete, scegli la connessione cablata o Wi-Fi, poi Modifica (per il Wi-Fi: Impostazioni Wi-Fi avanzate). Disattiva Imposta automaticamente. Sui modelli più vecchi parti da Tutte le impostazioni → Rete o Connessione.
3. Inserisci indirizzo IP, subnet mask, gateway e DNS mostrati dal gateway e connettiti.
4. Per tornare indietro, rimetti tutto su automatico.

Controlla anche [IPv6](home-gateway.it.md#controlla-ipv6) nel router, altrimenti parte del traffico passa fuori dalla VPN.

<a id="through-a-windows-computer"></a>

## Tramite un computer Windows

La TV si collega alla rete Wi-Fi creata dal computer.

1. In Proxy Workbench scegli **Internet**, premi **Connetti**, apri **Tutti i metodi e le impostazioni** e attiva **Tutto il computer**. Premi **Sì** quando Windows te lo chiede.
2. In Windows apri Impostazioni → Rete e internet → Hotspot mobile e attivalo.
3. Sulla TV collegati a quella rete Wi-Fi.

Alcune versioni di Windows condividono la connessione normale fuori dalla VPN. Se la TV mostra ancora il tuo solito paese, usa il gateway o un [cavo dal computer](xbox.it.md#cavo-ethernet-da-un-computer-windows).

## Mostra lo schermo di un computer o di un telefono

Così il video viene riprodotto sul tuo dispositivo, tramite la sua VPN, e la TV mostra solo l’immagine.

- Il modo più semplice è un cavo HDMI da un computer.
- Senza cavo: da Windows premi [Win+K](https://support.microsoft.com/en-us/windows/hardware/display-graphics/screen-mirroring-and-projecting-to-your-pc-or-wireless-display), da un Mac usa il [mirroring dello schermo](https://support.apple.com/guide/mac-help/stream-video-and-audio-with-airplay-mchld7e543a0/mac), da un telefono usa il [mirroring Samsung](https://www.samsung.com/us/support/answer/ANS10001896/) o il [mirroring LG](https://www.lg.com/us/support/help-library/mirror-your-smartphone-to-your-lg-tv-wirelessly--20155311499809). Non tutti i modelli supportano ognuna di queste opzioni.
- Duplica l’intero schermo. Il pulsante di trasmissione dentro un video fa caricare il video direttamente alla TV, fuori dalla VPN.
- Samsung consiglia di disattivare la VPN se il mirroring segnala un errore nelle impostazioni VPN. In quel caso usa il cavo. Alcuni servizi a pagamento vietano il mirroring.

L’hotspot di un telefono non serve: la nostra app mobile condivide la VPN tramite indirizzo e porta, e queste TV non permettono di inserirli.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
