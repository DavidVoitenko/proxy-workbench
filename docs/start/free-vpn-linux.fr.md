---
layout: guide
lang: fr
title: "VPN gratuit pour Linux sans inscription"
description: "Utilisez Proxy Workbench sur Linux via AppImage, installation en une commande ou CLI, avec règles par application et mode serveur sans écran."
entrance: open
order: 64
---

# VPN gratuit pour Linux sans inscription

[English](free-vpn-linux.md)

Proxy Workbench est un VPN gratuit et open source (AGPL-3.0-only) pour les bureaux et serveurs Linux, sans compte et sans publicité. Utilisez l’AppImage, l’installation en une commande ou la CLI en terminal pour faire passer votre navigateur, un programme ou toute la machine.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fr.html">Télécharger Proxy Workbench</a></p>

## Comment installer et se connecter sur Linux

1. Téléchargez l’AppImage Linux depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html) et vérifiez-la avec `sha256sum 'FILE'`. Ou installez en une commande : `curl -fsSL https://proxyworkbench.com/install.sh | sh` ([détails](connect.fr.md#one-command)).
2. Si vous utilisez directement l’AppImage, lancez `chmod u+x 'FILE'` et démarrez-la. L’application s’ouvre dans votre navigateur.
3. Choisissez **Internet** à gauche et cliquez sur **Se connecter**.
4. Lisez la première note sur les serveurs gratuits et choisissez **Compris, se connecter**, ou **Seulement sans serveurs d’inconnus** pour les éviter.
5. Pour les outils en terminal et les applications qui ignorent le proxy système, activez [**Tout l’ordinateur**](whole-computer.fr.md) et confirmez la demande `polkit`/`pkexec`.

Les serveurs gratuits sont gérés par des inconnus : évitez les mots de passe, la banque et les clés de travail avec ([Est-ce sûr ?](is-it-safe.fr.md)). Si vous préférez une fenêtre graphique WireGuard, consultez [WireGuard sur Linux avec une fenêtre](wireguard-linux-window.fr.md).

## Cela fonctionne-t-il sur un serveur Linux sans écran ?

Oui. Avec un noyau 5.12 ou plus récent, `sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5` fait passer tout le serveur par votre adresse et garde le port SSH joignable. Étapes complètes et configuration `systemd` : [Envoyer tout Linux par une seule adresse](linux-whole-system.fr.md).

## Puis-je faire passer un seul programme Linux par le VPN ?

Oui. Dans l’application de bureau, choisissez **Seulement ces programmes via le VPN** dans **Choisir les sites passant par la connexion → Programmes** et activez **Tout l’ordinateur**. Dans le terminal, passez `--device --only-app /path/to/program` ([détails](whole-computer.fr.md#seulement-certains-programmes)).

## Comment désinstaller proprement Proxy Workbench ?

Exécutez `curl -fsSL https://proxyworkbench.com/install.sh | sh -s -- --uninstall` pour supprimer l’application tout en gardant vos données, après qu’elle a rétabli vos réglages de proxy système. Consultez [Supprimer l’application](remove-the-app.fr.md) si un nettoyage manuel est nécessaire.

## Si ça n’a pas marché

- **Le bouton Tout l’ordinateur est masqué.** Installez `polkit` (`pkexec` sur certaines distributions) et redémarrez l’application.
- **Un autre VPN (WireGuard, Tailscale) est actif.** `--device` refuse de l’écraser ; déconnectez-le d’abord ou utilisez le mode navigateur uniquement.
- **L’AppImage ne démarre pas.** Vérifiez `chmod u+x 'FILE'` et que votre système gère FUSE, ou essayez la CLI en terminal.
- **Les serveurs gratuits coupent souvent.** Pour les serveurs du quotidien ou les machines de travail, [votre propre serveur](own-server.fr.md) est plus stable.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
