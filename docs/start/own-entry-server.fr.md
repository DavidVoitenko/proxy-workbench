---
layout: guide
lang: fr
title: "Votre propre serveur d’entrée pour un réseau limité aux sites autorisés"
description: "Testez une adresse avant de payer davantage, puis reliez deux serveurs pour créer un passage vers internet."
entrance: expert
order: 32
---

# Votre propre serveur d’entrée pour un réseau limité aux sites autorisés

[English](own-entry-server.md)

Lisez d’abord [Seuls les sites autorisés s’ouvrent](allowed-sites-only.fr.md) : vous y découvrirez le coût, qui saura qui vous êtes et pourquoi personne ne peut garantir le résultat.

Pour le moment, l’application ne connaît les sites autorisés que dans un seul pays, et cette méthode en a besoin. Ailleurs, le premier test ne donne pas de réponse claire.

Il vous faut [votre propre serveur à l’étranger](own-server.fr.md) et de quoi payer un deuxième serveur dans le pays : le serveur d’entrée. Avant de continuer, l’application vérifie si le réseau laisse passer son adresse.

**Le bouton qu’il vous faut : Vérifier depuis cet ordinateur**

## Que faire

Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). Cliquez sur **Toutes les méthodes et réglages → Savoir pourquoi un site ne s’ouvre pas**, puis sur **Seuls quelques sites s’ouvrent ici**. L’application vous guide en sept étapes.

1. **Vérifier le réseau.** Désactivez tout VPN et connectez l’ordinateur au [point d’accès de votre téléphone](allowed-sites-only.fr.md#sur-un-ordinateur). Cliquez sur **Vérifier depuis cet ordinateur**.
2. **Un serveur à l’étranger.** Choisissez votre serveur à l’étranger et cliquez sur **Continuer**.
3. **Au nom de qui est le serveur.** Lisez l’avertissement. Continuez seulement si vous l’acceptez : cochez **Je comprends que le fournisseur sait qui je suis**, puis cliquez sur **Continuer**.
4. **Louer un serveur dans le pays.** Commandez le moins cher, avec paiement à l’heure. L’application affiche une ligne commençant par `ssh-ed25519` : collez-la à l’endroit où l’on vous demande une clé SSH. Saisissez l’adresse du nouveau serveur et cliquez sur **Continuer**.
5. **Vérifier son adresse.** Reconnectez-vous au point d’accès du téléphone et cliquez sur **Vérifier depuis cet ordinateur**. Ce test est décisif.
   - **L’adresse passe.** Passez à l’étape 6.
   - **Elle ne passe pas.** Commandez d’abord une nouvelle adresse, puis supprimez l’ancien serveur. Sinon, vous risquez de recevoir la même adresse. Saisissez la nouvelle et cliquez sur **Prendre une autre adresse**.
6. **Configurer le serveur.** Reconnectez l’ordinateur à son internet habituel et cliquez sur **Commencer la configuration**. Comparez l’empreinte avec celle du site de l’hébergeur. Elles sont identiques ? Cliquez sur **Elles sont identiques**, lisez les changements prévus, puis cliquez sur **Configurer le serveur**.
7. **Vérifier les deux serveurs ensemble.** Revenez au point d’accès du téléphone et cliquez sur **Vérifier depuis cet ordinateur**. Quand **Tout fonctionne** s’affiche, cliquez sur **Se connecter**.

<!-- screenshot: ../assets/screenshots/open/entry-check.png | alt: L’application indique si le réseau laisse passer l’adresse du serveur d’entrée -->

**À savoir.** Décidez à l’avance combien vous êtes prêt à perdre. L’application additionne vos dépenses pour vous montrer ce que vous avez déjà payé.

## Si ça n’a pas marché

- **Trois adresses de suite ne passent pas.** Cliquez sur **Un autre fournisseur** ou arrêtez-vous là. Recommencer au même endroit aide rarement.
- **Vous ne pouvez pas vérifier depuis cet ordinateur.** **Demander à quelqu’un sur place** crée un lien. Cette personne l’ouvre dans sa copie de l’application et vous envoie le résultat.
- **Ça a fonctionné, puis ça s’est arrêté.** Rouvrez la même rubrique et relancez la vérification. L’application indique lequel des deux serveurs ne répond pas.
- **Vous abandonnez.** Supprimez les deux serveurs sur les sites des hébergeurs, sinon vous continuerez à payer.

Cela n’a pas marché ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
