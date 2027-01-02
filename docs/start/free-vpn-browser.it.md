---
layout: guide
lang: it
title: "Estensione VPN gratis per Chrome, Edge e Firefox"
description: "Carica l’estensione open source per browser senza installare programmi desktop né diritti di amministratore su Chrome, Edge, Brave, Opera o Firefox."
entrance: open
order: 66
---

# Estensione VPN gratis per Chrome, Edge e Firefox

[English](free-vpn-browser.md)

L’estensione per browser di Proxy Workbench fa passare solo il traffico di questo browser attraverso proxy gratuiti verificati, il tuo proxy o il gateway locale. È gratuita, open source, non richiede account e funziona senza installare programmi sul computer e senza diritti di amministratore.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.it.html">Scarica Proxy Workbench</a></p>

## Come caricare l’estensione per browser

1. Scarica l’archivio ZIP per il tuo browser dalla [guida all’estensione](extension.it.md#scarica-larchivio) (Chrome/Edge/Brave/Opera/Vivaldi/Yandex oppure Firefox 109+) ed estrailo in una cartella che non cancellerai.
2. **Chrome, Edge, Brave, Opera:** apri `chrome://extensions` (oppure `edge://extensions`, `brave://extensions`, `opera://extensions`), attiva **Modalità sviluppatore**, fai clic su **Carica estensione non pacchettizzata** e scegli la cartella con `manifest.json`.
3. **Firefox:** apri `about:debugging#/runtime/this-firefox`, fai clic su **Carica componente aggiuntivo temporaneo…** e scegli `manifest.json` (Firefox rimuove i componenti aggiuntivi temporanei alla chiusura, quindi ricaricalo dopo il riavvio).
4. Fai clic sull’icona dell’estensione, scegli **Gratuiti verificati** (oppure **Il mio proxy** / **Gateway locale**), seleziona **Paese** e premi **Connetti**.
5. Leggi una volta l’avviso sui proxy gratuiti, aspetta che il badge mostri **ON** e premi **Disconnetti** quando hai finito.

I proxy gratuiti appartengono a sconosciuti e funzionano solo con `https://` e `wss://` (i normali indirizzi `http://` vengono bloccati sui siti selezionati). Non inserire mai password e non aprire la banca tramite questi proxy ([È sicuro?](is-it-safe.it.md)). Puoi anche scegliere **Solo questo sito**, **Solo questa scheda** (Firefox), **Solo siti nell’elenco**, **Escludi dal proxy** e **Limita WebRTC durante la connessione** ([guida completa](extension.it.md)).

## L’estensione protegge anche gli altri programmi sul computer?

No. Un’estensione per browser è un proxy solo per quel browser, non una VPN per tutto il dispositivo. Gli altri browser e i programmi desktop si collegano direttamente. Per tutto il computer installa l’app desktop ([guida Connetti](connect.it.md), [Tutto il computer](whole-computer.it.md)).

## Perché non è ancora nel Chrome Web Store o su Firefox Add-ons?

L’estensione non è ancora pubblicata negli store dei browser, quindi si carica manualmente dall’archivio ZIP ufficiale. Gli aggiornamenti non arrivano in automatico: scarica il nuovo archivio, sostituisci i file nella stessa cartella e ricarica l’estensione dalla sua scheda.

## E Safari su Mac?

Nessuno dei due archivi funziona su Safari, perché Safari richiede un’estensione nativa separata e la firma Apple. Installa invece l’app desktop per Mac; Safari usa automaticamente il proxy di sistema ([guida Safari su Mac](safari-mac.it.md)).

## Se non ha funzionato

- **Non riesci ad attivare la Modalità sviluppatore.** Una regola aziendale o scolastica blocca le estensioni manuali in questo browser.
- **Nessun proxy funzionante trovato dopo 12 tentativi.** Scegli un altro paese, fai clic su **Aggiorna elenco** o riprova più tardi.
- **La banca o un sito locale non si apre.** Aggiungi il dominio a **Escludi dal proxy** e fai clic su **Salva**.
- **GitHub e i mirror sono bloccati.** Usa invece la modalità **Il mio proxy** o **Gateway locale**.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
