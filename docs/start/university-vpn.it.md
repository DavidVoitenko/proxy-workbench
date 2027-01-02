---
layout: guide
lang: it
title: "VPN universitaria e Proxy Workbench insieme"
description: "Tieni attiva la VPN del campus per i siti di studio mentre Proxy Workbench apre gli altri siti nel browser."
entrance: open
order: 38
---

# VPN universitaria e Proxy Workbench insieme

[English](university-vpn.md)

Devi tenere attiva la VPN dell’università per i portali del campus e le riviste della biblioteca, ma vuoi aprire altri siti con Proxy Workbench senza che le due VPN si blocchino a vicenda.

1. Controlla prima il regolamento di rete della tua università ([Posso usare Proxy Workbench al lavoro?](use-at-work.it.md)). Connetti la VPN universitaria come fai di solito.
2. Apri Proxy Workbench e vai su **Internet → Tutti i metodi e le impostazioni → Scegliere quali siti passano dalla connessione**.
3. Scegli **Browser e la maggior parte dei programmi** e lascia disattivato **Tutto il computer**. Così Proxy Workbench usa il proxy di sistema e lascia intatto il tunnel dell’università.
4. Scegli **Tutti tranne**, inserisci i domini della tua università uno per riga (portale, posta, biblioteca) e premi **Salva**. Quei siti passano direttamente dalla VPN universitaria.
5. Torna su **Internet** e premi **Connetti**. Se hai provato **Tutto il computer** e hai visto un conflitto, premi **Connetti solo il browser**. Se un avviso segnala un’altra VPN, premi **Indica i siti di lavoro** per controllare l’elenco.

Lascia disattivato **Nascondi sempre il mio indirizzo** mentre usi le eccezioni per i siti: quando è attivo, le eccezioni vengono ignorate.

Non inviare account universitari, esami o risorse interne tramite server gratuiti di sconosciuti ([Quanto è sicuro?](is-it-safe.it.md)). Su Windows e Linux puoi anche escludere un’app desktop in **Programmi senza VPN** ([Un programma tramite VPN](one-program.it.md)); su macOS usa l’elenco dei siti qui sopra.

## Se non ha funzionato

- **Il portale del campus chiede di accedere di nuovo o rifiuta l’indirizzo.** Aggiungi tutti i sottodomini dell’università in **Tutti tranne**, salva e ricarica la pagina.
- **La VPN universitaria blocca le modifiche al proxy locale.** Chiedi al supporto IT del campus. Non cercare di aggirare le regole di rete gestite dal campus.
- **Ancora in conflitto.** Segui [Keep another VPN on while browsing](../vpn/connection-control.md#keep-another-vpn-on-while-browsing) oppure controlla [Connesso, ma non si apre nulla](connected-but-nothing-opens.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
