---
layout: guide
lang: fr
title: "Choisir ce qui passe par le VPN"
description: "Tout l’ordinateur ou seulement le navigateur, tous les sites ou seulement certains."
entrance: open
order: 9
---

# Choisir ce qui passe par le VPN

[English](whole-computer.md)

Au départ, le VPN protège le navigateur et la plupart des programmes. Certains l’ignorent et vont sur internet comme avant. Un bouton permet de faire passer tous les programmes par le VPN.

**Le bouton qu’il vous faut : Tout l’ordinateur**

## Tout l’ordinateur

1. Ouvrez Proxy Workbench et choisissez **Internet ouvert** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download).
2. Appuyez sur **Se connecter** et attendez le message **Connecté. Vous pouvez ouvrir des sites**.
3. Activez **Tout l’ordinateur**.
4. Le système demande votre autorisation. Sur Mac ou Linux, saisissez votre mot de passe ; sous Windows, appuyez sur **Oui**. Cette fenêtre appartient au système : l’application ne voit pas votre mot de passe.
5. Attendez que **Tous les navigateurs et les applications** apparaisse sous le bouton.

<!-- screenshot: ../assets/screenshots/open/whole-computer.png | alt: Le bouton Tout l’ordinateur est activé et le texte Tous les navigateurs et les applications apparaît dessous -->

Désactivez le bouton pour que le VPN protège de nouveau seulement le navigateur et la plupart des programmes. Rien n’est installé dans le système : après avoir relancé l’application, vous devrez donc redonner votre autorisation.

## Seulement certains sites

1. Appuyez sur **Toutes les solutions et réglages**, puis sur **Choisir les sites qui passent par la connexion**.
2. Choisissez l’une de ces options :
   - **Tout.**
   - **Seulement les sites de ma liste.** Les autres s’ouvrent directement, sans VPN.
   - **Tout sauf.** Choisissez cette option pour votre banque et les sites qui refusent le VPN.
3. Saisissez les sites, un par ligne.
4. Appuyez sur **Enregistrer**.

Les sites qui s’ouvrent directement voient toujours votre adresse.

## Bloquer internet si le VPN tombe

Au même endroit, cochez **Rester hors ligne si la connexion est perdue**. Si le VPN s’arrête, les sites attendent son retour. Pour utiliser internet sans le VPN, appuyez sur **Se déconnecter**.

## Si ça n’a pas marché

- **Vous avez fermé la fenêtre du système.** Activez de nouveau le bouton et acceptez.
- **C’est un ordinateur du travail ou de l’école.** Il peut refuser ce réglage. Laissez le bouton désactivé : le navigateur fonctionne quand même.
- **Un autre VPN est actif.** Désactivez-le d’abord.
- **Sous Linux, aucune fenêtre ne demande le mot de passe.** Le bureau a besoin de `pkexec`. Installez le paquet `polkit`, puis réessayez.
- **Un site refuse de s’ouvrir.** Ajoutez-le à la liste **Tout sauf**.
