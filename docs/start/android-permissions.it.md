---
layout: guide
lang: it
title: "Quali permessi servono a Workbench VPN su Android?"
description: "Scopri perché Android chiede accesso alla VPN, alla fotocamera, alle notifiche e agli aggiornamenti."
entrance: open
order: 2.1
---

# Quali permessi servono a Workbench VPN su Android?

[English](android-permissions.md)

Il telefono dice che l’app può monitorare il traffico e devi decidere se consentirlo.

1. Controlla che la richiesta sia comparsa dopo aver toccato **Connetti** in [Workbench VPN](phone-android.it.md). Se non hai avviato una connessione, annulla.
2. Decidi a chi affidare la connessione. L’accesso VPN permette all’app di instradare il traffico. Chi gestisce un server può vedere quali siti visiti. [Chi vede cosa](is-it-safe.it.md)
3. Confronta le altre richieste con l’elenco qui sotto. Controlla i permessi nelle impostazioni del telefono seguendo le [istruzioni di Android](https://support.google.com/android/answer/9431959).

## A cosa servono i permessi

| Permesso | Scopo |
| --- | --- |
| Internet e stato della rete | Connettersi ai server e rilevare i cambi di rete. |
| Servizio in primo piano e tipo speciale per le VPN | Mantenere attiva la connessione quando esci dall’app. |
| Notifiche | Mostrare lo stato della connessione e i controlli VPN. |
| Avvio dopo il riavvio | Controllare lo stato precedente della VPN e riconnettersi oppure avvisarti che la VPN è disattivata. |
| Fotocamera | Scansionare un codice QR quando lo chiedi. In alternativa puoi incollare un link. |
| Biometria | Chiedere al sistema di verificare la tua identità se hai attivato il blocco dell’app. |
| Installazione di pacchetti e aggiornamento senza ulteriore richiesta | Passare ad Android un aggiornamento verificato di Workbench VPN. Se consentito, Android può installarlo automaticamente. |

Per farti scegliere le app, la VPN chiede ad Android quali app sono installate. I loro nomi restano sul tuo telefono. L’elenco dei permessi in [AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) non include microfono, contatti, messaggi, posizione né accesso a tutti i file. Se apri un file scelto da te, l’app accede solo a quel file. Vedi [Privacy](../privacy.md) per sapere cosa salva e cosa contatta l’app.

## Se una richiesta ti sembra insolita

Annulla e [controlla da dove proviene l’app](phone-android.it.md). Non concedere permessi extra se qualcuno te lo chiede in una chat. Per chiedere aiuto, condividi solo il testo della richiesta senza codici né dati personali.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
