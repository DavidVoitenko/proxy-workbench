---
layout: guide
lang: fr
title: "Connecter un iPhone"
description: "Faites passer une clé de votre ordinateur à un iPhone en scannant un seul code."
entrance: open
order: 6
---

# Connecter un iPhone

[English](phone-iphone.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Il vous faut une version plus récente que la 3.3.3.** Le numéro est écrit en bas de la page de l’application. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) ne propose rien de plus récent, ces boutons n’existent pas encore dans l’application.
<!-- {% endcomment %} -->

**Il est impossible de connecter un iPhone sans [clé](i-have-a-key.fr.md).** Proxy Workbench n’a pas d’application pour iPhone. Votre ordinateur affiche un code, et une application de l’App Store le lit. Ensuite, le téléphone fonctionne sans l’ordinateur.

**Le bouton qu’il vous faut : Afficher le code QR**

## Que faire

1. Sur l’iPhone, installez une application de [la liste ci-dessous](#quelle-application-installer). Comparez le nom du développeur : il existe des applications presque identiques.
2. Sur l’ordinateur, ouvrez Proxy Workbench. Choisissez **Internet ouvert**, puis **Le téléphone et les autres** et **Connecter un téléphone**.
3. Dans **Application sur le téléphone**, choisissez la même application dans la liste pour iPhone. Dans **Clé**, choisissez votre clé.
4. Cliquez sur **Afficher le code QR**. Un carré noir et blanc apparaît.
5. Ouvrez l’application sur le téléphone, touchez le signe plus et choisissez de scanner un code. Dirigez l’appareil photo vers le carré.
6. Activez la connexion dans cette application. L’iPhone demande si elle peut ajouter une configuration VPN. Acceptez.
7. Ouvrez le site qui ne s’ouvrait pas avant.

<!-- screenshot: ../assets/screenshots/open/phone-qr.fr.png | alt: L’ordinateur affiche un code QR contenant une clé pour le téléphone -->

## Quelle application installer

- **Hiddify Proxy & VPN**, développeur Holistic Resilience. Gratuite, scanne le code.
- **Happ - Proxy Utility**, développeur Flyfrog LLC. Gratuite, scanne le code.
- **Streisand**, développeur ARCADIA ODYSSEY INC. Gratuite, scanne le code.
- **Shadowrocket**, développeur Shadow Launch Technology Limited. 2,99 $, scanne le code. Aussi dans l’App Store russe.
- **Karing**, développeur Supernova Nebula LLC. Gratuite, on y colle la clé. Aussi dans l’App Store russe.

C’est ce qu’affichaient l’App Store américain et l’App Store russe le 22 décembre 2026. Le prix est celui des États-Unis.

> Ce code, c’est votre clé. Ne le montrez pas à des inconnus et n’en publiez pas l’image. Ces applications sont faites par d’autres personnes, et ce projet ne les contrôle pas.

## Si ça n’a pas marché

- **Il n’y a pas de code.** Pour Karing, l’ordinateur n’en affiche pas. Envoyez-vous la clé, par exemple par e-mail, et copiez-la sur l’iPhone. Dans Karing, ouvrez les réglages, ajoutez une configuration, collez la clé, revenez en arrière et connectez-vous.
- **Vous n’avez pas d’ordinateur.** Copiez la clé sur l’iPhone et collez-la de la même façon dans l’une de ces applications.
- **L’App Store n’a pas cette application.** Prenez-en une autre dans la liste.
- **Une application gratuite demande tout de suite de l’argent.** Ce n’est probablement pas la bonne. Comparez le nom du développeur.
- **« Clés non prises en charge par cette application ».** Choisissez une autre application ou une autre clé.
- **Le téléphone se connecte, mais les sites ne s’ouvrent pas.** Essayez une autre clé. Si seuls les sites des banques et des services publics s’ouvrent, lisez [Seuls quelques sites autorisés s’ouvrent](allowed-sites-only.fr.md).

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
