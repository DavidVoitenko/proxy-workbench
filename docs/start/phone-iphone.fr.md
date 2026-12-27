---
layout: guide
lang: fr
title: "Connecter un iPhone : trois méthodes"
description: "Avec des serveurs gratuits depuis un ordinateur, sans application sur le même Wi-Fi ou avec votre proxy."
entrance: open
order: 3
---

# Connecter un iPhone : trois méthodes

[English](phone-iphone.md)

**Téléphone et autres appareils → iPhone et Apple TV → VPN avec changement automatique de serveur**

Installez l’application gratuite sing-box sur votre iPhone ou iPad. Choisissez « Nouveau profil » → « Scanner un code QR ». Enregistrez le profil et autorisez la connexion VPN. Fonctionne sans cet ordinateur. La liste se met à jour automatiquement. Les responsables des serveurs publics peuvent voir quels sites vous consultez.

[sing-box · Profil avec options](iphone-auto-switch.fr.md) · [Sans application ni App Store](iphone-built-in-vpn.fr.md) · [Ajouter Proxy Workbench à l’écran d’accueil](iphone-home-screen.fr.md)

Pas d’ordinateur ? [Configurez un VPN gratuit sur un iPhone sans ordinateur](iphone-without-computer.fr.md). Vous ne savez pas quelle méthode choisir ? [Répondez à trois courtes questions](iphone.fr.md).

