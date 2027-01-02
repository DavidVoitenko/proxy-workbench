---
layout: guide
lang: it
title: "Controlla la velocità e l’indirizzo"
description: "Un pulsante mostra quanto è veloce il server, come i siti vedono il suo indirizzo e se qualcosa passa fuori dalla VPN."
entrance: open
order: 13
---

# Controlla la velocità e l’indirizzo

[English](check-connection.md)

Sei connesso e vuoi sapere se il server è buono? Un solo pulsante risponde a tre domande: è veloce, i siti accettano il suo indirizzo e qualcosa passa fuori dalla VPN?

**Il pulsante che ti serve: Velocità e pulizia**

## Verifica la connessione in questo browser

Apri [VPN attiva?](https://proxyworkbench.com/vpn-check.it.html). **Verifica approfondita** è facoltativa: controlla il DNS tramite bash.ws, WebRTC tramite Cloudflare STUN e il tuo indirizzo visibile tramite Cloudflare. Questi servizi vedono l’indirizzo usato per il test. Chiudi la pagina per finire. Il risultato del browser non conferma come si connettono le altre app.

Sul computer, **Dall’indirizzo di uscita** significa che l’app ha controllato l’indirizzo visto dai siti. **Dall’elenco** e **Dal nome o indirizzo del server** sono indicazioni orientative. Guarda l’ora del controllo. **Non ancora verificato** significa che non c’è ancora una misurazione.

## Su un computer

1. Apri Proxy Workbench e a sinistra scegli **Internet**. Non hai ancora l’app? [Scaricala](https://proxyworkbench.com/download.it.html) e [aprila in sicurezza](../program/download-warnings.md#if-your-system-warns-about-a-download). Premi **Connetti**.
2. Premi **Velocità e pulizia**. Le tre schede si compilano una dopo l’altra, di solito in meno di mezzo minuto.
3. Un risultato non va bene? Premi **Un altro server** nella scheda: l’app passa al successivo e ripete il controllo.

<img src="../assets/screenshots/open/speed-check.it.webp" alt="Tre schede: velocità, indirizzo pulito e perdite" width="440">

## Su un telefono Android

1. In [Workbench VPN](phone-android.it.md), aspetta **Connesso**, poi tocca **Altro** e **Velocità e indirizzo**. La scheda con il traffico nella pagina principale apre la stessa pagina.
2. Tocca **Verifica**. Ci vuole circa mezzo minuto e fino a 25 MB. Con la rete mobile l’app chiede prima il permesso.
3. Il risultato non va bene? Tocca **Un altro server** e scegli un altro paese o server.

## Che cosa significano le parole

- **Velocità.** Il risultato migliore basta per i video in 4K, **Buona** per quelli in HD, **Lenta** solo per siti e messaggi.
- **Pulizia dell’indirizzo.** L’indirizzo del server è nelle liste nere? I siti lo scambiano per una VPN? Con un server gratuito succede spesso: ChatGPT e i negozi potrebbero chiederti di dimostrare che non sei un robot. Se è nelle liste nere, scegli un altro server.
- **Perdite.** I siti riescono a vedere il tuo indirizzo oltre la VPN? **C’è una perdita**: connettiti di nuovo. Se continua, scegli un altro server.
- **Impossibile stabilirlo, non chiaro, non verificato.** Non significa che il server sia guasto: un servizio non ha risposto oppure due servizi non sono d’accordo. Riprova più tardi.

**Da sapere.** Un indirizzo pulito non rende onesto uno sconosciuto: non usare server gratuiti per password o banca. L’app chiede a servizi esterni informazioni sull’indirizzo del server. La pagina [Privacy](../privacy.md) spiega quali.

## Se non ha funzionato

- **È tutto lento, con qualunque server.** Disconnettiti e ripeti il controllo. L’app misurerà la tua normale connessione.
- **Un sito non ti fa entrare anche se l’indirizzo è pulito.** Potrebbe rifiutare tutti gli indirizzi dei centri dati. [Un tuo proxy](own-proxy.it.md) con indirizzo di casa spesso aiuta di più.
- **Chiamate nel browser.** Il controllo sul telefono non vede le perdite dentro un browser. Quello sul computer controlla solo il browser in cui apri la pagina.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
