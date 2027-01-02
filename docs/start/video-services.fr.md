---
layout: guide
lang: fr
title: "Services vidéo et de streaming"
description: "Choisissez un serveur rapide pour la vidéo, vérifiez ce qu’il ouvre et comprenez pourquoi les plateformes bloquent les VPN."
entrance: open
order: 29
---

# Services vidéo et de streaming

[English](video-services.md)

Un site vidéo ou une application de streaming s’arrête souvent pour charger, indique que le contenu est indisponible ou vous demande de désactiver votre VPN ou proxy.

Les grandes plateformes de streaming bloquent activement les adresses connues de VPN et de centres de données à cause des licences régionales. Par exemple, l’[Aide Netflix](https://help.netflix.com/en/node/277) explique pourquoi les VPN et proxys déclenchent des erreurs de proxy et précise qu’ils ne sont pas pris en charge sur les offres avec publicité ni pour les événements en direct. Aucun VPN ne peut garantir l’accès à tous les catalogues vidéo.

## Sur un ordinateur

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Pays** et choisissez le pays souhaité ([Choisir un pays](choose-country.fr.md)).
3. Ouvrez **Toutes les méthodes et réglages** → **Indiquer les sites qui doivent s’ouvrir** → **Quels sites doivent s’ouvrir ?**, saisissez l’adresse du site (par exemple `youtube.com`), cliquez sur **Enregistrer**, puis sur **Se connecter**.
4. Cliquez sur **Vitesse et réputation** pour vérifier le débit et savoir si l’adresse du serveur est signalée comme un proxy ([Vérifier la vitesse et l’adresse](check-connection.fr.md)).
5. Si vous utilisez une application vidéo pour ordinateur au lieu d’un navigateur, activez **Tout l’ordinateur** ([Choisir ce qui passe par le VPN](whole-computer.fr.md)).

## Sur un téléphone Android

1. Ouvrez [Workbench VPN](phone-android.fr.md), touchez **Usage : tout**, puis choisissez **Vidéo** pour que l’application privilégie des serveurs plus rapides et plus stables.
2. Choisissez un pays dans **Pays** si besoin et touchez **Se connecter**. Ouvrez **Plus** → **Sites accessibles** pour tester les sites courants.

## Si ça n’a pas marché

- Le service indique que vous utilisez un VPN ou un proxy. Les serveurs publics gratuits sont souvent reconnus. Essayez **Un autre serveur**, utilisez [votre propre proxy](own-proxy.fr.md), ou utilisez **Tous sauf** uniquement si vous acceptez de partager votre adresse IP avec le site et ses sous-domaines.
- La vidéo s’arrête sans cesse pour charger. Sur un ordinateur, [testez la connexion vidéo](../vpn/network-modes.md) via le serveur actuel. Cela mesure la vitesse et les pauses, sans pouvoir vérifier l’accès à un film précis.
- Vous regardez sur un téléviseur ou une console. Consultez [Un téléviseur, une console ou un routeur](tv-console-router.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
