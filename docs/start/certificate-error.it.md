---
layout: guide
lang: it
title: "Errore di certificato: manomissione o rete normale?"
description: "Cosa controllare quando il browser avvisa di un certificato, per distinguere una falsificazione da un problema di orologio, Wi-Fi o rete di lavoro."
entrance: both
order: 2.5
---

# Errore di certificato: manomissione o rete normale?

[English](certificate-error.md)

Il browser avvisa di un problema con il certificato di un sito o dice che la connessione non è privata, e vuoi sapere se è sicuro proseguire.

1. Fermati e non andare avanti. Non inserire mai password, dati di carte o codici su una pagina con un avviso di certificato.
2. Controlla data e ora del dispositivo. Un orologio o un fuso orario errati fanno sembrare scaduti o non ancora validi anche i certificati validi ([guida di Chrome](https://support.google.com/chrome/answer/6098869), [guida di Firefox](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Imposta l’ora automatica e ricarica la pagina.
3. Controlla il Wi-Fi pubblico e i server di sconosciuti. Se un hotel o un bar richiede l’accesso alla rete, apri la pagina di accesso dalle impostazioni Wi-Fi. Se usi un server o un proxy gratuito, prova un altro server. Leggi come funzionano i [controlli dei certificati](../vpn/certificate-errors.md) e come l’app gestisce i server pubblici ([Protezione dai server di sconosciuti](../vpn/strangers-servers.md)).
4. Controlla se c’è una rete aziendale o una scansione HTTPS dell’antivirus. Apri i dettagli dell’avviso per vedere chi ha emesso il certificato e chiedi al tuo amministratore IT. Per testare un tuo servizio HTTPS interno in Proxy Workbench, approva solo il certificato root verificato tramite SHA-256 dall’amministratore per quel singolo sito ([CA aziendale per un servizio](../gateway/personal-ca.md), [CA aziendale](../gateway/corporate-ca.md)).
5. Controlla chi sta condividendo l’app via Wi-Fi. Quando usi [Passa l’app senza internet](without-internet.it.md), il browser potrebbe avvisarti del certificato locale. Usa solo un codice QR mostrato da qualcuno di cui ti fidi. Controlla l’indirizzo sul suo schermo prima di inserire il numero.
6. Verifica se fallisce un solo sito su reti diverse. Se gli altri siti HTTPS si aprono normalmente, il proprietario del sito potrebbe avere un certificato scaduto o configurato male.

## Se non ha funzionato o hai già proseguito

Chiudi la pagina. Passa a una connessione affidabile o al [tuo server](own-server.it.md). Se hai inserito una password o un numero di carta dopo un avviso, segui i passi di recupero in [Quanto è sicuro?](is-it-safe.it.md).

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