**D’abord, sur l’ordinateur :** ouvrez Proxy Workbench, choisissez **Internet**, appuyez sur **Toutes les méthodes et réglages**, puis sur **Connecter un téléphone, une télé, une console ou un routeur** et **iPhone et Apple TV**. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html) et [ouvrez-la en toute sécurité](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Ce qu’il vous faut | Fonctionne hors de chez vous |
| --- | --- | --- |
| [1. Avec des serveurs gratuits](#1-avec-des-serveurs-gratuits) | Rien de personnel | Oui, tant que les serveurs utilisés fonctionnent |
| [2. Sans application, sur ce Wi-Fi](#2-sans-application-sur-ce-wi-fi) | Un ordinateur qui reste allumé | Non |
| [3. Avec mon proxy](#3-avec-mon-proxy) | Un proxy acheté | Oui |

## 1. Avec des serveurs gratuits

1. Sur l’ordinateur, choisissez **Avec des serveurs gratuits** et appuyez sur **Trouver des serveurs et afficher le code**. L’ordinateur cherche et vérifie des serveurs gratuits, puis affiche un code.
2. Pointez l’appareil photo de l’iPhone vers le code et ouvrez la page. Safari indique que la connexion n’est pas privée. C’est normal, car la page se trouve sur votre ordinateur : touchez **Afficher les détails**, puis **visiter ce site web**.
3. La page se remplit toute seule. Si elle demande un code, saisissez celui affiché sur l’ordinateur et touchez **Recevoir**.
4. Touchez **Installer** à côté du nom de l’application, puis téléchargez-la depuis l’App Store.
5. Revenez à la page et touchez **Ajouter à** suivi du même nom.
6. Activez la connexion dans l’application. Quand l’iPhone demande l’autorisation d’ajouter une configuration VPN, touchez **Autoriser**.
7. Ouvrez le site qui ne s’ouvrait pas.

<img src="../assets/screenshots/open/phone-qr.webp" alt="L’ordinateur affiche un code pour l’iPhone" width="440">

La liste du téléphone se met à jour tant que l’ordinateur reste allumé et que les deux appareils sont sur le même Wi-Fi. Hors de chez vous, le téléphone garde la dernière liste. Les serveurs gratuits cessent souvent de fonctionner rapidement.

Ces serveurs appartiennent à des inconnus, qui voient les sites que vous ouvrez. N’y saisissez pas de mot de passe et n’ouvrez pas votre banque.

## 2. Sans application, sur ce Wi-Fi

**Wi-Fi domestique**

Pour les iPhone et iPad de ce réseau. Laissez cet ordinateur allumé et connecté via un serveur pour tous les sites. Le profil configure le Wi-Fi et le proxy. Le mot de passe reste dans le profil sur votre appareil. Sans cet ordinateur, le chargement des sites dans Safari reste en attente ou un message d’erreur s’affiche. Les applications qui ignorent le proxy peuvent se connecter directement. Le partage reste actif jusqu’à ce que vous le désactiviez.

**Afficher le code QR** · Un seul téléchargement sur le réseau domestique dans les 5 minutes. Gardez le code confidentiel. Ouvrez le lien du code dans Safari sur le même réseau. En cas d’alerte, comparez l’adresse et l’empreinte du certificat. Autorisez le téléchargement. Dans les 8 minutes, ouvrez Réglages → Profil téléchargé → Installer.

**Arrêter le partage pour tous les appareils** · Partage arrêté. Supprimez le profil Wi-Fi dans les réglages de l’appareil pour rétablir votre accès précédent.

### Autres méthodes avec cet ordinateur

1. Sur l’ordinateur, appuyez sur **Se connecter** et attendez le message **Vous êtes connecté**.
2. Choisissez **Sans application, par ce Wi-Fi**. Un code apparaît.
3. Scannez-le avec l’iPhone et touchez **Copier l’adresse** sur la page.
4. Sur l’iPhone, ouvrez **Réglages → Wi-Fi** et touchez le « i » à côté de votre réseau.
5. Tout en bas, ouvrez **Configurer le proxy**, choisissez **Automatique**, collez l’adresse dans **URL** et touchez **Enregistrer**.
6. Revenez à la page et touchez **Vérifier**.

Safari et la plupart des applications fonctionnent ainsi. Les appels, les jeux, les e-mails et certaines messageries ne passent pas par l’ordinateur. Telegram a son propre bouton sur la même page. Cette connexion fonctionne jusqu’à ce que vous désactiviez le partage sur l’ordinateur, pour huit appareils au maximum à la fois : appuyez sur **Un autre téléphone** pour ajouter le suivant. Si l’ordinateur est éteint ou n’a plus de connexion depuis environ une minute et demie, l’iPhone ne vous prévient pas : il se connecte directement à Internet et les sites voient votre propre adresse. Quand la connexion revient, la même adresse fonctionne de nouveau. Vous n’avez besoin d’un nouveau code et d’une nouvelle adresse que si le routeur en a donné une autre à l’ordinateur.

**Quand vous avez fini,** choisissez **Désactivée** au même endroit. Sinon, une fois l’ordinateur éteint, les sites s’ouvriront lentement, ne s’ouvriront pas du tout ou s’ouvriront directement et verront votre adresse.

## 3. Avec mon proxy

1. Sur l’ordinateur, [ajoutez votre proxy](own-proxy.fr.md) et connectez-vous.
2. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Connecter un téléphone, une télé, une console ou un routeur**, **iPhone et Apple TV** et **Avec mon serveur**. Un code apparaît.
3. Sur l’iPhone, suivez les étapes 2 à 7 de la première méthode.

Le téléphone fonctionnera ensuite sans l’ordinateur. Le code donne accès à votre proxy : ne le montrez pas à des inconnus. Un lien de [votre propre serveur](i-have-a-key.fr.md) se transmet de la même façon.

## Si ça n’a pas marché

- **La page ne s’ouvre pas sur le téléphone.** Vérifiez que le téléphone est sur le même Wi-Fi. Un réseau invité empêche souvent les appareils de communiquer entre eux.
- **L’application n’est pas dans l’App Store.** Le choix dépend du pays associé à votre compte. Sur l’ordinateur, appuyez sur **Choisir une autre application**.
- **L’application demande de l’argent tout de suite.** Comparez le nom du développeur avec celui indiqué sur la page : il existe des imitations. Certaines applications fiables sont aussi payantes ; choisissez-en une autre.
- **Le téléphone est connecté, mais les sites ne s’ouvrent pas.** Affichez de nouveau le code et transférez une liste à jour, ou essayez la deuxième méthode.
- **Votre proxy ne convient pas.** L’ordinateur vous l’indique et en donne la raison. Appuyez sur **Choisir une autre application**.
- **Vous n’avez pas d’ordinateur.** Suivez le [guide pour configurer un VPN gratuit sans ordinateur](iphone-without-computer.fr.md). Pour la troisième méthode avec votre propre proxy, l’ordinateur d’un proche suffit une seule fois.

Ces applications sont créées par d’autres personnes, et ce projet ne les contrôle pas.

Voir aussi : [DNS chiffré en un fichier et proxy Wi-Fi](iphone-dns-proxy.fr.md) · [cinq applications gratuites sans ordinateur](iphone-apps.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
