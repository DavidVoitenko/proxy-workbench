---
layout: guide
lang: it
title: "DNS cifrato in un solo file e proxy Wi-Fi su una riga"
description: "Cosa offre già Proxy Workbench per un iPhone senza app: un profilo DNS cifrato e un proxy Wi-Fi automatico su una riga."
entrance: open
order: 14.6
---

# DNS cifrato in un solo file e proxy Wi-Fi su una riga

[English](iphone-dns-proxy.md)

Entrambe le opzioni esistono già in Proxy Workbench e funzionano tramite un computer sulla stessa rete Wi-Fi: il profilo DNS cifrato si avvia dal terminale, mentre il proxy Wi-Fi su una riga si trova direttamente nell’app per computer. Nessuna delle due sostituisce una VPN completa fuori dalla rete Wi-Fi di casa.

## DNS cifrato in un solo file (iOS 14 e versioni successive)

Un profilo `.mobileconfig` cifra le richieste DNS tramite Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) o AdGuard (`adguard`). Non è una VPN: nasconde solo le richieste DNS ai blocchi semplici e non cambia il tuo indirizzo IP ([Cosa scegliere: proxy, VPN, Tor o DNS](vpn-proxy-tor-dns.it.md)).

1. In un terminale sul computer esegui:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   Puoi sostituire `cloudflare` con `google`, `quad9` o `adguard`.
2. Inquadra il codice QR con la fotocamera dell’iPhone sulla stessa rete Wi-Fi e apri la pagina in **Safari** (gli altri browser non installano il profilo). L’avviso sul certificato del tuo computer è normale: continua solo se l’indirizzo corrisponde.
3. Tocca **Scarica l’impostazione** e **Consenti**.
4. Entro 8 minuti apri **Impostazioni → Profilo scaricato** e tocca **Installa** ([Apple](https://support.apple.com/102400)).

Per rimuovere il profilo in seguito, apri **Impostazioni → Generali → VPN e gestione dispositivo** e tocca **Rimuovi profilo** ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). Non c’è ancora un pulsante nell’app desktop né un download diretto `.mobileconfig` sul sito: per ora funziona solo dal terminale. Maggiori dettagli: [Connettere i telefoni dal computer](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone) (in inglese).

## Proxy su una riga in Wi-Fi

In questo modo Safari e la maggior parte delle app dell’iPhone passano tramite la connessione di Proxy Workbench del tuo computer, senza installare app sull’iPhone ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

1. Sul computer apri **Internet**, premi **Connetti** e aspetta **Sei connesso**.
2. Premi **Tutti i metodi e le impostazioni → Connetti un telefono, una TV, una console o un router → iPhone → Senza app, con questo Wi‑Fi**. (Terminale: `proxy-workbench unblock share --wifi`.)
3. Inquadra il codice QR sull’iPhone e tocca **Copia l’indirizzo**.
4. Apri **Impostazioni → Wi-Fi**, tocca la “i” accanto alla tua rete, apri **Configura proxy** in fondo, scegli **Automatico**, incolla l’indirizzo in **URL** e tocca **Salva**.
5. Torna alla pagina sul telefono e tocca **Controlla**.

**Limiti:** funziona solo mentre il computer resta acceso sulla stessa rete Wi-Fi (non esiste un proxy remoto su una riga senza un computer vicino). Chiamate, giochi, posta e alcune app di messaggistica non passano dal computer. Quando hai finito, rimetti **Configura proxy** su **No**, altrimenti i siti smettono di aprirsi quando il computer è spento. Maggiori dettagli: [Connetti un iPhone: tre modi](phone-iphone.it.md#2-senza-app-con-questa-rete-wi-fi).

Se il computer usa server gratuiti, questi sono gestiti da sconosciuti che vedono quali siti apri. Non inserire password e non accedere alla banca tramite questi server.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
