---
layout: guide
lang: it
title: "Passare l’app e le chiavi senza internet"
description: "Porta l’app e le tue chiavi su un altro computer con una chiavetta USB."
entrance: open
order: 11
---

# Passare l’app e le chiavi senza internet

[English](without-internet.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Serve una versione successiva alla 3.3.3.** Il numero è in fondo alla pagina dell’app. Se nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases) non c’è niente di più recente, questi pulsanti non sono ancora nell’app.
<!-- {% endcomment %} -->

L’altra persona non riesce ad aprire la pagina di download o un messaggio con una chiave. Portale tutto su una chiavetta USB. Le chiavi viaggiano in un file protetto da una password.

> **Sei tu a ricevere una chiavetta?** Accettala solo da una persona che conosci. Un programma sulla chiavetta di uno sconosciuto può fare qualsiasi cosa sul tuo computer. A controllare prima l’app è chi porta la chiavetta: vedi il passaggio 1.

**Il pulsante che ti serve: Crea un file**

## Sul tuo computer

1. Scarica l’app per l’altro computer, Windows o Mac, dalla [pagina di download](https://davidvoitenko.github.io/proxy-workbench/download.it.html). [Confronta la sua somma di controllo](../download-warnings.md#step-2-compare-the-checksum) (in inglese) e copia il file sulla chiavetta.
2. In Proxy Workbench scegli **Internet aperto**, poi **Il telefono e altre persone** e **Passa l’app e le chiavi senza internet**.
3. In **Quali chiavi passare** scegli una chiave, oppure tutte quelle che funzionano.
4. Premi **Crea un file**. Vedi dove è stato salvato il file (il suo nome finisce con `.pwopen`) e una password.
5. Copia quel file sulla chiavetta. Scrivi la password su un foglio e tienilo separato dalla chiavetta.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.it.png | alt: Il file con le chiavi è salvato e l’app mostra la sua password -->

## Sull’altro computer

1. Copia l’app dalla chiavetta e [aprila in sicurezza](../download-warnings.md#step-3-open-the-file) (in inglese). Copia anche il file `.pwopen`.
2. Vai nello stesso punto dell’app e premi **Ho ricevuto un file**.
3. Fai clic sul campo **Il file che hai ricevuto (.pwopen)** e scegli il file.
4. Scrivi la password. Premi **Verifica il file**, poi **Aggiungi le chiavi e salva i file**.
5. Premi **Connetti**.

La prima connessione scarica comunque circa 20 MB da GitHub, quindi quel computer ha bisogno, una volta, di una rete aperta.

## Se non ha funzionato

- **Non trovi il file salvato.** Forse la sua cartella è nascosta. Premi **Copia** accanto al percorso. Su Mac premi Cmd+Maiusc+G nel Finder e incolla. Su Windows incolla nella barra dell’indirizzo di una cartella, cancella il nome del file alla fine e premi Invio.
- **«Il componente per la connessione non è stato scaricato».** Lì GitHub è bloccato. Collega quel computer una volta a un’altra rete, per esempio a casa di un amico.
- **La password non va bene.** Confrontala con il foglio, gruppo per gruppo. Non contiene mai le lettere I, L, O o U.
- **I due dispositivi sono nella stessa stanza.** **Condividi via Wi-Fi** fa la stessa cosa senza chiavetta.
- **L’altra persona ha un telefono.** Copia sul telefono, con un cavo, il file per Android. [Funziona senza chiave](phone-android.it.md). Per un iPhone la chiave si passa con [un codice sul tuo schermo](phone-iphone.it.md).

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
