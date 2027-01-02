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

Cette page concerne les programmes qui ont leurs propres réglages de proxy. Pour les sites de votre navigateur, il est plus simple d’[appuyer sur un bouton](connect.fr.md). Proxy Workbench vous donne une seule adresse. Saisissez-la une fois : chaque nouvelle connexion passe par le prochain proxy qui fonctionne, et ceux qui échouent sont ignorés.

Commencez par [trouver des proxys gratuits](find-free-proxies.fr.md) ou [vérifier votre propre liste](check-my-list.fr.md) : il faut au moins un proxy fonctionnel.

**Le bouton qu’il vous faut : Copier**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Passerelle** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). En haut, vous voyez **Activée** et, en dessous, une adresse, généralement `127.0.0.1:8899`.
2. Vous voyez **Désactivée** ? Activez l’interrupteur à côté.
3. Cliquez sur **Copier** à côté de l’adresse.
4. Ouvrez les réglages de proxy de votre programme et choisissez **SOCKS5** ou **HTTP**. En général, les deux fonctionnent.
5. Votre programme n’a qu’un seul champ pour tout ? Collez ce que vous avez copié à l’étape 3 : l’identifiant et le mot de passe y figurent déjà. Il a plusieurs champs ? Saisissez l’adresse `127.0.0.1` et le port `8899`, ou les valeurs affichées par l’application, puis copiez l’identifiant et le mot de passe depuis la même page. Sans eux, l’adresse ne fonctionne pas.
6. Dans ce programme, ouvrez une page qui affiche votre adresse IP. Elle ne doit pas être la vôtre.

![La page avec l’adresse à utiliser dans vos programmes](../assets/screenshots/open/gateway.webp)

Laissez Proxy Workbench ouvert pendant que votre programme fonctionne. Vous pouvez fermer sa page dans le navigateur. L’adresse n’est accessible que depuis cet ordinateur. Le mot de passe reste le même après un redémarrage : vous ne le saisissez donc qu’une fois. Quelqu’un d’autre le connaît ? Cliquez sur **Nouveau mot de passe** à côté, puis saisissez le nouveau dans votre programme.

**À savoir.** Les proxys gratuits sont gérés par des inconnus. N’utilisez pas cette adresse dans votre navigateur habituel et n’ouvrez jamais votre messagerie ou votre banque en passant par elle.

## Pour aller plus loin

- **Changer d’adresse en cas d’erreur, toutes les quelques minutes ou à la demande.** Consultez [Changer automatiquement de sortie](../gateway/exit-rotation.md).
- **Garder la même adresse un moment.** Ajoutez un nom de session à l’identifiant. Consultez le [manuel](../program/manual.en.md#gateway).
- **Un port pour chaque pays ou tâche.** Consultez [Ports de groupe](../gateway/group-ports.md).
- **Ajouter vos proxys, y compris payants.** Ajoutez-les dans [Mes proxys](../proxies/personal.md), puis activez-les [dans ces mêmes réglages](../gateway/exit-rotation.md).

## Si ça n’a pas marché

- **« Proxys en rotation » affiche 0.** Cette indication se trouve sous **Plus de réglages**. Aucun proxy ne fonctionne pour le moment : relancez une recherche ou une vérification.
- **Le programme n’arrive pas du tout à se connecter.** Comparez l’adresse, le port, l’identifiant et le mot de passe avec ceux de l’application et vérifiez que **Passerelle** est activée. Essayez l’autre type, HTTP ou SOCKS5.
- **Certains sites s’ouvrent, d’autres non.** Un proxy qui ouvre un site peut être bloqué par un autre. Vérifiez les proxys sur le site dont vous avez besoin.
- **Votre programme est un script.** Consultez les exemples prêts à l’emploi pour [plusieurs langages](../automation/clients-other-languages.md) (en anglais) ou [connectez-le à l’API](api-mcp-n8n.fr.md).
- **Les noms à gauche sont différents.** Le **Mode avancé** est activé. Cliquez dessus en haut pour revenir à la vue simple décrite sur cette page.
- **Vous voulez revenir en arrière.** Désactivez le proxy dans les réglages de votre programme.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
