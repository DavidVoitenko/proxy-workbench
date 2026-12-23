---
layout: guide
lang: fr
title: "Votre propre serveur d’entrée pour un réseau limité aux sites autorisés"
description: "Testez une adresse avant de payer davantage, puis reliez deux serveurs pour en faire un seul passage vers internet."
entrance: open
order: 10
---

# Votre propre serveur d’entrée pour un réseau limité aux sites autorisés

[English](own-entry-server.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Il vous faut une version plus récente que la 3.3.3.** Le numéro est écrit en bas de la page de l’application. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) ne propose rien de plus récent, ces boutons n’existent pas encore dans l’application.
<!-- {% endcomment %} -->

Lisez d’abord [Seuls quelques sites autorisés s’ouvrent](allowed-sites-only.fr.md) : vous y verrez ce que cela coûte, qui saura qui vous êtes et pourquoi personne ne peut garantir le résultat.

Il vous faut [la clé d’un serveur à l’étranger](own-server.fr.md) et de l’argent pour un second serveur dans le pays. Avant que vous alliez plus loin, l’application vérifie si le réseau laisse passer l’adresse de ce second serveur.

**Le bouton qu’il vous faut : Vérifier depuis cet ordinateur**

## Que faire

Choisissez **Internet ouvert**, puis **Pourquoi ce site ne s’ouvre-t-il pas ?** et **Seuls quelques sites s’ouvrent ici**. L’application vous guide en sept étapes.

1. **Vérifier le réseau.** Coupez tout VPN et connectez l’ordinateur au [partage de connexion de votre téléphone](allowed-sites-only.fr.md#que-vérifier-en-premier). Cliquez sur **Vérifier depuis cet ordinateur**.
2. **Un serveur à l’étranger.** Choisissez la clé de votre serveur à l’étranger et cliquez sur **Continuer**.
3. **Au nom de qui est le serveur.** Lisez l’avertissement. Ne continuez que si vous l’acceptez : cochez **Je comprends que le fournisseur sait qui je suis** et cliquez sur **Continuer**.
4. **Louer un serveur dans le pays.** Commandez le moins cher, à l’heure. L’application affiche une ligne qui commence par `ssh-ed25519` : collez-la là où l’hébergeur vous demande une clé SSH. Tapez l’adresse du nouveau serveur et ce que vous avez payé, puis cliquez sur **Continuer**.
5. **Vérifier son adresse.** Revenez sur le partage de connexion du téléphone et cliquez sur **Vérifier depuis cet ordinateur**. C’est cette vérification qui décide.
   - **L’adresse s’ouvre.** Passez à l’étape 6.
   - **Elle ne s’ouvre pas.** Commandez d’abord une nouvelle adresse, et supprimez l’ancien serveur seulement après. Sinon, vous risquez de recevoir la même. Tapez ensuite la nouvelle adresse et cliquez sur **Prendre une autre adresse**.
6. **Configurer le serveur.** Connectez l’ordinateur à son internet habituel et cliquez sur **Commencer la configuration**. Comparez l’empreinte avec celle qu’affiche le site de l’hébergeur. C’est la même ? Cliquez sur **Elles sont identiques**, lisez la liste des changements et cliquez sur **Configurer le serveur**.
7. **Vérifier les deux serveurs ensemble.** Revenez sur le partage de connexion et cliquez sur **Vérifier depuis cet ordinateur**. Quand vous voyez **Tout fonctionne**, cliquez sur **Se connecter**.

<!-- screenshot: ../assets/screenshots/open/entry-check.fr.png | alt: L’application montre si le réseau laisse passer l’adresse du serveur d’entrée -->

L’application additionne ce que vous avez payé : vous voyez ainsi combien vous avez dépensé.

## Si ça n’a pas marché

- **Trois adresses de suite ne sont pas passées.** Choisissez **Un autre fournisseur** ou arrêtez-vous là. Insister au même endroit aide rarement.
- **Vous ne pouvez pas vérifier depuis cet ordinateur.** **Demander à quelqu’un sur place** crée un lien. Cette personne l’ouvre dans sa propre application et vous envoie la réponse.
- **Ça marchait, puis ça s’est arrêté.** Ouvrez la même partie et vérifiez de nouveau. L’application dit lequel des deux serveurs ne répond pas.
- **Vous abandonnez.** Supprimez les deux serveurs sur les sites des hébergeurs, sinon vous continuerez à payer.

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
