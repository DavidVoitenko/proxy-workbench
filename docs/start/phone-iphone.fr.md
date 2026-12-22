---
layout: guide
lang: fr
title: "Connecter un iPhone : trois méthodes"
description: "Avec votre serveur, avec des serveurs gratuits depuis un ordinateur ou sans application sur le même Wi-Fi."
entrance: open
order: 3
---

# Connecter un iPhone : trois méthodes

[English](phone-iphone.md)

Nous n’avons pas d’application pour iPhone. Votre ordinateur prépare tout, puis l’iPhone lit un code. L’ordinateur et le téléphone doivent être sur le même Wi-Fi.

**D’abord, sur l’ordinateur :** ouvrez Proxy Workbench, choisissez **Internet ouvert**, appuyez sur **Connecter un téléphone**, puis sur **iPhone**. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download).

| | Ce qu’il vous faut | Fonctionne hors de chez vous |
| --- | --- | --- |
| [1. Avec mon propre serveur](#1-avec-mon-propre-serveur) | Un lien fourni par un service VPN, un proche ou votre serveur | Oui |
| [2. Sans mon propre serveur](#2-sans-mon-propre-serveur) | Rien | Oui, tant que les serveurs utilisés fonctionnent |
| [3. Sans application, sur ce Wi-Fi](#3-sans-application-sur-ce-wi-fi) | Un ordinateur qui reste allumé | Non |

## 1. Avec mon propre serveur

1. Sur l’ordinateur, [ajoutez le lien](i-have-a-key.fr.md), puis choisissez **Avec mon propre serveur**. Un code apparaît.
2. Pointez l’appareil photo de l’iPhone vers le code et ouvrez la page.
3. Saisissez le nombre affiché sur l’ordinateur et touchez **Recevoir**.
4. Touchez **Installer** et téléchargez l’application depuis l’App Store.
5. Revenez à la page et touchez **Ajouter à** suivi du nom de l’application.
6. Activez la connexion dans l’application. Quand l’iPhone demande l’autorisation d’ajouter une configuration VPN, touchez **Autoriser**.
7. Ouvrez le site qui ne s’ouvrait pas.

<img src="../assets/screenshots/open/phone-qr.webp" alt="L’ordinateur affiche un code pour l’iPhone et le nombre à saisir" width="440">

Le téléphone fonctionnera ensuite sans l’ordinateur. Le code donne accès à votre serveur : ne le montrez pas à des inconnus.

## 2. Sans mon propre serveur

1. Sur l’ordinateur, choisissez **Sans mon propre serveur**.
2. Appuyez sur **Trouver des serveurs et afficher le code**. L’ordinateur cherche des serveurs gratuits et les vérifie.
3. Sur l’iPhone, suivez les étapes 2 à 7 de la première méthode.

La liste du téléphone se met à jour toute seule tant que l’ordinateur reste allumé et que les deux appareils sont sur le même Wi-Fi. Hors de chez vous, le téléphone garde la dernière liste. Les serveurs gratuits cessent souvent de fonctionner rapidement.

Ces serveurs appartiennent à des inconnus, qui voient les sites que vous ouvrez. N’y saisissez pas de mot de passe et n’ouvrez pas votre banque.

## 3. Sans application, sur ce Wi-Fi

1. Sur l’ordinateur, appuyez sur **Se connecter** et attendez le message **Connecté. Vous pouvez ouvrir des sites**.
2. Choisissez **Sans application, sur ce Wi-Fi**. Un code apparaît.
3. Scannez-le avec l’iPhone et touchez **Copier l’adresse** sur la page.
4. Sur l’iPhone, ouvrez **Réglages → Wi-Fi** et touchez le « i » à côté de votre réseau.
5. Tout en bas, ouvrez **Configurer le proxy**, choisissez **Automatique**, collez l’adresse dans **URL** et touchez **Enregistrer**.
6. Revenez à la page et touchez **Vérifier**.

Safari et la plupart des applications fonctionnent ainsi. Les appels, les jeux, les e-mails et certaines messageries ne passent pas par l’ordinateur. Telegram a son propre bouton sur la même page. Le code est prévu pour un téléphone et expire au bout de deux heures.

**Quand vous avez fini,** choisissez **Désactivé** au même endroit. Sinon, les sites s’ouvriront très lentement, ou pas du tout, quand l’ordinateur sera éteint.

## Si ça n’a pas marché

- **La page ne s’ouvre pas sur le téléphone.** Vérifiez que le téléphone est sur le même Wi-Fi. Un réseau invité empêche souvent les appareils de communiquer entre eux.
- **L’application n’est pas dans l’App Store de votre pays.** Sur l’ordinateur, appuyez sur **Choisir une autre application**.
- **L’application demande de l’argent tout de suite.** Comparez le nom du développeur avec celui indiqué sur la page : il existe des imitations. Certaines applications fiables sont aussi payantes ; choisissez-en une autre.
- **Le téléphone est connecté, mais les sites ne s’ouvrent pas.** Affichez de nouveau le code et transférez une liste à jour, ou essayez la troisième méthode.
- **Votre serveur ne convient pas.** L’ordinateur vous l’indique et en donne la raison. Choisissez une autre application ou un autre serveur.
- **Vous n’avez pas d’ordinateur.** Installez l’une de ces applications et collez-y le lien fourni par votre service VPN : Happ, Streisand, Karing, Hiddify ou Shadowrocket.

Ces applications sont créées par d’autres personnes, et ce projet ne les contrôle pas. Nous avons vérifié les trois méthodes sans vrai iPhone.
