---
layout: guide
lang: fr
title: "Faire passer un programme par le VPN"
description: "Excluez un programme du VPN ou faites passer uniquement celui-ci par le VPN."
entrance: open
order: 17
---

# Faire passer un programme par le VPN

[English](one-program.md)

Un jeu ou un logiciel bancaire refuse de fonctionner avec le VPN ? Laissez-le se connecter directement. Ou, à l’inverse, faites passer un seul programme par le VPN.

## Exclure un programme du VPN sur ordinateur

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Choisir les sites passant par la connexion**.
3. Sous **Programmes sans VPN**, appuyez sur **Choisir un programme** et sélectionnez son fichier. Le choix est enregistré aussitôt.
4. Le programme en lance un autre, par exemple un jeu depuis son lanceur ? Ajoutez aussi celui-là.

Dans ces programmes, les sites voient votre adresse habituelle. La liste est inactive tant que **Toujours masquer mon adresse** est activé. Sur un Mac sous macOS 27, ce bouton n’existe pas : ce Mac ne distingue pas les programmes. Choisissez **Tous sauf** et indiquez plutôt les sites.

## Faire passer un seul programme par le VPN sur ordinateur

1. Au même endroit, choisissez **Seulement les programmes que je règle moi-même**, puis appuyez sur **Enregistrer**.
2. Appuyez sur **Se connecter** et ouvrez **Détails**. Copiez l’**Adresse locale**.
3. Dans les réglages du programme, trouvez le proxy et saisissez cette adresse.

Le navigateur et tous les autres programmes se connectent alors comme avant.

## Sur un téléphone Android

1. Dans [Workbench VPN](phone-android.fr.md), touchez **Plus**, puis **Applications utilisant le VPN**.
2. Désactivez les applications qui doivent rester en dehors du VPN. Vous pouvez en choisir jusqu’à 50.

## Si ça n’a pas marché

- **Le programme passe toujours par le VPN.** Fermez-le et relancez-le. Sous Linux, choisissez le programme lui-même, généralement dans `/usr/lib` ou `/opt`. Cette méthode ne fonctionne pas avec Snap, Flatpak ni AppImage.
- **La ligne indique « Fournisseur introuvable dans ce stockage. Actualisez la liste ».** Une mise à jour a déplacé le programme. Supprimez la ligne et choisissez-le de nouveau.
- **Le programme n’a pas de champ pour un proxy.** Dans ce cas, [**Tout l’ordinateur**](whole-computer.fr.md) avec une liste de programmes à exclure est plus simple.

Un problème ? Demandez à une IA ou [écrivez au projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
