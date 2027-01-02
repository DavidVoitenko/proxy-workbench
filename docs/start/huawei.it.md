---
layout: guide
lang: it
title: "VPN su un telefono o tablet Huawei"
description: "Verifica se il tuo dispositivo Huawei usa EMUI/HarmonyOS 2–4 o HarmonyOS NEXT (5+) per installare Workbench VPN o usare un proxy."
entrance: open
order: 2.3
---

# VPN su un telefono o tablet Huawei

[English](huawei.md)

Vuoi usare Workbench VPN su un dispositivo Huawei, ma non è chiaro se il file `.apk` si può installare o se serve un proxy da un computer.

## Controlla la compatibilità con Android

Apri Impostazioni → Info sul telefono (vedi [Supporto Huawei](https://consumer.huawei.com/en/support/) e [Huawei Developers](https://developer.huawei.com/consumer/en/)):

| Versione di sistema | Può eseguire Workbench VPN? | Cosa fare |
| --- | --- | --- |
| EMUI da 8 a 14 | Se supporta Android 8 o successivo | Installa Workbench VPN seguendo i passaggi sotto |
| HarmonyOS da 2 a 4 con supporto app Android | Se supporta Android 8 o successivo | Installa Workbench VPN seguendo i passaggi sotto |
| EMUI 5 o precedente (Android 7 o precedente) | No | Usa il proxy Wi-Fi da un [computer](tv-console-router.it.md) o da [un altro telefono](share-from-phone.it.md) |
| HarmonyOS NEXT / HarmonyOS 5+ | No | Non esegue file Android `.apk`; usa un proxy da un [computer](tv-console-router.it.md), da [un altro telefono](share-from-phone.it.md) o da un [router](home-router.it.md) |

## Installa su EMUI 8+ o HarmonyOS 2–4 (Android)

1. Apri la [pagina di download](https://proxyworkbench.com/download.it.html#android) e scarica il file `ARM64` `.apk`.
2. Apri Impostazioni → Sicurezza (o Sicurezza e privacy) → Altre impostazioni → Installa app da fonti esterne e autorizza il browser.
3. Apri il file `.apk` scaricato. Se HarmonyOS App Guard avvisa che l’app non proviene da AppGallery, procedi solo se l’hai scaricata dalla nostra pagina ufficiale e hai controllato lo SHA-256.
4. Apri Workbench VPN, tocca **Inizia**, poi **Connetti**, e accetta la richiesta VPN.
5. Disattiva l’autorizzazione per le fonti esterne del passaggio 2. Facoltativamente apri Impostazioni → Batteria → Avvio app, trova Workbench VPN, disattiva Gestisci automaticamente e lascia attivo Esecuzione in background così il telefono non chiude la VPN.

I server gratuiti appartengono a sconosciuti che possono vedere quali siti visiti. Evita banche e password su quei server ([Quanto è sicuro?](is-it-safe.it.md)).

## Se non ha funzionato

- Il file non si apre o risulta incompatibile. Il dispositivo potrebbe usare HarmonyOS NEXT (5+) oppure EMUI 5 o precedente. Usa un proxy Wi-Fi da un [computer](tv-console-router.it.md) o da un [telefono Android](share-from-phone.it.md), oppure un [router con un tuo server](home-router.it.md).
- Il sistema segnala malware o un virus. Fermati subito e non aggirare l’avviso; verifica lo SHA-256 del file sulla pagina di download.
- La VPN si disconnette quando si spegne lo schermo. Controlla l’impostazione Avvio app nelle impostazioni della batteria (passaggio 5).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
