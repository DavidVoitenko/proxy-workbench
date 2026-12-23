---
layout: guide
lang: fr
title: "Désinstaller l’application"
description: "Rendez d’abord à l’ordinateur ses réglages habituels, puis supprimez le programme et ses données."
entrance: open
order: 13
---

# Désinstaller l’application

[English](remove-the-app.md)

Vous n’avez plus besoin de Proxy Workbench ? Rendez d’abord à l’ordinateur ses réglages habituels, puis supprimez l’application.

## Sur un ordinateur

1. Ouvrez l’application, choisissez **Internet**, puis appuyez sur **Se déconnecter**.
2. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Choisir les sites passant par la connexion**. Décochez **Se connecter au démarrage de l’ordinateur**, puis appuyez sur **Enregistrer**.
3. Vous avez activé Telegram ici ? Dans Telegram, choisissez **Réglages → Avancé → Type de connexion**, puis **Désactiver le proxy**.
4. Quittez l’application : sur Mac, depuis le menu près de l’horloge ; sur Windows, avec **Quit Proxy Workbench** dans le menu Démarrer.
5. Supprimez le programme.
   - **Windows :** ouvrez **Réglages → Applications → Applications installées**, trouvez **Proxy Workbench** et appuyez sur **Désinstaller**. Vous utilisez la version portable ? Supprimez son dossier.
   - **Mac :** dans **Applications**, faites glisser **Proxy Workbench** dans la Corbeille.
   - **Linux :** supprimez le fichier AppImage.
6. Vos liens, proxys et résultats restent sur l’ordinateur. Vous n’en avez pas besoin ? Supprimez aussi [le dossier de données](new-computer.fr.md#que-faire).

L’application a configuré un serveur pour vous ? Avant l’étape 4, appuyez sur **Retirer du serveur**, comme [indiqué ici](own-server.fr.md#si-ça-na-pas-marché). Puis mettez fin à la location sur le site de l’hébergeur, sinon vous continuerez à payer.

## Sur un téléphone

- **Android :** ouvrez Workbench VPN et appuyez sur **Se déconnecter**. Supprimez ensuite l’application comme n’importe quelle autre.
- **iPhone :** supprimez l’application depuis l’App Store. Vous avez utilisé la méthode sans application ? Ouvrez **Réglages → Wi-Fi**, touchez le « i » à côté de votre réseau, puis **Configurer le proxy** et **Désactivée**.

## Si ça n’a pas marché

- **Internet ne fonctionne plus.** Réinstallez l’application, lancez-la et laissez-la [rétablir les réglages](it-does-not-work.fr.md#internet-ne-marche-plus-du-tout). Puis supprimez-la à nouveau.
- **Telegram ne se connecte pas.** Son proxy est encore activé : faites l’étape 3.

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
