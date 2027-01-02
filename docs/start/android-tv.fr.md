---
layout: guide
lang: fr
title: "Android TV, Google TV, boîtiers TV, Apple TV, Samsung et LG"
description: "Installez l’application sur Android TV, Google TV ou Fire TV et découvrez les solutions pour Apple TV, Samsung et LG."
entrance: open
order: 20
---

# Android TV, Google TV, boîtiers TV, Apple TV, Samsung et LG

[English](android-tv.md)

Sur Android TV, Google TV, les boîtiers TV et Fire TV (si l’installation de fichiers APK y est possible), l’application s’installe directement sur le téléviseur. Pour les téléviseurs sans Android et Apple TV, utilisez un routeur, la recopie de l’écran entier, un câble HDMI ou un réglage de proxy s’il existe.

Vous ne savez pas quel système utilise votre téléviseur ? [Quelle méthode convient à ma télé](tv-brands.fr.md). Pour une clé Fire TV Stick, consultez [Fire TV](fire-tv.fr.md) (il faut Fire OS 7 ou plus récent). Pour Tizen et webOS, consultez [Samsung et LG](tv-samsung-lg.fr.md).

**Le bouton qu’il vous faut : Se connecter**

## Sur Android TV, Google TV, un boîtier ou Fire TV

Il vous faut Android 8 ou une version ultérieure ([ce qui change sur Android 8 et 9](../phone/old-android.md)). Prenez `android-arm64.apk`. Si le téléviseur le refuse, prenez `android-armv7.apk`. Consultez [quel fichier choisir](../phone/personal-vpn-android.md#which-file-to-take).

### Transférer l’APK sur le téléviseur

- **Depuis un ordinateur sur votre réseau domestique.** Connectez les deux appareils au même réseau domestique de confiance. Activez le débogage réseau (ou le débogage sans fil sur les Android TV et Google TV récents, ou le débogage ADB sur Fire TV avec Fire OS 7 ou une version ultérieure) dans les options pour les développeurs du téléviseur. Ouvrez Proxy Workbench sur l’ordinateur et allez dans **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur → Télé et console → Android TV, Google TV ou Fire TV → Rechercher un téléviseur**. La recherche et le transfert se font directement vers les appareils locaux, hors du VPN. Le débogage sans fil avec code d’association utilise les outils Android Platform Tools (`adb`) installés sur l’ordinateur. Vérifiez l’adresse du téléviseur, cliquez sur **Installer sur le téléviseur** et autorisez le débogage sur le téléviseur (choisissez une seule fois et laissez « Toujours autoriser » décoché). L’ordinateur vérifie la somme SHA-256 et la signature de l’APK avant de l’envoyer. Une fois l’installation terminée, désactivez le débogage et retirez cet ordinateur de la liste des appareils associés sur le téléviseur.
- **Avec un navigateur ou Downloader sur le téléviseur.** Ouvrez un navigateur ou l’application Downloader sur le téléviseur, allez sur la [page de téléchargement](https://proxyworkbench.com/download.fr.html) et téléchargez l’APK Android.
- **Avec une clé USB.** Téléchargez l’APK sur un ordinateur, copiez-le sur une clé USB, branchez-la au téléviseur et ouvrez le fichier avec un gestionnaire de fichiers.
- **Depuis un téléphone Android avec le partage par Wi-Fi.** Sur le téléphone, ouvrez **Workbench VPN**, puis **Plus → Partager l’application → GitHub ne s’ouvre pas ? → Partager par Wi-Fi**. Dans le navigateur du téléviseur ou Downloader, connecté au même Wi-Fi, ouvrez l’adresse affichée sur le téléphone, saisissez le numéro du code et téléchargez l’APK, même sans internet.

### Autoriser l’installation et se connecter avec la télécommande

Les intitulés des menus varient légèrement selon la version du système.

- Sur Android TV et Google TV, ouvrez Paramètres → Système → À propos (sur les anciennes versions d’Android TV : Paramètres → Préférences de l’appareil → À propos), sélectionnez Numéro de build Android TV OS (ou Numéro de build), puis appuyez sept fois sur OK pour afficher les options pour les développeurs. Ouvrez ensuite Paramètres → Applications → Sécurité et restrictions (ou Accès spécial aux applications → Installer des applis inconnues) et autorisez le navigateur, Downloader ou le gestionnaire de fichiers.
- Sur Fire TV, ouvrez Paramètres → Ma Fire TV (ou Appareil et logiciel) → À propos, appuyez sept fois sur Select sur le nom de l’appareil pour afficher les options pour les développeurs, appuyez sur Retour, ouvrez Options pour les développeurs et activez Installer des applis inconnues (ou Applications de sources inconnues) pour Downloader ou le navigateur.

1. Installez l’APK et ouvrez **Workbench VPN** depuis la liste des applications du téléviseur.
2. Un contour clair indique l’élément sélectionné. Le grand bouton **Se connecter** est sélectionné au départ : appuyez sur **OK**.
3. Avec les flèches, choisissez **Compris, se connecter** ou **Sans serveurs gérés par des inconnus**, puis confirmez la demande d’autorisation VPN d’Android. La touche Retour revient à l’écran précédent. Depuis la dernière ligne, appuyez vers le bas pour accéder aux onglets du bas.
4. Après l’installation, désactivez l’autorisation d’installer des applications inconnues pour le navigateur ou Downloader.
5. Pour que le VPN démarre avec le téléviseur après un redémarrage, ouvrez **Plus → Activer automatiquement**, puis activez VPN permanent dans les paramètres Android.

Avec la télécommande :

- Petits boutons dans une ligne, comme l’étoile et les trois points d’un serveur : appuyez sur la flèche droite sur la ligne. La flèche gauche permet de revenir.
- Pages longues, comme **Pays** et **Plus** : la flèche gauche amène directement de n’importe quelle ligne aux onglets du bas.
- Les textes longs défilent avec la flèche bas, même là où il n’y a rien sur lequel appuyer.
- **Liens.** Si le téléviseur n’a pas de navigateur, il affiche l’adresse et un code pour votre téléphone.
- **Votre propre serveur sans rien saisir à la télécommande.** Ouvrez **Plus → Mon serveur ou proxy → Saisir sur un téléphone**. Connectez le téléphone au même Wi-Fi, scannez le code, collez le lien ou la ligne, puis appuyez sur **Envoyer au téléviseur**. Le téléviseur affiche ce qu’il a reçu et demande votre confirmation avant d’enregistrer. Le texte passe par le Wi-Fi sans chiffrement : faites-le uniquement sur votre réseau domestique. La page sur le téléphone reste active tant que le code est à l’écran, pendant 15 minutes au maximum.

Quand l’application fonctionne directement sur le téléviseur, la boutique, les vidéos, les téléchargements et les applications passent par le VPN. Les applications désactivées dans **Plus → Applications utilisant le VPN** passent directement. Les jeux en ligne en UDP fonctionnent si le serveur choisi accepte l’UDP.

Si vous ne voulez pas installer l’application, Android TV et Google TV proposent aussi un proxy manuel dans Paramètres → Réseau et Internet → votre réseau Wi-Fi → Paramètres du proxy → Manuel. Partagez la connexion depuis un téléphone ou un ordinateur comme indiqué dans [Télé, console ou routeur](tv-console-router.fr.md), même si l’installation directe de l’application est préférable.

## Téléviseurs sans Android : Samsung, LG et autres

La plupart des téléviseurs Samsung (Tizen) et LG (webOS) grand public n’ont pas de réglage de proxy dans leur menu réseau : seules l’adresse IP et le DNS sont disponibles. Un proxy manuel n’existe que sur certains anciens modèles ou modèles professionnels.

- **Apple TV (tvOS).** Les modèles Apple TV grand public n’ont pas de menu de proxy manuel dans les réglages Wi-Fi ou Réseau (sur tvOS, les proxys se configurent uniquement avec des profils de configuration MDM ou Apple Configurator). Utilisez une application VPN gratuite de l’App Store (tvOS 17 ou plus récent), la passerelle domestique, un routeur, la recopie de l’écran entier avec AirPlay ou un câble HDMI. Consultez [Apple TV avec un VPN](apple-tv.fr.md).
- **Si le téléviseur propose un réglage de proxy.** Partagez le VPN depuis un téléphone Android (**Plus → Partager le VPN**) ou un ordinateur (**Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur → Télé et console**). Saisissez l’adresse et le port dans le menu proxy du téléviseur, laissez vides le nom d’utilisateur et le mot de passe, puis touchez **Oui** sur Android ou cliquez sur **Oui, autoriser** sur l’ordinateur. Avec le proxy, la boutique, les vidéos et les téléchargements passent par le VPN (TCP uniquement) ; les jeux en ligne en UDP et les applications qui ignorent le proxy du téléviseur le contournent. Quand le partage s’arrête, désactivez le proxy sur le téléviseur pour rétablir internet.
- **Câble HDMI ou recopie de l’écran entier.** Reliez au téléviseur un ordinateur qui exécute Proxy Workbench avec un câble HDMI et lancez la vidéo sur l’ordinateur. Le bouton de diffusion ou AirPlay dans un lecteur vidéo ne convient pas, car le téléviseur charge lui-même la vidéo en dehors du VPN. Recopiez plutôt tout l’écran (certains services payants interdisent la recopie).
- **Passerelle domestique sur Linux.** Si vous avez un ordinateur Linux toujours allumé, relié au routeur par câble Ethernet et équipé de Docker, vous pouvez lancer [VPN pour toute la maison](home-gateway.fr.md) et saisir uniquement l’adresse IP, la passerelle et le DNS sur un téléviseur Samsung, LG ou Apple TV sans toucher au routeur.
- **Routeur.** Un routeur avec WireGuard ou OpenClash et [votre propre serveur](i-have-a-key.fr.md) fonctionne même si l’ordinateur est éteint. Consultez [Télé, console ou routeur](tv-console-router.fr.md).

## Si ça n’a pas marché

- **L’APK ne s’installe pas.** Essayez `android-armv7.apk` et vérifiez que l’appareil utilise Android 8 ou une version ultérieure.
- **Le boîtier n’affiche pas la demande d’autorisation VPN d’Android.** Certains boîtiers TV suppriment cette fenêtre et l’application vous le signale. Utilisez plutôt un câble HDMI ou un routeur.
- **Le téléviseur Samsung, LG ou Apple TV n’a pas de menu de proxy.** C’est normal sur les modèles grand public sous Tizen, webOS et tvOS. Utilisez un routeur, la recopie de l’écran entier ou un câble HDMI.
- **Le téléviseur n’a plus internet après l’arrêt du partage.** Désactivez le proxy manuel dans les paramètres réseau du téléviseur.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
