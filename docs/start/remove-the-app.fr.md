---
layout: guide
lang: fr
title: "Désinstaller l’application"
description: "Un bouton rend à l’ordinateur ses réglages habituels. Supprimez ensuite le programme."
entrance: both
order: 5
---

# Désinstaller l’application

[English](remove-the-app.md)

Vous n’avez plus besoin de Proxy Workbench ? Laissez d’abord l’application rendre à l’ordinateur ses réglages habituels, puis supprimez-la.

**Le bouton qu’il vous faut : Tout retirer de cet ordinateur**

## Sur un ordinateur

1. Ouvrez l’application et choisissez **Internet** à gauche. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Tout retirer de cet ordinateur**.
2. Appuyez sur **Tout rétablir**. L’application se déconnecte, rétablit les réglages internet, ferme l’accès aux autres appareils et ne démarre plus avec l’ordinateur. Elle vérifie chaque point.
3. Attendez **L’ordinateur est revenu à sa configuration précédente.** Une ligne sans coche indique ce qu’il reste à faire.
4. Vous n’avez plus besoin de vos serveurs, mots de passe ni résultats ? Cochez **Je comprends que la suppression est définitive** et appuyez sur **Tout supprimer et fermer l’application**. Rien ne pourra être récupéré.
5. Vous avez activé Telegram ici ? Dans Telegram, choisissez **Réglages → Avancé → Type de connexion**, puis **Désactiver le proxy**.
6. Quittez l’application et supprimez le programme.
   - **Windows :** ouvrez **Paramètres → Applications → Applications installées**, trouvez **Proxy Workbench** et appuyez sur **Désinstaller**. Version portable ? Supprimez son dossier.
   - **Mac :** dans **Applications**, faites glisser **Proxy Workbench** vers la Corbeille. Elle n’y est pas ? Vous l’avez installée par commande : dans le Finder, appuyez sur `Shift + Command + G` et saisissez `~/Applications`.
   - **Linux :** supprimez le fichier AppImage.

L’application a configuré un serveur pour vous ? Avant l’étape 1, appuyez sur **Retirer du serveur**, comme [indiqué ici](own-server.fr.md#si-ça-na-pas-marché). Puis mettez fin à la location sur le site de l’hébergeur, sinon vous continuerez à payer.

## Sur un téléphone

- **Android :** ouvrez Workbench VPN et touchez **Se déconnecter**. Supprimez ensuite l’application comme n’importe quelle autre.
- **iPhone :** supprimez l’application installée depuis l’App Store. Vous avez utilisé la méthode sans application ? Ouvrez **Réglages → Wi-Fi**, touchez le « i » à côté de votre réseau, puis **Configurer le proxy** et **Désactivé**.

## Si ça n’a pas marché

- **Internet ne fonctionne plus.** Réinstallez l’application, lancez-la et laissez-la [rétablir les réglages](it-does-not-work.fr.md#internet-ne-marche-plus-du-tout). Puis supprimez-la à nouveau.
- **Vous avez déjà supprimé le programme.** Réinstallez-le, faites les étapes 1 à 3, puis supprimez-le de nouveau.
- **Telegram ne se connecte pas.** Son proxy est encore activé : faites l’étape 5.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
