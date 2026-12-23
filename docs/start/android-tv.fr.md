---
layout: guide
lang: fr
title: "Android TV, Google TV, boîtiers TV, Samsung et LG"
description: "Installez l’application sur Android TV, Google TV ou Fire TV, ou choisissez une solution pour les téléviseurs sans Android."
entrance: open
order: 18.4
---

# Android TV, Google TV, boîtiers TV, Samsung et LG

[English](android-tv.md)

Sur Android TV, Google TV, les boîtiers TV et Fire TV (si l’installation de fichiers APK y est autorisée), l’application s’installe directement sur le téléviseur. Pour les téléviseurs sans Android, utilisez un réglage de proxy s’il existe, un câble HDMI ou un routeur.

**Le bouton qu’il vous faut : Se connecter**

## Android TV, Google TV, boîtier TV ou Fire TV

Il vous faut Android 10 ou une version ultérieure. Prenez `android-arm64.apk`. Si le téléviseur le refuse, prenez `android-armv7.apk`. Consultez [quel fichier choisir](../phone/personal-vpn-android.md#which-file-to-take).

### Transférer l’APK sur le téléviseur

- **Avec un navigateur ou Downloader sur le téléviseur.** Ouvrez le navigateur ou l’application Downloader, allez sur la [page de téléchargement](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et téléchargez l’APK Android.
- **Avec une clé USB.** Téléchargez l’APK sur un ordinateur, copiez-le sur une clé USB, branchez-la au téléviseur et ouvrez le fichier avec un gestionnaire de fichiers.
- **Depuis un téléphone Android avec le partage par Wi-Fi.** Sur le téléphone, ouvrez **Workbench VPN**, puis **Plus → Partager l’application → Partager par Wi-Fi**. Dans le navigateur du téléviseur ou dans Downloader, connecté au même Wi-Fi, ouvrez l’adresse affichée sur le téléphone, saisissez le code et téléchargez l’APK, même sans internet.

### Autoriser l’installation et se connecter avec la télécommande

Les intitulés des menus varient selon la version du système.

- Sur Android TV et Google TV, ouvrez **Paramètres → Applications → Sécurité et restrictions** (ou **Accès spécial aux applications → Installer des applis inconnues**) et autorisez le navigateur, Downloader ou le gestionnaire de fichiers. Si l’option est masquée, ouvrez **Paramètres → Système → À propos**, appuyez sept fois sur **Version d’Android TV OS**, puis revenez vérifier.
- Sur Fire TV, ouvrez **Paramètres → Ma Fire TV** (ou **Appareil et logiciel**) **→ À propos**, puis appuyez sept fois sur le nom de l’appareil pour afficher les options pour les développeurs. Activez **Installer des applis inconnues** (ou **Applications de sources inconnues**) pour Downloader ou le navigateur.

1. Installez l’APK et ouvrez **Workbench VPN** depuis la liste des applications du téléviseur.
2. Un contour clair indique l’élément sélectionné. Le gros bouton **Se connecter** est sélectionné au départ : appuyez sur **OK**.
3. Avec les flèches, choisissez **Compris, se connecter** ou **Sans serveurs gérés par des inconnus**, puis confirmez la demande d’autorisation VPN d’Android. La touche Retour revient à l’écran précédent. Depuis la dernière ligne, appuyez vers le bas pour accéder aux onglets du bas.
4. Après l’installation, désactivez l’autorisation d’installer des applications inconnues pour le navigateur ou Downloader.
5. Pour démarrer le VPN automatiquement après le redémarrage du téléviseur, ouvrez **Plus → Activer automatiquement**, puis activez **VPN permanent** dans les paramètres Android.

Quand l’application fonctionne directement sur le téléviseur, la boutique, les vidéos, les téléchargements et les applications passent par le VPN. Les applications désactivées dans **Plus → Applications utilisant le VPN** passent directement. Les jeux en ligne en UDP fonctionnent si le serveur choisi accepte l’UDP.

## Téléviseurs sans Android : Samsung, LG et autres

La plupart des téléviseurs Samsung (Tizen) et LG (webOS) destinés au grand public n’ont pas de réglage de proxy dans le menu réseau : seuls l’adresse IP et le DNS sont proposés. Un proxy manuel existe sur certains modèles anciens ou professionnels.

- **Si le téléviseur propose un réglage de proxy.** Partagez le VPN depuis un téléphone Android (**Plus → Partager le VPN avec un téléviseur**) ou un ordinateur (**Téléphone et autres appareils → Télé et console**). Saisissez l’adresse et le port dans le menu de proxy du téléviseur, laissez le nom d’utilisateur et le mot de passe vides, puis appuyez sur **Oui**. Avec le proxy, la boutique, les vidéos et les téléchargements passent par le VPN. Les jeux en ligne en UDP et les applications qui ignorent le proxy du téléviseur le contournent. Quand le partage s’arrête, désactivez le proxy sur le téléviseur pour rétablir internet.
- **Câble HDMI.** Reliez à la télévision un ordinateur qui exécute Proxy Workbench et lancez la vidéo sur l’ordinateur. Le bouton de diffusion du lecteur vidéo ne convient pas, car le téléviseur charge lui-même la vidéo en dehors du VPN. Dupliquez plutôt tout l’écran. Certains services payants l’interdisent.
- **Routeur.** Un routeur avec WireGuard ou OpenClash et [votre propre serveur](i-have-a-key.fr.md) fonctionne même si l’ordinateur est éteint. Consultez le guide [Télé, console ou routeur](tv-console-router.fr.md).

## Si ça n’a pas marché

- **L’APK ne s’installe pas.** Essayez `android-armv7.apk` et vérifiez que l’appareil utilise Android 10 ou une version ultérieure.
- **Le boîtier n’affiche pas la demande d’autorisation VPN d’Android.** Certains boîtiers TV suppriment cette fenêtre et l’application vous le signale. Utilisez plutôt un câble HDMI ou un routeur.
- **Le téléviseur Samsung ou LG n’a pas de menu de proxy.** C’est normal sur les modèles Tizen et webOS grand public. Utilisez un câble HDMI ou un routeur.
- **Le téléviseur n’a plus internet après l’arrêt du partage.** Désactivez le proxy manuel dans les paramètres réseau du téléviseur.

Un problème ? Demandez à une IA ou [écrivez au projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).

