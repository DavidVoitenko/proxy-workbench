---
layout: guide
lang: it
title: "Aprire i siti bloccati su un telefono Android"
description: "Installa un’app e premi un pulsante. Per cominciare non servono computer, chiavi o account."
entrance: open
order: 5
---

# Aprire i siti bloccati su un telefono Android

[English](phone-android.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Serve Workbench VPN in una versione successiva alla 3.3.3.** La versione 3.3.3 funziona solo con un tuo server Trojan/TLS e non ha questo pulsante. Se nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases) non c’è niente di più recente, aspetta la prossima.
<!-- {% endcomment %} -->

Il telefono ha un’app tutta sua, Workbench VPN. Per cominciare non ti servono computer, chiavi o account. È fatta per i telefoni con Android 10 o successivo.

> **L’app è nuova.** Nessuno l’ha ancora provata su telefoni veri, quindi sul tuo potrebbe non funzionare. Puoi eliminarla in qualsiasi momento.

**Il pulsante che ti serve: Attiva (Turn on)**

## Cosa fare

1. Sul telefono apri la [pagina di download](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e tocca il file per Android. Il suo nome finisce con `.apk`. Prendilo solo da lì, mai da una chat.
2. Apri il file scaricato. Android ti chiede se il browser può installare app. Dai il permesso e tocca **Installa**.
3. Togli di nuovo quel permesso: nelle impostazioni del telefono cerca «app sconosciute», scegli il tuo browser e disattiva il permesso. Così nessun sito potrà proporti un’app in questo modo.
4. Apri **Workbench VPN**, trova il riquadro **Internet aperto** (Open internet) e tocca **Attiva** (Turn on).
5. Android avvisa che l’app potrà monitorare il tuo traffico. Lo dice per ogni VPN. Accetta. L’app dice **Aggiramento attivo · senza server** (Bypass is on · no server).
6. Apri il sito che prima non si apriva.

<!-- screenshot: ../assets/screenshots/open/android-on.it.png | alt: Workbench VPN su un telefono dice: Aggiramento attivo, senza server -->

Questo modo nasconde al filtro il nome del sito. Il tuo indirizzo IP, cioè il numero della tua connessione, resta lo stesso. Per questo ad alcuni siti serve anche una chiave.

## Se un sito ancora non si apre, aggiungi una chiave

1. Copia [la chiave](i-have-a-key.it.md) sul telefono.
2. Tocca **Aggiungi link o un abbonamento** (Add links or a subscription), poi **Incolla dagli appunti** (Paste from the clipboard) e **Avanti** (Next). L’app mostra cosa ha trovato. Qui una chiave si chiama «nodo» (node).
3. Tocca **Aggiungi i nodi** (Add the nodes), poi **Attiva** (Turn on). L’app dice **Connesso** (Connected).

## Se non ha funzionato

- **Il telefono mostra un avviso sul file.** «Sviluppatore sconosciuto» è normale per un’app che non viene dallo store. Se il telefono fa il nome di un virus o dice che l’app è dannosa, fermati e non disattivare la protezione.
- **Il file non si installa.** Nelle impostazioni, sotto **Informazioni sul telefono**, controlla che ci sia Android 10 o successivo. La versione va bene? Scrivi il messaggio su un foglio e [chiedi a noi](it-does-not-work.it.md).
- **Vuoi vedere cosa è bloccato.** Disattiva l’app e tocca **Prova l’aggiramento** (Test the bypass). L’app prova YouTube, Discord e Instagram.
- **È attiva un’altra VPN.** Android ne permette una sola. Disattiva l’altra.
- **L’app della banca non vuole funzionare.** Tocca **Disattiva** (Turn off) mentre la usi.
- **Si aprono solo banche e servizi pubblici.** Leggi [Si aprono solo pochi siti consentiti](allowed-sites-only.it.md).
- **Si comporta in modo strano.** Per favore, [raccontaci cosa è successo](it-does-not-work.it.md). Ci aiuta a correggere l’app anche per gli altri.
