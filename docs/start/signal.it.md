---
layout: guide
lang: it
title: "Signal: messaggi, chiamate e proxy TLS"
description: "Collega messaggi e chiamate di Signal tramite VPN oppure inserisci un link di un proxy TLS di Signal."
entrance: open
order: 31
---

# Signal: messaggi, chiamate e proxy TLS

[English](signal.md)

Signal non invia messaggi oppure non riesce a collegare chiamate vocali e video sulla tua rete.

## Cosa fare

1. Prova prima l’aggiramento della censura integrato in Signal (Impostazioni di Signal → Privacy → Avanzate → Aggiramento della censura), se disponibile sul tuo dispositivo.
2. Sul computer apri Proxy Workbench, scegli **Internet**, premi **Connetti** e attiva **Tutto il computer** ([Scegliere cosa passa dalla VPN](whole-computer.it.md)) così Signal Desktop e le chiamate UDP passano dalla VPN.
3. Sul telefono apri un link di un proxy Signal (`https://signal.tube/#...`) ricevuto da una persona di fiducia e conferma in Signal ([Supporto proxy Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).
4. Per avviare un tuo proxy TLS su un server, segui la guida ufficiale [Signal-TLS-Proxy](https://github.com/signalapp/Signal-TLS-Proxy). Proxy Workbench non configura automaticamente un proxy TLS di Signal.

## Su un telefono Android

1. Apri [Workbench VPN](phone-android.it.md), tocca **Per tutto** e scegli **Chiamate**.
2. Tocca **Connetti** e controlla **Altro** → **Giochi e chiamate** se la qualità della voce è instabile.

Signal cifra messaggi e chiamate end-to-end, quindi un proxy o un server VPN non può leggere il contenuto dei messaggi, anche se un proxy vede il tuo indirizzo IP. Le chiamate di Signal richiedono TCP 443 e funzionano meglio quando è consentito UDP (incluse le porte 3478 e 10000 per le chiamate di gruppo, [Supporto Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Se non ha funzionato

- I messaggi funzionano, le chiamate no. Il server potrebbe bloccare UDP. Premi **Un altro server** sul computer oppure usa **Giochi e chiamate** su Android.
- Signal Desktop resta offline. Controlla che **Tutto il computer** sia attivo.
- Il link del proxy TLS non si collega. Verifica con chi lo gestisce oppure passa alla VPN.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
