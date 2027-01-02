---
layout: guide
lang: it
title: "Signal: messaggi, chiamate e proxy TLS"
description: "Collega Signal tramite VPN, apri il link di un proxy o avvia un tuo proxy TLS di Signal su Linux."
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

## Avvia il tuo proxy Signal

1. Servono Docker su Linux, un dominio che punti al server e un certificato già esistente per quel nome in `/etc/letsencrypt/live/`. Usa un indirizzo con la porta TCP 443 libera. Chiunque possa raggiungere quella porta può usare il proxy per Signal.
2. Sostituisci entrambi gli esempi con l’indirizzo IPv4 e il dominio del tuo server. Esegui il comando nel terminale del server.

   ```sh
   proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --confirm
   ```

3. Controlla il piano e scrivi `yes` per avviare. Senza `--confirm` vedi solo il piano. Inquadra il QR oppure apri sul telefono il link mostrato. Conferma in Signal. Condividi il link in privato.
4. Per terminare, disattiva il proxy in Signal ed esegui il comando mostrato con `--stop`. Vedi la [guida per il server](../gateway/whatsapp-proxy.md) per il rinnovo del certificato e il [progetto ufficiale di Signal](https://github.com/signalapp/Signal-TLS-Proxy) per la sua procedura di installazione.

## Su un telefono Android

1. Apri [Workbench VPN](phone-android.it.md), tocca **Per tutto** e scegli **Chiamate**.
2. Tocca **Connetti** e controlla **Altro** → **Giochi e chiamate** se la qualità della voce è instabile.

Signal cifra messaggi e chiamate end-to-end, quindi un proxy o un server VPN non può leggere il contenuto dei messaggi, anche se un proxy vede il tuo indirizzo IP. Le chiamate di Signal richiedono TCP 443 e funzionano meglio quando è consentito UDP (incluse le porte 3478 e 10000 per le chiamate di gruppo, [Supporto Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Se non ha funzionato

- I messaggi funzionano, le chiamate no. Il server potrebbe bloccare UDP. Premi **Un altro server** sul computer oppure usa **Giochi e chiamate** su Android.
- Signal Desktop resta offline. Controlla che **Tutto il computer** sia attivo.
- Il link del proxy TLS non si collega. Verifica con chi lo gestisce oppure passa alla VPN.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
