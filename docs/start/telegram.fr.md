---
layout: guide
lang: fr
title: "Retrouver Telegram sur un ordinateur"
description: "Rétablissez les messages Telegram sans clé ni serveur, tant que l’application est ouverte."
entrance: open
order: 4
---

# Retrouver Telegram sur un ordinateur

[English](telegram.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Il vous faut une version plus récente que la 3.3.3.** Le numéro est écrit en bas de la page de l’application. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) ne propose rien de plus récent, ces boutons n’existent pas encore dans l’application.
<!-- {% endcomment %} -->

Il ne vous faut ni clé ni serveur. L’application fait passer Telegram par l’adresse qu’utilise le site web de Telegram : vous ne passez donc par aucun serveur tenu par un inconnu. Telegram chiffre lui-même vos messages, comme toujours. Cette méthode est faite pour les messages. Pour les appels, il vous faut [une clé](i-have-a-key.fr.md).

**Le bouton qu’il vous faut : Activer pour Telegram**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Internet ouvert** à gauche. La première fois, cliquez sur **Ouvrir des sites bloqués**. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download) (en anglais).
2. Cliquez sur **Solutions sans clé personnelle**, puis sur **Telegram**.
3. Cliquez sur **Activer pour Telegram**. Le bouton devient **Ouvrir dans Telegram**.
4. Cliquez sur **Ouvrir dans Telegram**. Si le navigateur demande s’il faut ouvrir Telegram, acceptez.
5. Telegram affiche une petite fenêtre à propos d’un serveur proxy avec l’adresse `127.0.0.1`. C’est votre propre ordinateur. Cliquez sur le bouton pour se connecter au proxy (**Connect Proxy**). En quelques secondes, vos discussions commencent à se mettre à jour.

<!-- screenshot: ../assets/screenshots/open/telegram-on.fr.png | alt: Telegram est activé, avec le bouton Ouvrir dans Telegram -->

Proxy Workbench ne demande jamais de code ni de mot de passe de votre compte Telegram.

Laissez l’application ouverte tant que vous utilisez Telegram. Vous pouvez fermer sa page dans le navigateur : elle continue de fonctionner jusqu’à ce que vous choisissiez Quitter (**Quit**) dans son menu près de l’horloge. Cela ne marche que pour Telegram sur cet ordinateur. Pour un téléphone, lisez la page [Android](phone-android.fr.md) ou [iPhone](phone-iphone.fr.md).

## Quand vous n’en avez plus besoin

Dans Telegram, ouvrez Paramètres → Avancé → Type de connexion (**Settings → Advanced → Connection type**) et choisissez Désactiver le proxy (**Disable proxy**). Si vous supprimez Proxy Workbench en oubliant cette étape, Telegram continue de le chercher et ne se connecte pas.

## Si ça n’a pas marché

- **Telegram essaie sans arrêt de se connecter.** Dans l’application, cliquez sur **Désactiver**, puis de nouveau sur **Activer pour Telegram** et sur **Ouvrir dans Telegram**.
- **Telegram s’est arrêté quand vous avez fermé l’application.** Ouvrez de nouveau l’application, ou désactivez le proxy comme expliqué plus haut.
- **Rien n’y fait.** Votre réseau bloque peut-être aussi le site de Telegram. Il vous faut alors [une clé](i-have-a-key.fr.md) ou [une autre solution sans clé](no-key.fr.md).

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
