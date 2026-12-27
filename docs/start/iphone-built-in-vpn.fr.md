---
layout: guide
lang: fr
title: "VPN intégré de l’iPhone : ce qu’il peut faire et ce qu’il ne peut pas faire"
description: "Pourquoi les Réglages de l’iPhone acceptent votre propre serveur IKEv2, mais pas VLESS, WireGuard ni les listes de serveurs ouvertes."
entrance: open
order: 14.9
---

# VPN intégré de l’iPhone : ce qu’il peut faire et ce qu’il ne peut pas faire

[English](iphone-built-in-vpn.md)

Vous voulez un VPN sur votre iPhone en utilisant uniquement **Réglages → VPN** intégré par Apple ou un profil `.mobileconfig`, sans installer d’application depuis l’App Store.

- **Ce qu’il peut faire :** se connecter à **votre propre serveur IKEv2** (par exemple strongSwan) ajouté à la main ou via un profil `.mobileconfig`, avec un chiffrement moderne (comme AES-256-GCM et SHA2-256), un identifiant et un mot de passe (EAP), un certificat ou un secret partagé, MOBIKE et des règles À la demande. L’iPhone accepte aussi un profil `.mobileconfig` pour le DNS chiffré (`proxy-workbench unblock share --dns`), même si le DNS seul n’est pas un VPN.
- **Ce qu’il ne peut pas faire :** le client intégré d’Apple ne prend pas en charge `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` ni `WireGuard`. Les listes de serveurs ouvertes ne peuvent pas se connecter via les réglages VPN intégrés. La configuration de votre propre serveur dans Proxy Workbench installe Mihomo et non IKEv2 : l’application ne crée donc pas de profil VPN `.mobileconfig` prêt à l’emploi. De plus, IKEv2 ne masque pas le trafic et se fait facilement bloquer sur les réseaux qui filtrent les protocoles VPN.

1. Si vous avez déjà votre propre serveur IKEv2, ouvrez **Réglages → Général → VPN et gestion de l’appareil → VPN → Ajouter une configuration VPN**, choisissez **IKEv2**, saisissez **Serveur**, **ID distant**, **ID local** ainsi que votre identifiant ou votre certificat, puis activez-le.
2. Si votre serveur IKEv2 vous fournit un fichier `.mobileconfig`, ouvrez-le dans **Safari** (les autres navigateurs ne font qu’enregistrer le fichier), touchez **Autoriser**, puis dans les 8 minutes ouvrez **Réglages → Profil téléchargé → Installer** ([Apple](https://support.apple.com/102400)).
3. Pour utiliser notre liste de serveurs ouverte ou une clé VLESS, Trojan, Shadowsocks ou WireGuard sur iPhone sans ordinateur, installez plutôt une application gratuite depuis l’App Store : voir [Votre iPhone : la solution adaptée](iphone.fr.md) et [Serveurs gratuits sur iPhone](iphone-apps.fr.md).
4. Si vous ne pouvez pas installer d’applications et que vous avez un ordinateur sur le même Wi-Fi, utilisez le proxy Wi-Fi en une ligne ou le profil DNS chiffré : voir [DNS chiffré en un fichier et proxy Wi-Fi en une ligne](iphone-dns-proxy.fr.md).

## Si ça n’a pas marché

- **Le VPN IKEv2 intégré reste sur « Connexion » ou se coupe.** Le réseau bloque peut-être IKEv2 (UDP 500/4500), ou le serveur utilise d’anciens chiffrements abandonnés par les versions récentes d’iOS. Passez à un protocole camouflé dans [Hiddify ou Karing](iphone.fr.md).
- **Le fichier `.mobileconfig` téléchargé a disparu.** Installez-le dans les 8 minutes dans **Réglages → Profil téléchargé**. Supprimez les anciens profils dans **Réglages → Général → VPN et gestion de l’appareil**.
- **Vous ne savez pas quelle option convient à votre iPhone.** Répondez à trois courtes questions dans [Votre iPhone : la solution adaptée](iphone.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
