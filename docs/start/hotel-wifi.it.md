---
layout: guide
lang: it
title: "Wi-Fi in hotel, bar o aeroporto"
description: "Supera prima la pagina di accesso del Wi-Fi, poi lascia che Proxy Workbench si connetta da solo."
entrance: open
order: 36
---

# Wi-Fi in hotel, bar o aeroporto

[English](hotel-wifi.md)

Il Wi-Fi di hotel, bar o aeroporti chiede di accedere da una propria pagina, e una VPN può bloccare quella pagina o restare ferma durante la connessione.

1. Collegati al Wi-Fi dell’hotel o del bar, poi apri Proxy Workbench. Sul computer vai su **Internet → Connetti**; su Android tocca **Connetti**.
2. Quando l’app segnala che la rete richiede prima l’accesso: sul computer apri un normale sito nel browser per far comparire la pagina di accesso del Wi-Fi. Su Android tocca **Apri la pagina di accesso** (oppure **Accedi alla rete**): solo quella pagina passerà fuori dalla VPN, mentre le altre app resteranno protette.
3. Completa l’accesso (numero di camera, codice o pulsante di accettazione) e chiudi la pagina di accesso.
4. Aspetta qualche secondo. Sul computer la ricerca riprende da sola (l’app controlla fino a 30 minuti). Su Android la ricerca parte da sola dopo l’accesso.
5. Per i viaggi futuri sul computer, apri **Tutti i metodi e le impostazioni → Scegliere quali siti passano dalla connessione → Reti sconosciute**, segna il Wi-Fi di casa con **Questa rete è mia** e spunta **Attiva la VPN nelle reti che non ho segnato come mie**. I primi secondi in una nuova rete passano comunque senza VPN.

Se sono attivi **Nascondi sempre il mio indirizzo**, protezione **Doppia** o Tor, internet resta chiuso finché non sei connesso. Premi prima **Disconnetti**, accedi nella pagina del Wi-Fi e poi premi di nuovo **Connetti** ([Everything about the connection](../vpn/connection-control.md)).

Sul Wi-Fi pubblico non inserire mai password e non aprire la banca attraverso server gratuiti di sconosciuti ([È sicuro?](is-it-safe.it.md)).

## Se non ha funzionato

- **La pagina di accesso non si apre.** Premi **Disconnetti**, apri un sito semplice nel browser per far apparire la schermata di accesso, completa l’accesso e poi premi di nuovo **Connetti**.
- **Dopo l’accesso non c’è ancora connessione.** Aspetta un momento e premi **Riprova**, oppure verifica se il Wi-Fi dell’hotel blocca le porte VPN ([Connesso, ma non si apre nulla](connected-but-nothing-opens.it.md)).
- **L’app non riprende da sola.** Tieni aperto Proxy Workbench mentre effettui l’accesso. Se resta fermo, premi **Connetti** manualmente.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
