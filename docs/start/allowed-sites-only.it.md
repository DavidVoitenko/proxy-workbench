---
layout: guide
lang: it
title: "Si aprono solo pochi siti consentiti"
description: "Scopri se la tua rete ha un elenco di siti consentiti e cosa puoi fare."
entrance: open
order: 9
---

# Si aprono solo pochi siti consentiti

[English](allowed-sites-only.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Serve una versione successiva alla 3.3.3.** Il numero è in fondo alla pagina dell’app. Se nell’[elenco delle versioni](https://github.com/DavidVoitenko/proxy-workbench/releases) non c’è niente di più recente, questi pulsanti non sono ancora nell’app.
<!-- {% endcomment %} -->

Alcune reti mobili aprono solo i siti di un elenco approvato: servizi pubblici, banche, poche grandi aziende. Tutto il resto non risponde, e non rispondono nemmeno le chiavi normali.

**Nessuno può garantirti una via d’uscita da una rete così, nemmeno questa app.** Conta una cosa sola: se la rete lascia passare l’indirizzo del **server d’ingresso**, cioè il primo server a cui arriva la tua connessione. La risposta dipende dall’operatore e dalla regione e può cambiare nel giro di un giorno.

**Il pulsante che ti serve: Verifica se qui si aprono solo i siti consentiti**

## Cosa controllare prima

1. Sul telefono spegni il Wi-Fi e qualsiasi VPN, poi attiva l’hotspot nelle impostazioni (su iPhone, **Hotspot personale**). Sul computer scegli il telefono nell’elenco delle reti Wi-Fi. Ora il computer usa la rete mobile.
2. In Proxy Workbench scegli **Internet aperto** e premi **Perché questo sito non si apre?**
3. Premi **Verifica se qui si aprono solo i siti consentiti** e leggi la risposta.

<!-- screenshot: ../assets/screenshots/open/allowed-check.it.png | alt: La risposta alla verifica dell’elenco di siti consentiti -->

- **«Questa rete non ha un elenco di siti consentiti».** Basta una [chiave normale](i-have-a-key.it.md).
- **«In questa rete ora si aprono solo i siti consentiti».** Prima prova un’altra rete. La connessione di casa spesso non ha un elenco del genere. Non hai un’altra rete? Chiedi a chi ti ha dato la chiave di dartene una fatta apposta per queste reti.

Non hai un computer? Se sul telefono la tua banca si apre, ma `wikipedia.org` e `github.com` no, sembra che ci sia un elenco di siti consentiti.

## Prima di pagare un tuo server d’ingresso

- **Quanto costa.** Paghi due server, uno all’estero e uno nel tuo paese. Paghi anche ogni indirizzo che la rete non lascia passare. Noleggia a ore e fissati un limite di spesa.
- **Chi saprà chi sei.** L’azienda di hosting nel tuo paese sa chi ha noleggiato il server e può dirlo alle autorità. L’app non può nasconderlo. In Russia queste aziende [devono identificare i clienti](https://legalacts.ru/doc/postanovlenie-pravitelstva-rf-ot-29112023-n-2011-ob-utverzhdenii/) da dicembre 2023.
- **Le probabilità di riuscita potrebbero essere più basse di prima.** A gennaio 2026 [la stampa ha scritto](https://kod.ru/vpn-fail-bely-spisok) che molti server di questo tipo avevano smesso di funzionare. Il motivo non è stato confermato ufficialmente.

Vuoi provare lo stesso? Vai a [Un tuo server d’ingresso](own-entry-server.it.md).

## Se non ha funzionato

- **La verifica non dà una risposta chiara.** Aspetta qualche minuto e riprova. Le restrizioni vanno e vengono.
- **Ieri funzionava.** L’elenco cambia. Ripeti la verifica e prova ancora una volta l’altra rete.
- **Devi solo telefonare o scrivere.** Per le normali telefonate e gli SMS non serve internet.

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
