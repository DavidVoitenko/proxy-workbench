---
layout: guide
lang: fr
title: "Partager votre internet avec un proche"
description: "Vous vivez là où les sites s’ouvrent librement. Laissez un proche aller sur internet en passant par votre ordinateur."
entrance: open
order: 7
---

# Partager votre internet avec un proche

[English](help-relatives.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Il vous faut une version plus récente que la 3.3.3.** Le numéro est écrit en bas de la page de l’application. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) ne propose rien de plus récent, ces boutons n’existent pas encore dans l’application.
<!-- {% endcomment %} -->

Vous vivez là où les sites s’ouvrent librement, mais ce n’est pas le cas de votre proche. Il peut aller sur internet en passant par l’ordinateur de votre domicile, tant que celui-ci est allumé. C’est gratuit. Cela ne marche que si votre fournisseur d’accès laisse d’autres personnes se connecter à votre ordinateur : l’application le vérifie quand vous commencez.

> **Tout ce que votre invité fait en ligne semblera venir de vous.** Votre fournisseur d’accès voit quels sites il ouvre. Partagez seulement avec des personnes de confiance et vérifiez que votre fournisseur l’autorise.

**Le bouton qu’il vous faut : Commencer le partage**

## Que faire

1. Sur votre ordinateur, ouvrez Proxy Workbench et choisissez **Internet ouvert** à gauche. La première fois, cliquez sur **Ouvrir des sites bloqués**. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download) (en anglais).
2. Cliquez sur **Le téléphone et les autres**, puis sur **Aider un proche : partager votre internet**. Vous voyez un avertissement et trois nombres : 2000 Mo par jour, 30 jours, une personne. Vous pouvez les laisser tels quels.
3. Cliquez sur **Voir ce qui va changer**. L’application montre quels ports elle va ouvrir sur cet ordinateur.
4. Cochez **Je fais confiance à ces personnes et je comprends le risque**.
5. Cliquez sur **Commencer le partage**. Si Windows ou macOS demande s’il faut autoriser les connexions entrantes, acceptez.
6. Cliquez sur **Copier l’invitation**. Envoyez-la à cette personne seulement, par un moyen qui marche à coup sûr chez elle, par exemple l’e-mail. Ne la publiez jamais dans une discussion de groupe : toute personne qui l’a peut utiliser votre internet.

<!-- screenshot: ../assets/screenshots/open/help-sharing.fr.png | alt: Le partage est actif, avec les boutons Copier l’invitation et Arrêter le partage -->

## Ce que fait votre proche

1. Dans **Internet ouvert**, il clique sur **Solutions sans clé personnelle**, puis sur **Une invitation d’un proche**.
2. Il colle toute l’invitation, clique sur **Ajouter**, puis sur **Se connecter**.

Sur un téléphone, l’invitation est une clé ordinaire : lisez la page [Android](phone-android.fr.md) ou [iPhone](phone-iphone.fr.md). Votre proche n’a pas l’application et ne peut pas la télécharger ? [Transmettez-la sans internet](without-internet.fr.md).

Ne laissez pas votre ordinateur se mettre en veille. Pour arrêter, cliquez sur **Arrêter le partage**.

## Si ça n’a pas marché

- **« Votre fournisseur ne permet pas de se connecter à cet ordinateur de l’extérieur ».** Beaucoup de fournisseurs mettent plusieurs logements derrière une seule adresse. Louez [votre propre serveur](own-server.fr.md) et envoyez à votre proche une clé de ce serveur.
- **Ça marchait, puis ça s’est arrêté.** L’adresse internet de votre domicile a sans doute changé. Cliquez sur **Copier l’invitation** à côté du nom de l’invité et envoyez-la de nouveau.
- **C’est lent.** Chaque page passe deux fois par votre connexion : elle entre, puis elle ressort.
- **Vous vivez tous les deux là où des sites sont bloqués.** Le partage n’aidera pas. Si vous avez une clé qui fonctionne, [transmettez-la](without-internet.fr.md).

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
