---
layout: guide
lang: fr
title: "Un site ou une messagerie ne s’ouvre pas"
description: "Tapez l’adresse : l’application cherche d’où vient le problème et propose un bouton qui peut aider."
entrance: open
order: 1
---

# Un site ou une messagerie ne s’ouvre pas

[English](site-does-not-open.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Il vous faut une version plus récente que la 3.3.3.** Le numéro est écrit en bas de la page de l’application. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) ne propose rien de plus récent, ces boutons n’existent pas encore dans l’application.
<!-- {% endcomment %} -->

Tapez l’adresse. L’application cherche d’où vient le problème et propose un seul bouton qui peut aider. Cette page est faite pour un ordinateur. Sur un téléphone, commencez par [Android](phone-android.fr.md) ou [iPhone](phone-iphone.fr.md).

**Le bouton qu’il vous faut : Chercher la cause**

## Que faire

1. Ouvrez Proxy Workbench : une page s’affiche dans votre navigateur. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download) (en anglais).
2. À gauche, choisissez **Internet ouvert**. La première fois, l’application demande ce que vous voulez faire : cliquez sur **Ouvrir des sites bloqués**.
3. Cliquez sur **Pourquoi ce site ne s’ouvre-t-il pas ?** Un champ pour l’adresse apparaît.
4. Dans **Adresse du site**, tapez le site, par exemple `example.org`. Pour une messagerie, tapez l’adresse de son site : `whatsapp.com`, `signal.org` ou `discord.com`. Telegram a [son propre bouton](telegram.fr.md).
5. Cliquez sur **Chercher la cause**. Après une courte attente, vous voyez la raison en mots simples et un bouton vert en dessous.
6. Cliquez sur ce bouton vert et suivez le message à côté.
7. Rechargez la page du site.

<!-- screenshot: ../assets/screenshots/open/why-result.fr.png | alt: La raison pour laquelle un site ne s’ouvre pas et un bouton vert qui peut aider -->

## Les boutons que vous pouvez voir

- **Ouvrir un site sans serveur.** L’application cherche un moyen gratuit de contourner le blocage. Quand elle indique que c’est activé, cliquez sur **Utiliser pour le navigateur et la plupart des programmes**.
- **Ajouter une clé.** Ce site ne s’ouvre qu’en passant par un serveur dans un autre pays. [J’ai une clé](i-have-a-key.fr.md) · [Je n’ai pas de clé](no-key.fr.md)
- **Ouvrir via la connexion.** Vous avez déjà une clé, et l’application va l’utiliser.
- **Changer d’adresse IP.** Le réseau n’y est pour rien. C’est le site lui-même qui vous refuse l’accès.

## Si ça n’a pas marché

- **« Le site s’ouvre d’ici ».** Votre réseau ne le bloque pas. Rechargez la page ou désactivez les extensions du navigateur.
- **Le site s’ouvre, mais pas la messagerie.** Une messagerie utilise aussi d’autres adresses. [Connectez-vous avec une clé](i-have-a-key.fr.md).
- **« C’est une supposition ».** Certaines vérifications sont restées sans réponse. Attendez une minute et cliquez de nouveau sur **Chercher la cause**.
- **Seuls les sites des banques et des services publics s’ouvrent.** Lisez [Seuls quelques sites autorisés s’ouvrent](allowed-sites-only.fr.md).
- **Il n’y a pas « Internet ouvert » à gauche.** Cette partie n’existe que dans les versions plus récentes que la 3.3.3. Le numéro de la vôtre est écrit en bas de la page de l’application. Les nouvelles versions apparaissent dans la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases).
- **Autre chose.** Lisez [Ça ne marche pas : que faire ?](it-does-not-work.fr.md).

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
