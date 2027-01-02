---
layout: guide
lang: fr
title: "Connecter un script, un agent IA ou n8n"
description: "Obtenez un proxy qui fonctionne depuis une adresse locale et choisissez comment connecter d’autres outils."
entrance: proxies
order: 23
---

# Connecter un script, un agent IA ou n8n

[English](api-mcp-n8n.md)

Cette page s’adresse aux personnes qui écrivent des scripts ou créent des automatisations. Votre script interroge l’application sur votre propre ordinateur et reçoit un proxy qui fonctionne. Rien n’est accessible depuis l’extérieur.

Commencez par [trouver des proxys gratuits](find-free-proxies.fr.md) ou par [vérifier votre propre liste](check-my-list.fr.md). Les proxys gratuits sont gérés par des inconnus : n’y faites passer ni mots de passe ni données privées.

**Le bouton qu’il vous faut : Copier**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Passerelle** à gauche.
2. Ouvrez **Plus de réglages**. En bas de la page, trouvez la ligne **API pour vos programmes :** et cliquez sur **Copier**.
3. Collez l’adresse copiée dans votre navigateur. Un proxy qui fonctionne s’affiche. Rechargez la page pour en obtenir un autre.
4. Utilisez la même adresse dans votre script :

   ```sh
   curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'
   ```

<!-- screenshot: ../assets/screenshots/open/api-line.png | alt: La ligne API pour vos programmes avec le bouton Copier -->

## Si vous avez besoin de plus

- **Lancer des vérifications et lire les résultats depuis un programme.** Activez **Mode avancé** en haut, ouvrez **Clés** et cliquez sur **Émettre la première clé**. Le secret n’est affiché qu’une seule fois. Suivez ensuite le [guide de l’API](../automation/api.md) (en anglais).
- **Un agent IA.** Un serveur MCP local lui indique combien de proxys fonctionnent et où en est une vérification. Il ne fait que lire tant que vous n’autorisez pas davantage. [Guide MCP](../automation/mcp-status.md) (en anglais)
- **n8n.** Sur votre propre serveur n8n, installez le nœud communautaire `n8n-nodes-proxy-workbench`. [Guide n8n](../automation/n8n.md) (en anglais)

## Si ça n’a pas marché

- **Le navigateur affiche une erreur au lieu d’un proxy.** Il n’y a peut-être aucun proxy SOCKS5 en ce moment. Remplacez `socks5` par `all` dans l’adresse, ou relancez une recherche.
- **Le navigateur n’arrive pas à ouvrir l’adresse.** Proxy Workbench doit être ouvert sur le même ordinateur. Comparez le port avec celui qu’affiche l’application.
- **L’API répond 403.** La clé n’a pas le droit nécessaire. Créez-en une autre avec ce droit.
- **Vous utilisez Docker.** Dans un conteneur, `127.0.0.1` désigne le conteneur lui-même. Lisez le [guide Docker](../automation/docker.md) (en anglais).
- **Les noms à gauche sont différents.** Le mode **Mode avancé** est activé. Cliquez dessus en haut pour revenir à la vue simple décrite ici.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
