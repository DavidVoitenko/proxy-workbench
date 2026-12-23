---
layout: guide
lang: it
title: "Un sito o un’app di messaggistica non si apre"
description: "Scrivi l’indirizzo, scopri cosa impedisce di aprirlo e trova il pulsante che può aiutarti."
entrance: open
order: 1
---

# Un sito o un’app di messaggistica non si apre

[English](site-does-not-open.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Serve una versione successiva alla 3.3.3.** Il numero è in fondo alla pagina dell’app. Se nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases) non c’è niente di più recente, questi pulsanti non sono ancora nell’app.
<!-- {% endcomment %} -->

Scrivi l’indirizzo. L’app scopre cosa impedisce di aprirlo e ti propone un pulsante che può aiutarti. Questa pagina è per il computer. Se usi un telefono, comincia da [Android](phone-android.it.md) o [iPhone](phone-iphone.it.md).

**Il pulsante che ti serve: Scopri**

## Cosa fare

1. Apri Proxy Workbench. Compare come una pagina nel browser. Non hai ancora l’app? [Scaricala](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [aprila in sicurezza](../download-warnings.md#if-your-system-warns-about-a-download) (in inglese).
2. A sinistra scegli **Internet aperto**. La prima volta l’app ti chiede cosa vuoi fare: premi **Aprire siti bloccati**.
3. Premi **Perché questo sito non si apre?** Compare una casella per l’indirizzo.
4. In **Indirizzo del sito** scrivi il sito, per esempio `example.org`. Per un’app di messaggistica scrivi il suo sito web: `whatsapp.com`, `signal.org` o `discord.com`. Telegram ha [un pulsante tutto suo](telegram.it.md).
5. Premi **Scopri**. Dopo una breve attesa vedi il motivo, spiegato in parole semplici, e sotto un pulsante verde.
6. Premi quel pulsante verde e segui il messaggio che c’è accanto.
7. Ricarica la pagina del sito.

<!-- screenshot: ../assets/screenshots/open/why-result.it.png | alt: Il motivo per cui un sito non si apre e un pulsante verde che può aiutare -->

## Quali pulsanti puoi vedere

- **Apri un sito senza server.** L’app cerca un modo gratuito per aggirare il blocco. Quando dice che il modo è attivo, premi **Usa per il browser e la maggior parte dei programmi**.
- **Aggiungi una chiave.** Questo sito si apre solo passando da un server in un altro paese. [Ho una chiave](i-have-a-key.it.md) · [Non ho una chiave](no-key.it.md)
- **Apri tramite la connessione.** Hai già una chiave e l’app la userà.
- **Cambia indirizzo IP.** La rete non c’entra: è il sito stesso che non ti lascia entrare.

## Se non ha funzionato

- **«Da qui il sito si apre».** La tua rete non lo blocca. Ricarica la pagina o disattiva le estensioni del browser.
- **Il sito web si apre, ma l’app di messaggistica no.** L’app usa anche altri indirizzi. [Connettiti con una chiave](i-have-a-key.it.md).
- **«È un’ipotesi».** Alcune prove non hanno avuto risposta. Aspetta un minuto e premi di nuovo **Scopri**.
- **Si aprono solo banche e servizi pubblici.** Leggi [Si aprono solo pochi siti consentiti](allowed-sites-only.it.md).
- **A sinistra non c’è «Internet aperto».** Esiste solo nelle versioni successive alla 3.3.3. Il numero della tua è in fondo alla pagina dell’app. Le nuove versioni compaiono nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases).
- **Il problema è un altro.** Leggi [Non funziona: cosa fare](it-does-not-work.it.md).

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
