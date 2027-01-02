---
layout: guide
lang: it
title: "Piccolo ufficio, uscite dal team e profili dei clienti"
description: "Condividi l’accesso con un massimo di dieci persone, revocalo quando qualcuno va via e tieni separati gli account dei clienti dell’agenzia."
entrance: expert
order: 34
---

# Piccolo ufficio, uscite dal team e profili dei clienti

[English](small-team.md)

Gestisci un piccolo team o un’agenzia e devi invitare fino a dieci persone, chiudere l’accesso quando qualcuno va via e tenere separati gli account dei clienti.

1. Prepara prima server affidabili. Controlla la licenza e le regole aziendali ([Posso usare Proxy Workbench al lavoro?](use-at-work.it.md)). Usa [il tuo server](own-server.it.md) o proxy a pagamento del team, mai server gratuiti di sconosciuti per i dati di lavoro.
2. Per un massimo di dieci persone con un solo indirizzo IPv4 condiviso su un server Linux dedicato, esegui il comando guidato per il team ([Un server Linux senza schermo](../vpn/linux-server.md#team-server-for-up-to-ten-people)). Mantiene la condivisione disattivata finché non passi `--confirm`, supporta fino a tre dispositivi per persona, mostra i limiti giornalieri di traffico, la velocità e la scadenza e ti permette di aggiornare i limiti (`limits`) o mostrare sul terminale un’unità `systemd` (`service`) senza toccare il sistema.
3. Se invece vuoi condividere dal tuo computer, apri **Internet → Tutti i metodi e le impostazioni → Per chi se ne intende → Condividi la mia connessione**, imposta il numero di ospiti (fino a 20), il traffico giornaliero per persona e i giorni (da 1 a 365), controlla in anteprima le porte aperte e invia a ciascuno il proprio invito ([Dai accesso ad altri](../vpn/access-for-others.md)). I siti aperti dagli ospiti vedranno il tuo indirizzo IP. Per abbonamenti privati per dispositivo (fino a 32 concessioni attive, da 60 s a 90 giorni) usa [Concessioni dispositivo](../vpn/vpn-grants.md). Per l’accesso API v1 in sola lettura a pool o raccolte usa [Accesso team](../gateway/team-access.md).
4. Revoca tutto per un collega che va via con un’unica azione. Collega una volta gli ID di concessione e gli ID delle chiavi API ospite di ciascun collega con `team bind <member> <id>`. Quando qualcuno va via, guarda l’anteprima con `team leave <member>` e conferma con `team leave <member> --confirm`: revoca tutti i suoi dispositivi sul server, elimina i vecchi file di invito privati, revoca le concessioni dispositivo e le chiavi API ospite collegate e mostra elenchi separati `closed` e `failed`. Nella condivisione dal computer, premi **Disattiva** nella riga di quella persona (gli ospiti su Hysteria 2 potrebbero dover riconnettersi).
5. Quando serve, usa l’accesso con account aziendale (OIDC) per l’API HTTP. Copia l’esempio pronto in [examples/team-oidc/](../../examples/team-oidc/compose.oidc.yml) (`oauth2-proxy` + `Caddy`): il container dell’API resta su una rete Docker solo interna senza porte pubblicate, e disattivando un account aziendale l’accesso si chiude al controllo `OIDC_COOKIE_REFRESH` successivo (15 minuti per impostazione predefinita). Questo esempio controlla solo l’accesso HTTP/API; per i tunnel VPN revoca la persona con `team leave` oppure gestisci i dispositivi tramite la tua rete Headscale/Tailscale ([Usa un nodo di uscita Tailscale personale](../gateway/tailnet-exit.md)).
6. Sostituisci le chiavi statiche condivise. Revocare un abbonamento blocca i download futuri, ma non può rimuovere una chiave statica del server già salvata su un vecchio dispositivo. Sostituisci quella chiave sul tuo server.
7. Separa gli account dei clienti dell’agenzia (con il permesso del cliente). Tieni il proxy dedicato di ciascun cliente in **I miei proxy**, oppure crea una porta TCP locale per cliente in **Gateway rotante → Porte dei gruppi** ([Porte dei gruppi](../gateway/group-ports.md)).
8. Collega la porta di ciascun cliente al suo profilo del browser. Esporta le porte per l’estensione del browser ([Gruppi di browser](../gateway/browser-groups.md)) oppure inviale a profili separati con **In un browser antidetect** ([Browser antidetect](../gateway/antidetect.md)).

## Se non ha funzionato

Se il tuo provider blocca la condivisione in entrata, valuta [il tuo server](own-server.it.md). Le porte dei gruppi partono spente dopo il riavvio dell’app, quindi riavviale quando serve. Se un ex collega continua a connettersi, controlla che sul suo dispositivo non sia stata copiata una chiave statica separata.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
