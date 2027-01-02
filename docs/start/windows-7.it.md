---
layout: guide
lang: it
title: "Windows 7: condividi una VPN da un computer più recente"
description: "Fai passare il traffico del browser di un PC con Windows 7 tramite Proxy Workbench su un computer più recente di casa."
entrance: open
order: 40
---

# Windows 7: condividi una VPN da un computer più recente

[English](windows-7.md)

Proxy Workbench non funziona su Windows 7, quindi un vecchio computer con Windows 7 può prendere in prestito la VPN di un computer più recente sulla stessa rete domestica.

1. Su un computer Windows, macOS o Linux più recente nella stessa rete domestica, apri Proxy Workbench, vai su **Internet** e premi **Connetti**.
2. Apri **Tutti i metodi e le impostazioni → Connetti un telefono, una TV, una console o un router → TV e console → Console o TV con impostazione proxy**, poi premi **Mostra indirizzo e porta**. Annota **Indirizzo** e **Porta** (di solito `8888`, `8080` o `3128`).
3. Collega il PC con Windows 7 allo stesso router di casa (Wi-Fi o cavo, non alla rete ospiti).
4. Su Windows 7 apri **Pannello di controllo → Rete e Internet → Opzioni Internet → Connessioni → Impostazioni LAN**.
5. Spunta **Utilizza un server proxy per le connessioni LAN**, inserisci **Indirizzo** e **Porta** presi dal computer più recente, spunta **Non utilizzare il server proxy per indirizzi locali** e fai clic su **OK** due volte.
6. Apri una pagina web su Windows 7 (la prima volta potrebbe non caricarsi), premi **Sì, consenti** sul computer più recente e ricarica la pagina.

[Microsoft ha terminato gli aggiornamenti di sicurezza per Windows 7](https://learn.microsoft.com/en-us/lifecycle/products/windows-7) a gennaio 2020. Non usare Windows 7 per l’home banking, le password dell’email o account sensibili, e non inviare credenziali tramite server gratuiti di sconosciuti ([È sicuro?](is-it-safe.it.md)).

Alcuni programmi ignorano le impostazioni proxy LAN di Windows. In Firefox seleziona **Utilizza le impostazioni proxy del sistema** oppure inserisci lo stesso indirizzo e la stessa porta. Quando il computer più recente è spento o la condivisione si ferma, togli la spunta a **Utilizza un server proxy per le connessioni LAN** su Windows 7 per tornare a navigare su internet.

## Se non ha funzionato

- **Il computer più recente non chiede il permesso.** Assicurati che entrambi i PC siano sulla stessa rete (non ospiti). Se il firewall del PC più recente chiede conferma per le connessioni in entrata, consentile.
- **Funzionava e ha smesso dopo un riavvio.** Il router potrebbe aver assegnato un nuovo indirizzo al computer più recente. Controlla la schermata e aggiorna l’indirizzo su Windows 7.
- **Nessuna connessione dopo aver fermato la condivisione.** Togli la spunta a **Utilizza un server proxy per le connessioni LAN** in **Impostazioni LAN** su Windows 7.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
