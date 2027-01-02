---
layout: guide
lang: fr
title: "Piloter Proxy Workbench depuis un terminal"
description: "Se connecter, vérifier l’état et les sites, et se déconnecter sans ouvrir la fenêtre de l’application."
entrance: expert
order: 35
---

# Piloter Proxy Workbench depuis un terminal

[English](terminal-control.md)

Vous voulez vous connecter, vérifier si un site s’ouvre et vous déconnecter depuis un terminal sans ouvrir la fenêtre, ou piloter une connexion déjà lancée.

Avec le paquet Python, la commande est `proxy-workbench`. Avec l’installateur Windows, c’est `proxy-workbench-cli`.

1. Installez le composant de connexion une seule fois s’il manque : `proxy-workbench unblock install`. Si le téléchargement est bloqué, fournissez une archive Mihomo enregistrée ou un fichier `.pwopen` avec `--file FILE`.
2. Facultatif : enregistrez votre propre clé ou proxy avec `proxy-workbench unblock add` (collez la ligne et appuyez sur Ctrl+D) ou `proxy-workbench unblock add --file FILE`. Passez cette étape pour le mode automatique.
3. Connectez-vous et laissez ce terminal ouvert :

   ```sh
   proxy-workbench unblock up --auto --system-proxy
   ```

   Ajoutez `--agree` pour autoriser les serveurs publics sans demande de confirmation, ou utilisez `--own` pour vos propres clés uniquement. Retirez `--system-proxy` pour obtenir seulement un proxy local `127.0.0.1:PORT` (HTTP et SOCKS5). Ajoutez `--try-minutes 5` pour vous déconnecter automatiquement au bout de cinq minutes.
4. Dans un deuxième terminal, vérifiez l’état et les sites :

   ```sh
   proxy-workbench unblock status
   proxy-workbench unblock check example.com
   ```

   Sans nom de site, `check` teste les services d’IA.
5. Déconnectez-vous en appuyant sur `Ctrl+C` dans le premier terminal, ou lancez `proxy-workbench unblock down` depuis un autre terminal.
6. Pour les scripts, ajoutez `--json` à `up`, `status`, `check` ou `down`.

## Si ça n’a pas marché

- **Composant manquant (`core_missing`).** Lancez d’abord `proxy-workbench unblock install`, ou ajoutez `--archive FILE` à `up`.
- **Aucune clé enregistrée.** Lancez `proxy-workbench unblock add` ou ajoutez `--auto --agree` à `up`.
- **Un autre terminal ne voit pas la connexion.** Ajoutez le même `--data FOLDER` aux deux commandes.
- **Les réglages réseau sont restés modifiés après un plantage.** Lancez `proxy-workbench unblock recover`.
- **Plus d’options.** Consultez [Tout sur la connexion](../vpn/connection-control.md) et [Un serveur Linux sans écran](../vpn/linux-server.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
