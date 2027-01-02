---
layout: guide
lang: it
title: "Posso usare Proxy Workbench al lavoro?"
description: "L’uso commerciale e interno è consentito da AGPL-3.0 e GPL-3.0. Cosa significa la licenza in parole semplici e cosa chiedere all’amministratore IT."
entrance: open
order: 4.8
---

# Posso usare Proxy Workbench al lavoro?

[English](use-at-work.md)

Sì. Le licenze open source di Proxy Workbench permettono l’uso gratuito in azienda, anche per attività commerciali e interne. Prima di installarlo su un computer di lavoro o usarlo sulla rete aziendale, chiedi al tuo amministratore IT. Questa pagina non è consulenza legale.

## AGPL-3.0 e GPL-3.0 in parole semplici

- **Programma per computer, pacchetto Python e container:** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **App Android:** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (integra il motore Mihomo).
- **Uso interno e commerciale:** consentito gratuitamente. Usare copie dentro una stessa organizzazione non costituisce distribuzione ([GNU GPL FAQ](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Modifiche usate solo dentro l’azienda:** non devi pubblicarle se nessuno fuori dalla tua organizzazione riceve la copia modificata o vi accede tramite rete.
- **Modifiche condivise fuori o tramite rete:** se passi una copia modificata ad altri, o con AGPL-3.0 lasci che utenti esterni usino una versione modificata in rete, devi fornire loro il codice sorgente modificato con la stessa licenza ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **Non c’è alcuna garanzia.** Vedi anche: [Licenze](../program/licences.md).

## Computer di lavoro e dati aziendali

1. **Chiedi prima al tuo amministratore IT.** Le regole aziendali spesso limitano l’installazione di app, la modifica di proxy/DNS o l’aggiramento del firewall aziendale.
2. **Non inviare mai dati di lavoro tramite server di sconosciuti.** I server e proxy pubblici gratuiti appartengono a persone sconosciute che vedono i nomi dei siti e il traffico non cifrato ([È sicuro?](is-it-safe.it.md)). Per il lavoro usa solo proxy aziendali approvati o [un tuo server](own-server.it.md).
3. **Per una verifica di sicurezza.** Ogni host di destinazione e file locale è documentato nel [Riferimento tecnico sulla privacy](../privacy-technical.md). I controlli automatici degli aggiornamenti si disattivano con `PROXY_WORKBENCH_UPDATES=off`.
4. **Leggi le licenze dentro l’app.** Sul computer apri **Come funziona → Licenze**. Su Android apri **Altro → Aiuto → Licenze**.

Controlla anche le regole locali: [Una VPN è legale dove vivi?](is-vpn-legal.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
