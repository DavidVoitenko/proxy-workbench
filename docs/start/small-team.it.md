---
layout: guide
lang: it
title: "Piccolo ufficio, uscite dal team e profili dei clienti"
description: "Condividi l’accesso fino a dieci persone, revocalo quando qualcuno va via e tieni separati gli account dei clienti dell’agenzia."
entrance: expert
order: 34
---

# Piccolo ufficio, uscite dal team e profili dei clienti

[English](small-team.md)

Gestisci un piccolo team o un’agenzia e devi invitare fino a dieci persone, chiudere l’accesso quando qualcuno va via e tenere separati gli account dei clienti.

1. Prepara prima server affidabili. Controlla la licenza e le regole aziendali ([Posso usare Proxy Workbench al lavoro?](use-at-work.it.md)). Usa [il tuo server](own-server.it.md) o proxy a pagamento del team, mai server gratuiti di sconosciuti per i dati di lavoro.
2. Invita fino a dieci persone con limiti e scadenza. In **Internet → Tutti i metodi e le impostazioni → Per chi se ne intende → Condividi la mia connessione**, imposta il numero di ospiti (fino a 20), il traffico giornaliero per persona e i giorni (da 1 a 365), controlla le porte aperte e invia a ciascuno il proprio invito ([Dai accesso ad altri](../vpn/access-for-others.md)). I siti aperti dagli ospiti vedranno il tuo indirizzo IP. Per abbonamenti privati per dispositivo (fino a 32 concessioni attive, da 60 s a 90 giorni) usa [Concessioni dispositivo](../vpn/vpn-grants.md). Per l’accesso API v1 in sola lettura a pool o raccolte usa [Accesso team](../gateway/team-access.md).
3. Revoca l’accesso quando qualcuno va via. In **Condividi la mia connessione**, premi **Disattiva** nella riga di quella persona così tutti gli altri continuano a lavorare (gli ospiti su Hysteria 2 potrebbero dover riconnettersi). Per gli abbonamenti per dispositivo, apri **Fonti → Gestisci accesso dispositivi** e scegli **Revoca accesso** (oppure esegui `vpn-grants revoke`). Per le chiavi API, esegui `team-access revoke --key-id <ID>`.
4. Ruota le chiavi statiche condivise. Revocare un abbonamento blocca i download futuri, ma non può rimuovere una chiave statica del server già salvata su un vecchio dispositivo. Sostituisci quella chiave sul tuo server.
5. Separa gli account dei clienti dell’agenzia (con il permesso del cliente). Tieni il proxy dedicato di ciascun cliente in **I miei proxy**, oppure crea una porta TCP locale per cliente in **Gateway rotante → Porte dei gruppi** ([Porte dei gruppi](../gateway/group-ports.md)).
6. Collega ogni porta cliente al proprio profilo browser. Esporta le porte per l’estensione del browser ([Gruppi di browser](../gateway/browser-groups.md)) oppure inviale a profili separati con **In un browser antidetect** ([Browser antidetect](../gateway/antidetect.md)).

## Se non ha funzionato

Se il tuo provider blocca la condivisione in entrata, valuta [il tuo server](own-server.it.md). Le porte dei gruppi partono spente dopo il riavvio dell’app, quindi riavviale quando serve. Se un ex collega continua a connettersi, controlla che sul suo dispositivo non sia stata copiata una chiave statica separata.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
