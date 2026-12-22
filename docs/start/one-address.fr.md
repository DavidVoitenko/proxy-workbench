---
layout: guide
lang: fr
title: "Une seule adresse pour mon programme"
description: "Saisissez une adresse dans votre programme ; l’application change les proxys derrière elle."
entrance: proxies
order: 22
---

# Une seule adresse pour mon programme

[English](one-address.md)

Vous n’avez pas à changer les proxys à la main. Saisissez une seule fois une adresse dans votre programme. Chaque nouvelle connexion passe par le prochain proxy qui fonctionne, et l’application ignore ceux qui échouent.

Commencez par [trouver des proxys gratuits](find-free-proxies.fr.md) ou [vérifier votre propre liste](check-my-list.fr.md) : il faut au moins un proxy fonctionnel.

**Le bouton qu’il vous faut : Copier l’adresse**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Passerelle rotative** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html), puis [ouvrez-la sans risque](../download-warnings.md#if-your-system-warns-about-a-download). En haut, vous voyez **En ligne** et une adresse, généralement `127.0.0.1:8899`.
2. Vous voyez **Hors ligne** ? Cliquez sur **Démarrer le proxy rotatif**.
3. Cliquez sur **Copier l’adresse**.
4. Ouvrez les réglages de proxy de votre programme et choisissez **SOCKS5** ou **HTTP**.
5. Saisissez `127.0.0.1` comme adresse et `8899` comme port, ou les valeurs affichées par l’application. Si le programme demande un identifiant et un mot de passe, copiez-les depuis la même page.
6. Dans ce programme, ouvrez une page qui affiche votre adresse IP. Elle ne doit pas être la vôtre.

![La page Passerelle proxy rotative avant le démarrage, avec le bouton Démarrer le proxy rotatif](../assets/screenshots/gateway-dark.png)

Laissez Proxy Workbench ouvert pendant que votre programme fonctionne. Vous pouvez fermer sa page dans le navigateur. L’adresse n’est accessible que depuis cet ordinateur.

**À savoir.** Les proxys gratuits sont gérés par des inconnus. N’utilisez pas cette adresse dans votre navigateur habituel et n’ouvrez jamais votre messagerie ou votre banque en passant par elle.

## Pour aller plus loin

- **Changer d’adresse après le refus d’un site ou toutes les quelques minutes.** Consultez [Changer automatiquement de sortie](../exit-rotation.md).
- **Garder la même adresse un moment.** Ajoutez un nom de session à l’identifiant. Consultez le [manuel](../manual.en.md#gateway).
- **Un port pour chaque pays ou tâche.** Consultez [Ports de groupe](../group-ports.md).
- **Ajouter vos proxys, y compris payants.** Ajoutez-les dans [Mes proxys](../personal.md), puis activez-les [dans ces mêmes réglages](../exit-rotation.md).

## Si ça n’a pas marché

- **« Proxys dans le pool » affiche 0.** Aucun proxy ne fonctionne pour le moment. Relancez une recherche ou une vérification.
- **Le programme n’arrive pas du tout à se connecter.** Comparez l’adresse et le port avec ceux de l’application. Essayez l’autre type, HTTP ou SOCKS5.
- **Certains sites s’ouvrent, d’autres non.** Un proxy qui ouvre un site peut être bloqué par un autre. Vérifiez les proxys sur le site dont vous avez besoin.
- **Votre programme est un script.** Consultez les exemples prêts à l’emploi pour [plusieurs langages](../clients-other-languages.md) (en anglais) ou [connectez-le à l’API](api-mcp-n8n.fr.md).
- **Vous voulez revenir en arrière.** Désactivez le proxy dans les réglages de votre programme.
