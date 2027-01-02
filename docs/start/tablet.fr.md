---
layout: guide
lang: fr
title: "VPN pour tablette : Android et iPad"
description: "Installez Workbench VPN sur une tablette Android (Android 8 ou plus récent) ou utilisez une application gratuite de l’App Store avec notre liste ouverte sur iPad."
entrance: open
order: 3.5
---

# VPN pour tablette : Android et iPad

[English](tablet.md)

Oui, cela fonctionne sur tablette. Une tablette Android (Android 8 ou plus récent) utilise directement notre application gratuite **Workbench VPN**. Un iPad (iPadOS 15 ou plus récent) se connecte via une application gratuite de l’App Store avec notre liste publique de serveurs, ou via un ordinateur ou un téléphone Android.

**Le bouton qu’il vous faut : Se connecter**

## Sur une tablette Android

Il vous faut Android 8 ou plus récent et aucun compte.

1. Sur la tablette, ouvrez la [page de téléchargement](https://proxyworkbench.com/download.fr.html#android) et touchez le fichier Android (`.apk`). Choisissez d’abord `ARM64` ; si la tablette le refuse, utilisez `ARMv7` (ou `x86-64` sur un Chromebook ou un émulateur).
2. Ouvrez le fichier téléchargé. Autorisez votre navigateur à installer des applications quand on vous le demande, puis touchez **Installer**.
3. Ouvrez **Workbench VPN**, touchez **Commencer**, puis **Se connecter**.
4. Choisissez **Compris, se connecter** pour inclure des serveurs gratuits d’inconnus, ou **Sans serveurs gérés par des inconnus** pour les éviter.
5. Confirmez la demande d’autorisation VPN d’Android ([Google](https://support.google.com/android/answer/9089766)).
6. Attendez le message **Connecté**, puis désactivez l’autorisation d’installation d’applications inconnues pour votre navigateur dans les paramètres Android.

Pour les erreurs d’installation sur Android (y compris le **Bloqueur automatique** Samsung), l’installation par USB et les options supplémentaires, voyez [Ouvrir les sites bloqués sur un téléphone Android](phone-android.fr.md#does-not-install).

## Sur un iPad

Notre propre application n’est pas dans l’App Store. À la place, installez une application tierce gratuite (développée en dehors de ce projet) et ajoutez notre liste ouverte de serveurs, vérifiée toutes les 3 heures :

1. Installez **Hiddify Proxy & VPN** depuis l’[App Store](https://apps.apple.com/app/id6596777532) (développeur Holistic Resilience, iPadOS 15.5 ou plus récent). Si elle n’est pas disponible dans votre région, installez **Karing** depuis l’[App Store](https://apps.apple.com/app/id6472431552) (développeur Supernova Nebula LLC, iPadOS 15.0 ou plus récent).
2. Ouvrez la [page des serveurs](https://proxyworkbench.com/servers.fr.html) sur l’iPad et faites défiler jusqu’à **Pays**.
3. Dans Hiddify, touchez **Hiddify** sur la ligne d’un autre pays que le vôtre, confirmez **Ajouter un profil ?** → **OK**, puis appuyez sur **Appuyez pour vous connecter**. Dans Karing, touchez **Copier le lien** et importez-le comme expliqué dans [le guide iPhone et iPad](iphone-without-computer.fr.md#si-hiddify-nest-pas-dans-votre-app-store).
4. Autorisez la configuration VPN quand iPadOS le demande ([Apple](https://support.apple.com/en-gb/guide/platform-support/sup7e57396ba/web)) et attendez **Connecté**.

Vous pouvez aussi connecter un iPad [via un ordinateur](phone-iphone.fr.md) ou [depuis un téléphone Android](android-hotspot-vpn.fr.md).

## À savoir

- Les serveurs gratuits appartiennent à des inconnus, et leurs propriétaires voient quels sites vous ouvrez. Ils conviennent aux sites web et à la vidéo, pas aux mots de passe, à la banque ni aux documents. Voyez [Est-ce sûr ?](is-it-safe.fr.md).
- Pour transférer vos propres serveurs entre appareils Android, utilisez **Plus → Transférer sur un autre téléphone** (fonctionne aussi sur tablette).
- Les serveurs gratuits vont et viennent. Pour une connexion stable tous les jours, ajoutez [votre propre serveur](i-have-a-key.fr.md) ou [votre propre proxy](own-proxy.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
