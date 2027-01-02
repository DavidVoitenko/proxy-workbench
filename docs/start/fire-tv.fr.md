---
layout: guide
lang: fr
title: "Fire TV Stick : installer notre application VPN"
description: "Installez Workbench VPN sur un Fire TV avec Fire OS 7 ou plus récent, utilisez-le avec la télécommande et supprimez-le."
entrance: open
order: 20.6
---

# Fire TV Stick : installer notre application VPN

[English](fire-tv.md)

**Le bouton qu’il vous faut : Se connecter**

## Est-ce compatible avec mon Fire TV

Ouvrez Paramètres → Ma Fire TV (ou Appareil et logiciels) → À propos et vérifiez la version du système.

- **Fire OS 7 ou plus récent :** l’application peut être installée. D’après [la liste d’Amazon](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html), cela inclut les Fire TV Stick 4K (2023), 4K Max (2023) et 4K Plus (2025). La Stick de 3e génération, la Stick Lite et la première 4K Max sont aussi compatibles.
- **Fire OS 6 ou plus ancien :** elle ne s’installera pas, car notre application demande Android 8 et [Fire OS 6 repose sur Android 7.1](https://developer.amazon.com/docs/fire-tv/fire-os-overview.html).
- **Vega OS :** notre fichier Android ne s’y installe pas. C’est le cas par exemple des 4K Select et des clés de 2026, consultez [la liste](https://developer.amazon.com/docs/device-specs/device-specifications-fire-tv-streaming-media-player.html).

Si votre modèle n’est pas compatible, utilisez un câble HDMI depuis un ordinateur ou un [routeur avec votre propre serveur](tv-console-router.fr.md#pour-les-utilisateurs-avertis--un-routeur).

## Installer notre application Android

1. Ouvrez Paramètres → Ma Fire TV → À propos, sélectionnez le nom de l’appareil et appuyez 7 fois sur le bouton central. Options pour développeurs apparaît.
2. Dans l’Amazon Appstore, installez une application capable de télécharger des fichiers par adresse, comme Downloader.
3. Dans Options pour développeurs, [autorisez les applications de sources inconnues](https://developer.amazon.com/docs/fire-tv/connecting-adb-to-device.html) (ou Installer des applis inconnues) pour cette application.
4. Ouvrez-y la [page de téléchargement](https://proxyworkbench.com/download.fr.html) et téléchargez le fichier `android-armv7.apk` ([quel fichier](../phone/personal-vpn-android.md#which-file-to-take)). Si le Fire TV le refuse, essayez `android-arm64.apk`.
5. Installez-le, ouvrez **Workbench VPN**, puis désactivez de nouveau l’autorisation de l’étape 3.
6. Appuyez sur **Se connecter**, choisissez **Compris, se connecter** (avec des serveurs d’inconnus) ou **Sans serveurs gérés par des inconnus**, et acceptez la demande VPN.

Ne saisissez pas de mots de passe et n’ouvrez pas votre banque via des serveurs gérés par des inconnus.

## La télécommande dans notre application Android

- Les flèches déplacent le contour lumineux, le bouton central valide, Retour revient à la page précédente.
- Appuyez vers le bas sous la dernière ligne pour atteindre **Accueil**, **Pays** et **Plus**.
- Une télé n’a pas d’appareil photo : il n’est donc pas possible d’y scanner le code QR de votre propre serveur.
- Si l’application indique qu’Android n’a affiché aucune fenêtre d’autorisation, le VPN ne peut pas démarrer. Désactivez tout autre VPN réglé comme permanent ; si cela ne suffit pas, utilisez le câble ou le routeur.

## Supprimer l’application

Appuyez sur **Se déconnecter**, puis sur le Fire TV ouvrez Paramètres → Applications → Gérer les applications installées → Workbench VPN → [Désinstaller](https://www.amazon.com/gp/help/customer/display.html?nodeId=G45H7PUWXUSTAY48).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
