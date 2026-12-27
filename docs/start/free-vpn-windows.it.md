---
layout: guide
lang: it
title: "VPN gratis per Windows senza registrazione"
description: "Installa Proxy Workbench su Windows 10 o 11 senza account né pubblicità, verifica il file e connettiti con un pulsante."
entrance: open
order: 61
---

# VPN gratis per Windows senza registrazione

[English](free-vpn-windows.md)

Proxy Workbench è una VPN gratuita e open source per Windows 10 e 11 (64 bit), senza account, senza pubblicità e senza documenti. Premi **Connetti** e l’app cerca un server o un proxy funzionante, mantenendo le impostazioni del browser facili da ripristinare.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.it.html">Scarica Proxy Workbench</a></p>

## Come connettersi su Windows

1. Scarica il programma di installazione per Windows (o l’archivio portatile) dalla [pagina di download](https://proxyworkbench.com/download.it.html) e confronta il checksum SHA-256 prima di aprirlo. Puoi usare anche PowerShell: `irm https://proxyworkbench.com/install.ps1 | iex` ([dettagli comando unico](connect.it.md#one-command)).
2. Avvia il file. Se Windows mostra “Windows ha protetto il PC”, fai clic su **Ulteriori informazioni** e **Esegui comunque** ([perché appare l’avviso](../program/download-warnings.md#if-your-system-warns-about-a-download)).
3. Apri Proxy Workbench, scegli **Internet** a sinistra e premi **Connetti**.
4. Leggi l’avviso iniziale sui server gratuiti: sono gestiti da sconosciuti che vedono quali siti apri. Premi **Capito, connetti** oppure **Solo senza server altrui** per saltarli.
5. Aspetta **Sei connesso** oppure **Attivo, senza server**. Per le app fuori dal browser attiva [**Tutto il computer**](whole-computer.it.md). Premi **Disconnetti** quando hai finito.

I server gratuiti appartengono a sconosciuti: vanno bene per pagine pubbliche e video, non per password, banca o documenti di lavoro ([È sicuro?](is-it-safe.it.md)). Il codice sorgente è aperto con licenza AGPL-3.0-only.

## Perché Windows SmartScreen avvisa sul programma di installazione?

La versione per Windows non ha ancora una firma digitale a pagamento, quindi SmartScreen mostra “Autore sconosciuto” anche per il file autentico. Controlla prima il checksum SHA-256 sulla pagina di download e non disattivare mai Smart App Control né gli avvisi dell’antivirus.

## Funziona su Windows 7 o con Smart App Control?

Proxy Workbench non gira su Windows 7; un PC più vecchio può invece condividere la connessione di un computer più recente sulla stessa rete di casa ([guida Windows 7](windows-7.it.md)). Smart App Control blocca le app non firmate, quindi lascialo attivo e usa un altro computer o un [telefono Android](phone-android.it.md).

## Posso far passare un solo programma Windows dalla VPN?

Sì. In **Tutti i metodi e le impostazioni → Scegliere quali siti passano dalla connessione → Programmi**, scegli **Solo questi programmi via VPN**, aggiungi il programma e attiva **Tutto il computer, tutti i programmi (VPN)** ([dettagli](one-program.it.md)).

## Se non ha funzionato

- **L’antivirus rimuove `mihomo-`.** È il componente di rete open source incluso nell’app. Segui [i passaggi esatti](../program/download-warnings.md#the-antivirus-removes-only-the-network-component) invece di disattivare l’antivirus.
- **Solo il browser usa la VPN.** Attiva [**Tutto il computer**](whole-computer.it.md) e conferma la finestra di permesso di Windows.
- **Niente internet dopo un arresto anomalo.** Riapri Proxy Workbench così ripristina le impostazioni del proxy, oppure leggi [Ripristina internet dopo una VPN](fix-internet.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
