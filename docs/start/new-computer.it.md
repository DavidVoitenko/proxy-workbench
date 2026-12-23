---
layout: guide
lang: it
title: "Passa a un nuovo computer"
description: "Proxy, impostazioni e risultati sono in una cartella. Copiala e riprendi da dove avevi lasciato."
entrance: open
order: 12
---

# Passa a un nuovo computer

[English](new-computer.md)

Proxy, server, impostazioni e risultati sono in una cartella. Copiala e riprendi da dove avevi lasciato.

## Cosa fare

1. Sul vecchio computer chiudi l’app: su Mac dal menu accanto all’orologio, su Windows scegli **Quit Proxy Workbench** nel menu Start. Chiudere la pagina non basta.
2. Apri la cartella indicata nella tabella qui sotto e sali di un livello. Copia tutta la cartella `proxy-workbench` su una chiavetta USB.
3. Sul nuovo computer [scarica l’app](https://davidvoitenko.github.io/proxy-workbench/download.it.html) e [preparala](../program/download-warnings.md#if-your-system-warns-about-a-download), ma non avviarla ancora.
4. Metti la cartella `proxy-workbench` nel percorso indicato nella tabella.
5. Avvia l’app. Troverai i proxy e le impostazioni. Premi **Connetti**.
6. Elimina la copia dalla chiavetta.

| Sistema | Dove si trova la cartella | Come aprirla |
| --- | --- | --- |
| Windows | `%LOCALAPPDATA%\proxy-workbench` | Incolla il percorso nella barra degli indirizzi di una qualsiasi cartella e premi Invio |
| Mac | `~/Library/Application Support/proxy-workbench` | In Finder premi Cmd+Shift+G e incolla il percorso |
| Linux | Accanto al file AppImage, con lo stesso nome seguito da `.profile` | Copia insieme il file e questa cartella |

**Una cosa da sapere.** La cartella contiene i tuoi link e le password. Non inviarla per email e non lasciare la chiavetta in giro.

## Se non ha funzionato

- **La cartella non c’è.** Usi la versione portatile per Windows? I suoi dati sono nella cartella `data`, accanto al programma: copia quella. Oppure avevi scelto un altro percorso: l’app lo mostra in **Come funziona**.
- **Sul nuovo computer l’app è vuota.** La cartella è nel posto sbagliato oppure è dentro un’altra cartella con lo stesso nome. Chiudi l’app, confronta il percorso con la tabella e riprova.
- **L’app chiede di nuovo le credenziali.** Quelle salvate dal sistema restano sul vecchio computer. Inseriscile di nuovo.

Non ha funzionato? Chieda a un’IA o scriva all’[assistenza del progetto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
