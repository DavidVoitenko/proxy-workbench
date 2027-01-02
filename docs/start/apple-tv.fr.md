---
layout: guide
lang: fr
title: "Apple TV avec un VPN"
description: "Configurez un VPN sur Apple TV (tvOS 17 ou plus récent) avec une application gratuite de l’App Store pour votre propre serveur, ou utilisez la passerelle domestique Linux sans rien installer."
entrance: open
order: 20.8
---

# Apple TV avec un VPN

[English](apple-tv.md)

Notre propre application ne fonctionne pas sur Apple TV. Vous avez deux options principales : installer une application VPN tierce gratuite sur Apple TV (tvOS 17 ou plus récent) pour y ajouter votre propre serveur ou notre liste ouverte, ou lancer notre [passerelle domestique](home-gateway.fr.md) sur un ordinateur Linux câblé sans rien installer sur Apple TV.

## 1. Application gratuite de l’App Store sur Apple TV (tvOS 17 ou plus récent)

### Le même profil sing-box que sur votre iPhone ou iPad

1. Installez [sing-box](https://apps.apple.com/app/sing-box-mt/id6785326793) depuis l’App Store sur les deux appareils. Il faut tvOS 17 ou plus récent, iOS ou iPadOS 15 ou plus récent, et la même version de l’application sur les deux appareils. La disponibilité dépend de votre App Store.
2. Sur le téléphone ou la tablette, [ajoutez le profil à changement automatique](iphone-auto-switch.fr.md). Vous pouvez scanner le code dans **Téléphone et autres appareils → iPhone et Apple TV** sur l’ordinateur. Enregistrez le profil et vérifiez la mise à jour automatique (Auto Update).
3. Connectez les deux appareils au même réseau domestique. Pour le transfert, sing-box vous demande de désactiver le VPN sur les deux appareils. Pendant ce temps, le trafic peut passer directement. Reportez le transfert si vous avez besoin d’une protection continue. Laissez sing-box ouvert sur le téléphone ou la tablette (écran déverrouillé).
4. Dans sing-box sur Apple TV, choisissez New Profile → Import from iPhone or iPad → Select Device. Sélectionnez votre appareil, confirmez la demande dessus, puis choisissez le profil sur le téléviseur. Si l’appareil n’apparaît pas, vérifiez l’accès au réseau local pour sing-box et assurez-vous de ne pas être sur un réseau invité.
5. Sélectionnez le profil importé sur Apple TV, démarrez le VPN, acceptez la demande tvOS et ouvrez l’application voulue. Si vous aviez mis le VPN en pause sur le téléphone ou la tablette, réactivez-le. Le téléviseur peut désormais se connecter sans téléphone ni ordinateur. Pour vous déconnecter, désactivez le VPN dans sing-box sur le téléviseur.

[Page officielle de sing-box](https://sing-box.sagernet.org/en/docs/clients/apple/) · [Importation sur tvOS](https://sing-box.sagernet.org/en/docs/clients/apple/features/) · [Écran de choix d’appareil](https://github.com/SagerNet/sing-box-for-apple/blob/dev/ApplicationLibrary/Views/Profile/ImportProfileView.swift)

### Autres applications gratuites

Depuis [tvOS 17](https://developer.apple.com/documentation/tvos-release-notes/tvos-17-release-notes), Apple TV HD et Apple TV 4K prennent en charge les applications VPN natives. Vous pouvez aussi essayer ces applications gratuites. Leur disponibilité dépend de votre App Store.

- **Karing** ([App Store](https://apps.apple.com/app/id6472431552), développeur Supernova Nebula LLC, tvOS 17.0 ou plus récent).
- **Happ - Proxy Utility for TV** ([App Store](https://apps.apple.com/app/id6748297274), développeur Flyfrog LLC, tvOS 17.6 ou plus récent).

Étapes :

1. Ouvrez l’App Store sur Apple TV et installez **Karing** ou **Happ - Proxy Utility for TV**. Vérifiez le nom du développeur pour éviter une copie.
2. Préparez un lien pour [votre propre serveur](i-have-a-key.fr.md), ou copiez le lien d’une liste par pays depuis la [page des serveurs](https://proxyworkbench.com/servers.fr.html).
3. Suivez l’écran d’importation de l’application (depuis un téléphone ou une adresse web) pour ajouter votre lien sur Apple TV.
4. Démarrez la connexion et acceptez la demande VPN de tvOS.

Les serveurs gratuits de la liste ouverte appartiennent à des inconnus qui voient quels sites sont ouverts : ne vous connectez pas à des comptes sensibles ou à votre banque via ces serveurs ([Est-ce sûr ?](is-it-safe.fr.md)).

## 2. Passerelle domestique sur Linux (sans application sur Apple TV)

Fonctionne sur n’importe quel modèle d’Apple TV, même ancien, sans modifier votre routeur. Il vous faut un ordinateur Linux toujours allumé, relié au routeur par câble Ethernet et équipé de Docker. Vérifiez d’abord [si cela vous convient](home-gateway.fr.md#est-ce-fait-pour-moi-).

1. Lancez le conteneur et exécutez la commande `steps` indiquée dans [VPN pour toute la maison](home-gateway.fr.md#installation).
2. Sur Apple TV, ouvrez **Réglages → Réseau** et sélectionnez votre connexion **Wi-Fi** ou **Ethernet**.
3. Ouvrez **Configurer l’IP**, choisissez **Manuel**, puis saisissez l’adresse IP de l’appareil, le masque de sous-réseau et le routeur (adresse du conteneur) affichés par `steps`.
4. Ouvrez **Configurer le DNS**, choisissez **Manuel**, et saisissez l’adresse du conteneur.
5. Désactivez IPv6 dans les réglages de votre routeur pour que le trafic ne contourne pas la passerelle IPv4 uniquement ([vérifier IPv6](home-gateway.fr.md#vérifier-lipv6)).

Pour remettre l’Apple TV sur le réseau normal, repassez **Configurer l’IP** et **Configurer le DNS** sur **Automatique**.

## Autres méthodes

- **Recopie vidéo AirPlay de tout l’écran :** activez le VPN sur un Mac, un iPhone ou un iPad et recopiez tout l’écran sur l’Apple TV ([AirPlay d’Apple](https://support.apple.com/en-us/102661)). Le bouton AirPlay à l’intérieur d’un lecteur vidéo contourne le VPN, car l’Apple TV charge la vidéo elle-même.
- **Câble HDMI ou routeur :** reliez un ordinateur en HDMI, ou configurez un [routeur avec votre propre serveur](tv-console-router.fr.md#pour-les-utilisateurs-avertis--un-routeur).

Les modèles grand public d’Apple TV n’ont pas de menu proxy manuel dans les réglages Wi-Fi ; les proxys manuels sur tvOS nécessitent des profils de configuration MDM.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
