---
layout: guide
lang: fr
title: "Ouvrir les sites bloqués sur un téléphone Android"
description: "Installez une application et appuyez sur un bouton. Pour commencer, il ne faut ni ordinateur, ni clé, ni compte."
entrance: open
order: 5
---

# Ouvrir les sites bloqués sur un téléphone Android

[English](phone-android.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Il vous faut une version de Workbench VPN plus récente que la 3.3.3.** La version 3.3.3 ne fonctionne qu’avec votre propre serveur Trojan/TLS et n’a pas ce bouton. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) ne propose rien de plus récent, attendez la prochaine.
<!-- {% endcomment %} -->

Le téléphone a sa propre application, Workbench VPN. Pour commencer, il ne vous faut ni ordinateur, ni clé, ni compte. L’application est faite pour les téléphones avec Android 10 ou plus récent.

> **L’application est nouvelle.** Personne ne l’a encore essayée sur de vrais téléphones : il se peut donc qu’elle ne marche pas sur le vôtre. Vous pouvez la supprimer à tout moment.

**Le bouton qu’il vous faut : Activer (Turn on)**

## Que faire

1. Sur le téléphone, ouvrez la [page de téléchargement](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et touchez le fichier pour Android. Son nom se termine par `.apk`. Téléchargez-le uniquement là, jamais depuis une messagerie.
2. Ouvrez le fichier téléchargé. Android demande si votre navigateur peut installer des applications. Autorisez-le et touchez **Installer**.
3. Retirez ensuite cette autorisation : dans les paramètres du téléphone, cherchez « applis inconnues », choisissez votre navigateur et désactivez l’option. Ainsi, aucun site ne pourra vous proposer une application de cette façon.
4. Ouvrez **Workbench VPN**, trouvez le bloc Internet ouvert (**Open internet**) et touchez Activer (**Turn on**).
5. Android avertit que l’application pourra surveiller votre trafic. Il le dit pour tous les VPN. Acceptez. L’application indique que le contournement est activé, sans serveur (**Bypass is on · no server**).
6. Ouvrez le site qui ne s’ouvrait pas avant.

<!-- screenshot: ../assets/screenshots/open/android-on.fr.png | alt: Workbench VPN sur un téléphone indique que le contournement est activé, sans serveur -->

Cette méthode cache le nom du site au filtre. Votre adresse IP, le numéro de votre connexion, reste la même. Pour certains sites, il faut donc aussi une clé.

## Ajouter une clé, si un site ne s’ouvre toujours pas

1. Copiez [la clé](i-have-a-key.fr.md) sur le téléphone.
2. Touchez Ajouter des liens ou un abonnement (**Add links or a subscription**), puis Coller depuis le presse-papiers (**Paste from the clipboard**) et Suivant (**Next**). L’application montre ce qu’elle a trouvé. Elle appelle une clé un « nœud » (node).
3. Touchez Ajouter les nœuds (**Add the nodes**), puis Activer (**Turn on**). L’application indique Connecté (**Connected**).

## Si ça n’a pas marché

- **Le téléphone vous met en garde contre le fichier.** « Développeur inconnu » est un message habituel pour une application qui ne vient pas du magasin d’applications. Si le téléphone nomme un virus ou dit que l’application est dangereuse, arrêtez-vous et ne désactivez pas la protection.
- **Le fichier ne s’installe pas.** Dans les paramètres, sous **À propos du téléphone**, vérifiez que vous avez Android 10 ou plus récent. La version convient ? Notez le message et [posez-nous la question](it-does-not-work.fr.md).
- **Vous voulez voir ce qui est bloqué.** Désactivez l’application et touchez Tester le contournement (**Test the bypass**). Elle essaie YouTube, Discord et Instagram.
- **Un autre VPN est activé.** Android n’en permet qu’un seul. Désactivez l’autre.
- **L’application d’une banque refuse de fonctionner.** Touchez Désactiver (**Turn off**) le temps de l’utiliser.
- **Seuls les sites des banques et des services publics s’ouvrent.** Lisez [Seuls quelques sites autorisés s’ouvrent](allowed-sites-only.fr.md).
- **L’application se comporte bizarrement.** S’il vous plaît, [dites-nous ce qui s’est passé](it-does-not-work.fr.md). Cela aide à corriger l’application pour les autres.
