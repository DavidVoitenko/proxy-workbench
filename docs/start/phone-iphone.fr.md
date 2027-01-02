---
layout: guide
lang: fr
title: "Connecter un iPhone : trois méthodes"
description: "Utilisez sing-box, connectez-vous à votre serveur IKEv2 ou configurez le Wi-Fi domestique en un seul profil."
entrance: open
order: 3
---

# Connecter un iPhone : trois méthodes

[English](phone-iphone.md)

Dans Proxy Workbench, ouvrez **Téléphone et autres appareils → iPhone et Apple TV** pour configurer un iPhone ou un iPad. Pour sing-box, un simple accès à Internet suffit. Pour transférer un profil privé, connectez les deux appareils au même réseau domestique. Aucun abonnement payant Apple Developer n’est nécessaire.

Pas d’ordinateur ? [Configurez un VPN gratuit sur un iPhone sans ordinateur](iphone-without-computer.fr.md). Vous ne savez pas quelle méthode choisir ? [Répondez à trois courtes questions](iphone.fr.md).

**D’abord, sur l’ordinateur :** ouvrez Proxy Workbench, choisissez **Internet**, appuyez sur **Toutes les méthodes et réglages**, puis sur **Connecter un téléphone, une télé, une console ou un routeur** et **iPhone et Apple TV**. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html) et [ouvrez-la en toute sécurité](../program/download-warnings.md#if-your-system-warns-about-a-download).

| | Ce qu’il vous faut | Fonctionne hors de chez vous |
| --- | --- | --- |
| [sing-box](#1-avec-des-serveurs-gratuits) | Une application gratuite | Oui, la liste se met à jour via Internet |
| [VPN intégré](iphone-built-in-vpn.fr.md) | Votre serveur IKEv2 | Oui |
| [Wi-Fi domestique](#2-sans-application-sur-ce-wi-fi) | Un ordinateur qui reste allumé | Non |
| [Avec mon proxy](#3-avec-mon-proxy) | Un proxy acheté | Oui |

## 1. Avec des serveurs gratuits

Choisissez sing-box. Installez l’[application gratuite](https://apps.apple.com/app/sing-box-mt/id6785326793), ouvrez-la, touchez **Install Network Extension**, puis **Autoriser**, et saisissez le code de votre iPhone. Choisissez ensuite **Nouveau profil** → **Scanner un code QR**, scannez le code affiché sur l’ordinateur et touchez **Create**. La mise à jour automatique est déjà activée. Touchez ▶︎ pour démarrer le VPN. L’application Appareil photo de l’iPhone peut aussi lire ce code. Si le lecteur n’est pas disponible, [ajoutez le profil depuis le téléphone](iphone-auto-switch.fr.md). Le [profil change de serveur automatiquement](iphone-auto-switch.fr.md) et se met à jour même loin de l’ordinateur.

Sur un Mac sous macOS 13 ou une version ultérieure, installez [sing-box pour macOS](https://sing-box.sagernet.org/en/docs/clients/apple/). Cliquez sur **Copier le lien** dans Proxy Workbench. Créez un profil Remote dans sing-box, collez le lien, enregistrez et activez le VPN. Vous pouvez transférer le profil vers une [Apple TV](apple-tv.fr.md) depuis un iPhone ou un iPad.

Si vous avez [votre propre serveur IKEv2](iphone-built-in-vpn.fr.md), choisissez **VPN intégré**. Une fois le profil installé, vous pouvez vous connecter sans ordinateur ni application supplémentaire. [Configurez un démarrage rapide avec Raccourcis](iphone-auto-vpn.fr.md).

### Une liste depuis cet ordinateur pour une autre application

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

### Installer un seul profil

1. Connectez l’ordinateur via un serveur pour tous les sites. Utilisez cette méthode uniquement sur votre propre réseau. Rejoignez le même Wi-Fi domestique sur l’iPhone ou l’iPad. Choisissez **Wi-Fi domestique** dans la fenêtre.
2. Saisissez le nom exact du réseau et le mot de passe WPA2 ou WPA3. Cliquez sur **Afficher le code QR**. Le profil contient le mot de passe. Proxy Workbench ne l’enregistre pas sur l’ordinateur.
3. Utilisez l’appareil photo pour ouvrir le code dans Safari. Gardez le code confidentiel, car il donne accès au mot de passe. Le lien permet un seul téléchargement dans les cinq minutes. Si Safari affiche une alerte sur le certificat, comparez l’adresse et l’empreinte SHA-256 avec celles de l’écran de l’ordinateur. Annulez si elles diffèrent ou si vous ne pouvez pas les vérifier.
4. Autorisez le téléchargement. Dans les huit minutes, ouvrez Réglages → Profil téléchargé, vérifiez le nom du réseau et touchez Installer. Dans les réglages Wi-Fi, vérifiez que Configurer le proxy indique Automatique. Ouvrez un site dans Safari. Pour voir la liste des appareils sur l’ordinateur, fermez puis rouvrez **Téléphone et autres appareils**.

Quand l’ordinateur est éteint, les sites dans Safari restent normalement en attente ou affichent une erreur. Vous pouvez cocher la case autorisant l’accès direct en cas de panne du proxy. Les sites peuvent alors voir votre adresse. Cette autorisation reste sur l’appareil même si vous changez la protection sur l’ordinateur par la suite. Pour la révoquer, installez un nouveau profil avec cette case décochée. Les applications qui ignorent le proxy système se connectent toujours directement. Utilisez un VPN pour ces applications.

Cliquez sur **Annuler le téléchargement** pour retirer le lien avant qu’il ne soit téléchargé. Pour annuler la configuration après l’installation, supprimez le profil dans Réglages → Général → VPN et gestion de l’appareil. Vous devrez peut-être vous reconnecter au Wi-Fi. **Arrêter le partage pour tous les appareils** sur l’ordinateur met fin au partage mais laisse le profil installé en place. Si l’ordinateur ou le téléphone change d’adresse, récupérez un nouveau code.

### Configurer manuellement avec accès direct en cas de panne

1. Sur l’ordinateur, appuyez sur **Se connecter** et attendez le message **Vous êtes connecté**.
2. Choisissez **Sans application, par ce Wi-Fi**. Un code apparaît.
3. Scannez-le avec l’iPhone et touchez **Copier l’adresse** sur la page.
4. Sur l’iPhone, ouvrez **Réglages → Wi-Fi** et touchez le « i » à côté de votre réseau.
5. Tout en bas, ouvrez **Configurer le proxy**, choisissez **Automatique**, collez l’adresse dans **URL** et touchez **Enregistrer**.
6. Revenez à la page et touchez **Vérifier**.

Safari et la plupart des applications fonctionnent ainsi. Les appels, les jeux, les e-mails et certaines messageries ne passent pas par l’ordinateur. Telegram a son propre bouton sur la même page. Cette connexion fonctionne jusqu’à ce que vous désactiviez le partage sur l’ordinateur, pour huit appareils au maximum à la fois : appuyez sur **Un autre téléphone** pour ajouter le suivant. Si l’ordinateur est éteint ou n’a plus de connexion depuis environ une minute et demie, l’iPhone ne vous prévient pas : il se connecte directement à Internet et les sites voient votre propre adresse. Quand la connexion revient, la même adresse fonctionne de nouveau. Vous n’avez besoin d’un nouveau code et d’une nouvelle adresse que si le routeur en a donné une autre à l’ordinateur.

**Quand vous avez fini,** choisissez **Désactivé** au même endroit. Sinon, une fois l’ordinateur éteint, les sites s’ouvriront lentement, ne s’ouvriront pas du tout ou s’ouvriront directement et verront votre adresse.

## 3. Avec mon proxy

1. Sur l’ordinateur, [ajoutez votre proxy](own-proxy.fr.md) et connectez-vous.
2. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Connecter un téléphone, une télé, une console ou un routeur**, **iPhone et Apple TV** et **Avec mon serveur**. Un code apparaît.
3. Sur l’iPhone, suivez les étapes 2 à 7 de la section sur la liste depuis cet ordinateur.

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
