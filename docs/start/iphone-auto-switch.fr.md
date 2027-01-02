---
layout: guide
lang: fr
title: "Un VPN sur iPhone qui change de serveur tout seul"
description: "Ajoutez une seule fois un profil à une app gratuite. Elle actualise ensuite la liste et passe automatiquement à un serveur disponible."
entrance: open
order: 14.05
---

# Un VPN sur iPhone qui change de serveur tout seul

[English](iphone-auto-switch.md)

Un serveur gratuit peut cesser de répondre à tout moment. Notre profil propose à l’app jusqu’à 48 serveurs vérifiés. Elle les teste et passe à un serveur qui répond. Le profil se met à jour tout seul.

## Depuis un ordinateur

Ouvrez **Téléphone et autres appareils → iPhone et Apple TV → VPN avec changement automatique de serveur**. Installez l’app gratuite sing-box sur l’iPhone ou l’iPad. Ouvrez-la et, la première fois, touchez **Install Network Extension**. Choisissez ensuite **New Profile → Scan QR Code**. [Scannez le code sur iPhone ou iPad](phone-iphone.fr.md), enregistrez le profil et, si vous le souhaitez, [transférez-le vers l’Apple TV](apple-tv.fr.md). Sur Mac, appuyez sur **Copier le lien** et collez-le dans un profil Remote. L’ordinateur peut rester éteint après la configuration.

## Marche à suivre

Ouvrez la [page du VPN pour iPhone](https://proxyworkbench.com/iphone.fr.html) dans Safari.

1. Touchez **Installer sing-box depuis l’App Store**. Si l’app est déjà installée, passez à l’étape suivante.
2. Gardez **Tous les pays** ou touchez **Choisir un pays**. Touchez **Ajouter à sing-box**, puis **Ouvrir** et confirmez l’importation. Dans sing-box, touchez **Import**, puis **Create**.
3. La première fois, touchez **Install Network Extension** dans sing-box, puis **Autoriser**, et saisissez le code de votre iPhone. Sélectionnez le nouveau profil et touchez ▶︎. Sur la page de configuration, touchez **Vérifier le VPN**.

Vous voulez choisir un pays pour certains sites ou bloquer la publicité ? À l’étape 2, gardez **Tous les pays** et cochez **Profil avec options**. La case est décochée par défaut. La page vérifie la liste sur GitHub. Si le profil est absent, le profil standard reste sélectionné. Décochez la case pour revenir au profil standard.

Vous pouvez aussi choisir Karing, Hiddify ou Clash Mi. Le nom de l’app apparaît sur le bouton. Le profil avec options est disponible pour sing-box et Clash Mi.

## Modifier les réglages sans changer de profil

Dans sing-box 1.14, ouvrez **Groups**. Dans Clash Mi, ouvrez les groupes de proxys. Le profil standard à l’ancienne adresse reste inchangé. Si vous choisissez le profil avec options, l’app vérifie davantage de serveurs et passe par le VPN pour télécharger une liste d’adresses publicitaires depuis GitHub. Si cette liste est indisponible, le premier démarrage peut échouer.

- **Pays**. Le choix initial est **Le plus rapide**. Chaque drapeau correspond à un pays où l’app a le choix entre au moins deux serveurs. Les noms des pays s’affichent désormais dans la langue du profil. Si une mise à jour remplace l’ancien code du pays par **Le plus rapide**, sélectionnez le pays par son nom. Les groupes de sites peuvent revenir à **Comme les autres**.
- **Sites**. Il existe des groupes distincts pour YouTube, Instagram et Facebook, TikTok, X, Telegram, ChatGPT et les autres IA, les films et vidéos, la musique et les jeux. Choisissez un pays ou revenez à **Comme les autres**.
- **Publicité et suivi**. Le réglage initial est **Afficher**. Choisissez **Bloquer** pour empêcher les connexions aux adresses de la liste. Des publicités intégrées aux vidéos peuvent encore apparaître.
- **Banques et boutiques**. Le réglage initial est **Via VPN**. Si vous choisissez **Direct** ici ou dans un groupe de sites, ces sites verront votre adresse IP. Les listes ne couvrent que les noms de domaine connus. Les autres adresses et les apps qui se connectent par adresse IP passent toujours par le VPN.
- **Double protection**. Elle est désactivée par défaut. Ouvrez **Mode** sur le tableau de bord de sing-box ou le groupe **Double protection** dans Clash Mi. Une fois l’option activée, les nouvelles connexions passent par deux serveurs dans des pays différents. Le choix du pays et les exceptions pour l’accès direct sont suspendus, tout comme le blocage des publicités dans sing-box. Les sites ne se chargent que lorsqu’une paire est disponible. Nous cherchons à savoir si les deux serveurs ont le même propriétaire, sans pouvoir confirmer à qui appartient chacun d’eux.

Après un changement de mode, fermez les connexions en cours et rouvrez le site. Pour rétablir les réglages initiaux, désactivez la double protection et choisissez la première option de chaque groupe. Pour arrêter les vérifications supplémentaires et le téléchargement de la liste, revenez au profil standard.

## Activer le VPN automatiquement

Dans sing-box, ouvrez **Settings** → **On Demand Rules** et choisissez **Always On**. L’iPhone réactive alors le VPN à la sortie de veille et après un changement de réseau. Voir [le démarrage automatique du VPN](iphone-auto-vpn.fr.md).

## À savoir

- Si le serveur ne répond plus alors que le VPN est activé, le chargement des sites est suspendu. Seuls les sites pour lesquels vous avez explicitement choisi **Direct** font exception.
- L’imprimante et le téléviseur de votre réseau Wi-Fi restent accessibles.
- Des inconnus gèrent les serveurs et voient les sites que vous ouvrez. Ne saisissez pas de mot de passe et n’accédez pas à votre banque via ces serveurs. Nous ne créons pas ces apps.

## En cas de problème

- **Même pays ?** Le serveur se trouve peut-être dans votre pays. Vérifiez le profil et le bouton du VPN dans sing-box. Choisissez un autre pays et touchez à nouveau **Vérifier le VPN**.
- **Hors ligne ?** Connectez-vous au Wi-Fi ou activez les données cellulaires, puis touchez **Vérifier le VPN**.
- **La liste date de plus d’un jour ?** Touchez **Actualiser la liste** et mettez le profil à jour dans sing-box.
- **Rien ne s’ouvre quand vous touchez le bouton.** Installez d’abord l’app, puis réessayez.
- **La page ne charge pas la liste.** En bas de la page, ouvrez la rubrique **Le bouton ne fonctionne pas ?** et copiez vous-même l’adresse du profil dans l’app.
- **L’app garde les anciens serveurs.** Ouvrez le profil dans sing-box et activez **Auto Update**.

Ces adresses correspondent au profil standard pour tous les pays. Pour un seul pays ou le profil avec options, faites votre choix puis copiez le lien sur la page de configuration.

Pour sing-box, Karing et Hiddify, l’adresse du profil est `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.json`. Pour Clash Mi, c’est `https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/iphone.yaml`.

Voir aussi [VPN sur iPhone sans ordinateur](iphone-without-computer.fr.md) · [apps gratuites pour iPhone](iphone-apps.fr.md).

Pour arrêter, désactivez le VPN dans sing-box. S’il se reconnecte, désactivez la connexion à la demande dans les réglages VPN.

[Ajouter Proxy Workbench à l’écran d’accueil](iphone-home-screen.fr.md) · [Sans application ni App Store](iphone-built-in-vpn.fr.md) · [Telegram](iphone-telegram.fr.md)

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
