---
layout: guide
lang: fr
title: "Ancien iPhone : quelle application gratuite s’installe sur votre version d’iOS"
description: "Tableau des applications gratuites de l’App Store selon la version d’iOS et marche à suivre sur un iPhone sous iOS 12, 13 ou 14."
entrance: open
order: 14.2
---

# Ancien iPhone : quelle application gratuite s’installe sur votre version d’iOS

[English](iphone-old.md)

Vérifiez votre version d’iOS dans **Réglages → Général → Informations** ([Apple](https://support.apple.com/109065)). Sur iOS 15 et plus récent, les cinq principales applications gratuites de l’App Store s’installent directement. Sur iOS 12 à 14, utilisez [Fair VPN](https://apps.apple.com/app/id1533873488), [OneClick](https://apps.apple.com/app/id1545555197), ou connectez-vous via un ordinateur sur votre Wi-Fi domestique sans application sur l’iPhone.

| Version iOS | Application gratuite (développeur) | Bon à savoir |
| --- | --- | --- |
| iOS 15.5 ou plus récent | [Hiddify Proxy & VPN](https://apps.apple.com/app/id6596777532) (Holistic Resilience) et toutes les applications iOS 15.0 | La [page des serveurs](https://proxyworkbench.com/servers.fr.html) propose un bouton **Hiddify** en un geste |
| iOS 15.0 ou plus récent | [Karing](https://apps.apple.com/app/id6472431552) (SUPERNOVA NEBULA LLC), [Happ - Proxy Utility](https://apps.apple.com/app/id6504287215) (Flyfrog LLC), [Streisand](https://apps.apple.com/app/id6450534064) (ARCADIA ODYSSEY INC.), [V2Box - V2ray Client](https://apps.apple.com/app/id6446814690) (techlaim) | Collez le lien d’abonnement depuis la [page des serveurs](https://proxyworkbench.com/servers.fr.html) ; voir le [tableau des cinq applications](iphone-apps.fr.md) |
| iOS 14.0 à 14.8 | [OneClick](https://apps.apple.com/app/id1545555197) (WE MUM PTY LTD), [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | OneClick prend en charge Shadowsocks, Trojan et VMess ; notre [profil DNS chiffré](iphone-dns-proxy.fr.md) fonctionne aussi ([Apple](https://support.apple.com/102400)) |
| iOS 13.0 à 13.7 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.), [1.1.1.1](https://apps.apple.com/app/id1423538627) (Cloudflare Inc.) | 1.1.1.1 propose du DNS chiffré et WARP, mais les réseaux très restrictifs peuvent le bloquer |
| iOS 12.0 à 12.5 | [Fair VPN](https://apps.apple.com/app/id1533873488) (UltraReach Internet Corp.) | Prend en charge VLESS, VMess, Trojan et Shadowsocks |

Les versions minimales d’iOS et la gratuité ont été vérifiées via l’App Store (`itunes.apple.com/lookup`).

## Que faire sur iOS 12 à 14

1. Installez [Fair VPN](https://apps.apple.com/app/id1533873488) (iOS 12+) ou [OneClick](https://apps.apple.com/app/id1545555197) (iOS 14+). La disponibilité des applications dépend du pays de votre compte Apple.
2. Ouvrez la [page des serveurs](https://proxyworkbench.com/servers.fr.html) et copiez le lien de n’importe quel pays sauf le vôtre, ou collez votre propre clé de serveur. Les anciennes applications peuvent ignorer les protocoles récents (comme REALITY ou Hysteria2) : préférez les entrées simples VLESS, VMess, Trojan ou Shadowsocks, ou votre propre serveur.
3. Si aucune application ne s’installe sur l’iPhone, utilisez **Sans application, par ce Wi‑Fi** depuis un ordinateur ([guide](phone-iphone.fr.md#2-sans-application-sur-ce-wi-fi)) ou une [passerelle domestique](home-gateway.fr.md) Linux. Les deux fonctionnent sur n’importe quelle version d’iOS avec le Wi-Fi.

Ces applications sont créées par des tiers et ce projet ne les contrôle pas. Vérifiez le nom du développeur dans l’App Store pour ne pas installer une imitation payante.

Des inconnus gèrent les serveurs gratuits et voient les sites que vous consultez. Ne saisissez pas de mots de passe et n’ouvrez pas votre banque via ces serveurs.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
