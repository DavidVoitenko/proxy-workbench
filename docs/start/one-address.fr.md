---
layout: guide
lang: fr
title: "Une seule adresse pour mon programme"
description: "Indiquez une seule adresse dans votre programme : l’application se charge de changer les proxys."
entrance: proxies
order: 14
---

# Une seule adresse pour mon programme

[English](one-address.md)

Vous n’avez pas à changer de proxy à la main. Indiquez une adresse dans votre programme, une seule fois. Chaque nouvelle connexion passe par le proxy suivant qui fonctionne, et l’application laisse de côté ceux qui échouent.

Commencez par [trouver des proxys gratuits](find-free-proxies.fr.md) ou par [vérifier votre propre liste](check-my-list.fr.md) : il faut à l’application au moins un proxy qui fonctionne.

> **Ne mettez pas cette adresse dans votre navigateur de tous les jours.** Les proxys gratuits sont gérés par des inconnus. Ne consultez jamais vos e-mails, le site de votre banque ni ceux des services publics en passant par eux.

**Le bouton qu’il vous faut : Copier l’adresse**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Passerelle rotative** à gauche. En haut, vous voyez **En ligne** et une adresse, en général `127.0.0.1:8899`.
2. Vous voyez **Hors ligne** ? Cliquez sur **Démarrer le proxy rotatif**.
3. Cliquez sur **Copier l’adresse**.
4. Ouvrez les réglages de proxy de votre programme. Choisissez le type **SOCKS5** ou **HTTP**. Tapez `127.0.0.1` comme adresse et `8899` comme port, ou ce qu’affiche l’application.
5. Dans ce programme, ouvrez n’importe quelle page qui affiche votre adresse IP. L’adresse affichée ne doit pas être la vôtre.

![La page Passerelle rotative avant le démarrage, avec le bouton Démarrer le proxy rotatif](../assets/screenshots/gateway-dark.png)

Laissez Proxy Workbench ouvert tant que votre programme travaille. Vous pouvez fermer sa page dans le navigateur. L’adresse n’est accessible que depuis cet ordinateur.

## Si ça n’a pas marché

- **« Proxys dans le pool » affiche 0.** Aucun proxy ne fonctionne en ce moment. Relancez une recherche ou une vérification.
- **Le programme n’arrive pas du tout à se connecter.** Comparez l’adresse et le port avec ceux qu’affiche l’application. Essayez l’autre type, HTTP ou SOCKS5.
- **Certains sites s’ouvrent et d’autres non.** Un proxy qui ouvre un site peut être bloqué par un autre. Vérifiez les proxys sur le site dont vous avez besoin.
- **Votre programme est un script.** Il existe des exemples tout prêts pour [plusieurs langages](../clients-other-languages.md) (en anglais). Vous pouvez aussi [le connecter à l’API](api-mcp-n8n.fr.md).
- **Vous voulez revenir en arrière.** Désactivez le proxy dans les réglages de votre programme.

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
