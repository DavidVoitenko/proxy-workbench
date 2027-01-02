---
layout: guide
lang: it
title: "Usare Safari su Mac tramite Proxy Workbench"
description: "Fai passare Safari tramite Proxy Workbench usando il proxy di sistema di macOS, senza estensioni del browser."
entrance: open
order: 41
---

# Usare Safari su Mac tramite Proxy Workbench

[English](safari-mac.md)

Usi Safari su Mac e vuoi farlo passare tramite Proxy Workbench, perché la nostra estensione funziona su Chrome e Firefox ma non su Safari.

Ti serve l’app? [Installala sul Mac](mac.md).

1. Apri Proxy Workbench sul Mac, scegli **Internet** a sinistra e premi **Connetti**.
2. Aspetta che compaia **Sei connesso** o **Attivo, senza server**. Nella modalità predefinita **Browser e la maggior parte dei programmi**, Proxy Workbench imposta il proxy HTTP e HTTPS di macOS sul servizio di rete attivo e Safari lo usa automaticamente ([impostazioni proxy di Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
3. Se macOS ti chiede la password di amministratore per cambiare le impostazioni proxy della rete, conferma nella finestra di sistema.
4. Apri Safari e controlla quale indirizzo vedono i siti ([Controlla velocità e indirizzo](check-connection.it.md)). Quando l’app mostra **Attivo, senza server**, i siti vedono ancora il tuo indirizzo.
5. Quando hai finito, premi **Disconnetti** nell’app o nella barra dei menu del Mac accanto all’orologio. Proxy Workbench ripristina le impostazioni proxy precedenti di macOS.

Non inserire password e non aprire il sito della banca tramite server gratuiti di sconosciuti ([Quanto è sicuro?](is-it-safe.it.md)).

## Se non ha funzionato

- **Safari ignora il proxy o mostra il vecchio paese.** Controlla [Relay privato di iCloud](https://support.apple.com/en-us/102602) in **Impostazioni di Sistema → Account Apple → iCloud → Relay privato** e mettilo in pausa mentre usi Proxy Workbench, oppure attiva [**Tutto il computer**](whole-computer.it.md).
- **Vuoi controllare cosa ha applicato macOS.** In Safari apri **Safari → Impostazioni → Avanzate → Proxy → Modifica impostazioni** ([Apple](https://support.apple.com/guide/mac-help/mchlp2591/mac)).
- **Un’altra VPN è già attiva.** Disconnettila oppure segui [Mantenere attiva un’altra VPN mentre navighi](../vpn/connection-control.md#keep-another-vpn-on-while-browsing).
- **Nessuna connessione dopo un arresto anomalo.** Riapri Proxy Workbench così ripristina le impostazioni, oppure vedi [Ripristina internet dopo una VPN](fix-internet.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
