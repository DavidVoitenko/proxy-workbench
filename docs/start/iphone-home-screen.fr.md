---
layout: guide
lang: fr
title: "Proxy Workbench sur l’écran d’accueil de l’iPhone"
description: "Ajoutez l’icône dans Safari, importez le profil d’un pays et connectez-vous avec un raccourci. Vérifiez le pays vu par les sites et gardez le dernier résultat hors ligne."
entrance: open
order: 14.06
---

# Proxy Workbench sur l’écran d’accueil de l’iPhone

[English](iphone-home-screen.md)

Sur iPhone ou iPad, ouvrez [Proxy Workbench](https://proxyworkbench.com/my.fr.html) dans Safari. Touchez **Partager → Sur l’écran d’accueil**. Si vous voyez **Ouvrir comme app web**, laissez cette option activée. Touchez **Ajouter**. Ouvrez la page depuis la nouvelle icône tant que vous avez accès à Internet.

Nous recherchons, vérifions et actualisons les serveurs. L’[app sing-box de SagerNet et de ses contributeurs](https://github.com/SagerNet/sing-box-for-apple) active le VPN. Elle est distribuée sous [licence GPL version 3 ou ultérieure](https://github.com/SagerNet/sing-box-for-apple/blob/main/LICENSE). Des inconnus gèrent les serveurs gratuits et peuvent voir les sites que vous consultez. Évitez de saisir des mots de passe et d’accéder à votre compte bancaire.

## Première connexion

1. Touchez **Configurer**, puis [**Installer sing-box depuis l’App Store**](https://apps.apple.com/app/id6785326793). Si vous avez déjà l’app, passez directement à l’étape suivante.
2. Gardez **Tous les pays** ou touchez **Choisir un pays**. Touchez **Ajouter à sing-box**, puis **Ouvrir** et confirmez l’importation. Dans sing-box, touchez **Import**, puis **Create**.
3. La première fois, touchez **Install Network Extension** dans sing-box, puis **Autoriser**, et saisissez le code de votre iPhone. Sélectionnez le nouveau profil et touchez ▶︎. Sur la page de configuration, touchez **Vérifier le VPN**.

Vous voulez choisir un pays pour certains sites ou bloquer la publicité ? À l’étape 2, gardez **Tous les pays** et cochez **Profil avec options**. La case est décochée par défaut. La page vérifie la liste sur GitHub. Si le profil est absent, le profil standard reste sélectionné. Décochez la case pour revenir au profil standard. Dans sing-box, ouvrez [Groups](iphone-auto-switch.fr.md). Si vous avez déjà ajouté les deux profils, revenez au profil standard dans sing-box.

## Se connecter avec le grand bouton

1. Dans **Raccourcis**, touchez **+** et recherchez **sing-box**. Ajoutez **Start sing-box** et choisissez le profil Proxy Workbench que vous venez d’utiliser.
2. Nommez le raccourci **Proxy Workbench**. Lancez-le dans Raccourcis et vérifiez la connexion dans sing-box.
3. Dans notre app web, ouvrez **Connexion en un geste** et activez **Utiliser mon raccourci Proxy Workbench**. Le bouton **Se connecter** [lance désormais ce raccourci](https://support.apple.com/en-us/guide/shortcuts/apd624386f42/ios). iOS peut demander une confirmation. Désactivez l’option pour retrouver le bouton **Configurer**. Pour vous déconnecter, utilisez sing-box.

[Start sing-box](https://github.com/SagerNet/sing-box-for-apple/blob/main/IntentsExtension/ServiceIntents.swift) est prévu pour iOS 16 et les versions ultérieures. Les actions disponibles dépendent des versions de l’app et d’iOS. Si vous ne voyez pas cette action et que vous utilisez iOS 16.4 ou une version ultérieure, essayez l’action Apple [Définir le VPN](https://support.apple.com/en-us/101583). Choisissez **Se connecter** et la configuration VPN **sing-box**. Si elle ne figure pas dans la liste, connectez-vous dans sing-box. Le lien d’importation sert uniquement à ajouter un profil.

Pour changer de pays, ajoutez le nouveau profil et sélectionnez-le dans sing-box. Si le raccourci indique un profil, sélectionnez aussi le nouveau profil dans le raccourci.

## Comment interpréter le résultat

Le bouton **Vérifier le VPN** demande à Cloudflare quel pays correspond à votre adresse IP. Comparez-le avec votre pays. Si vous relancez la vérification sans fermer la page, celle-ci compare aussi les deux adresses. Le résultat n’est qu’un indice. Un VPN peut utiliser un serveur dans votre pays et un proxy peut aussi changer votre adresse. Seuls iOS et sing-box peuvent confirmer que le VPN est activé. Pour en savoir plus, [vérifiez la connexion](https://proxyworkbench.com/vpn-check.fr.html).

Ouvrez la page depuis l’icône, puis activez **Conserver une copie hors ligne** dans la rubrique **Sur l’écran d’accueil**. Attendez le message **Disponible hors ligne**. L’appareil conserve la page, votre choix de profil, le dernier pays détecté, l’heure de la vérification et les données publiques sur le nombre de serveurs. Il n’enregistre pas votre adresse IP. Désactivez l’option pour supprimer la copie. Safari et l’app web peuvent avoir des réglages distincts. Hors ligne, vous ne voyez que les résultats de la dernière vérification.

## Ça ne marche pas ?

- **Même pays ?** Le serveur se trouve peut-être dans votre pays. Vérifiez le profil et le bouton du VPN dans sing-box. Choisissez un autre pays et touchez à nouveau **Vérifier le VPN**.
- **Hors ligne ?** Connectez-vous au Wi-Fi ou activez les données cellulaires, puis touchez **Vérifier le VPN**.
- **La liste date de plus d’un jour ?** Touchez **Actualiser la liste** et mettez le profil à jour dans sing-box.

1. Si l’importation échoue, ouvrez la rubrique **Ça ne marche pas ?** et copiez l’adresse dans un nouveau profil distant dans sing-box. Nommez-le **Proxy Workbench**.
2. Si le raccourci échoue, vérifiez son nom et le profil choisi. Essayez d’activer le VPN dans sing-box.
3. Actualisez la liste des pays et essayez un autre profil. Voir [VPN sur iPhone sans ordinateur](iphone-without-computer.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
