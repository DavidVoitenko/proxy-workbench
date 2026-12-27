---
layout: guide
lang: it
title: "Collegare uno script, un agente IA o n8n"
description: "Ottieni un proxy che funziona da un indirizzo locale e scegli il modo giusto per collegare il resto."
entrance: proxies
order: 23
---

# Collegare uno script, un agente IA o n8n

[English](api-mcp-n8n.md)

Questa pagina è per chi scrive script o crea automazioni. Il tuo script si rivolge all’app sul tuo stesso computer e riceve un proxy che funziona. Non viene esposto niente in rete.

Prima [trova dei proxy gratuiti](find-free-proxies.it.md) o [verifica il tuo elenco](check-my-list.it.md). I proxy gratuiti li gestiscono degli sconosciuti, quindi non usarli per inviare password o dati privati.

**Il pulsante che ti serve: Copia**

## Cosa fare

1. Apri Proxy Workbench e a sinistra scegli **Gateway**.
2. Apri **Altre impostazioni**. In fondo alla pagina trova la riga **API per i tuoi programmi:** e premi **Copia**.
3. Incolla nel browser l’indirizzo copiato. Vedi un proxy che funziona. Ricarica la pagina per averne un altro.
4. Usa lo stesso indirizzo nel tuo script:

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: La riga API per i tuoi programmi con il pulsante Copia -->

## Quando ti serve di più

- **Avviare verifiche e leggere i risultati da un programma.** Attiva **Modalità avanzata** in alto, apri **Chiavi API** e premi **Emetti la prima chiave**. Il segreto viene mostrato una volta sola. Poi segui la [guida all’API](../automation/api.md) (in inglese).
- **Un agente IA.** Un server MCP locale gli dice quanti proxy funzionano e a che punto è una verifica. Può solo leggere, finché non gli permetti altro. [Guida a MCP](../automation/mcp-status.md) (in inglese)
- **n8n.** Sul tuo server n8n installa il nodo della community `n8n-nodes-proxy-workbench`. [Guida a n8n](../automation/n8n.md) (in inglese)

## Se non ha funzionato

- **Il browser mostra un errore invece di un proxy.** Forse in questo momento non c’è nessun proxy SOCKS5. Nell’indirizzo sostituisci `socks5` con `all`, oppure ripeti la ricerca.
- **Il browser non riesce ad aprire l’indirizzo.** Proxy Workbench deve essere in funzione sullo stesso computer. Confronta la porta con quella che vedi nell’app.
- **L’API risponde 403.** La chiave non ha il permesso necessario. Emettine un’altra con quel permesso.
- **Usi Docker.** Dentro un container, `127.0.0.1` è il container stesso. Leggi la [guida a Docker](../automation/docker.md) (in inglese).
- **I nomi a sinistra sono diversi.** È attiva la **Modalità avanzata**. Premi il pulsante in alto per tornare alla vista semplice descritta in questa pagina.

Qualcosa non funziona? Chiedi a un’IA o scrivi al progetto su [Telegram](https://t.me/david1799) o [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
