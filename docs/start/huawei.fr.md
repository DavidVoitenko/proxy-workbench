---
layout: guide
lang: fr
title: "VPN sur un téléphone ou une tablette Huawei"
description: "Vérifiez si votre appareil Huawei fonctionne sous EMUI/HarmonyOS 2 à 4 ou HarmonyOS NEXT (5+) pour installer Workbench VPN ou utiliser un proxy."
entrance: open
order: 2.3
---

# VPN sur un téléphone ou une tablette Huawei

[English](huawei.md)

Vous voulez Workbench VPN sur un appareil Huawei, mais vous ne savez pas si le fichier `.apk` s’installera ou s’il faut utiliser un proxy depuis un ordinateur.

## Vérifier la compatibilité Android

Regardez Paramètres → À propos du téléphone (voir l’[assistance Huawei](https://consumer.huawei.com/en/support/) et [Huawei Developers](https://developer.huawei.com/consumer/en/)) :

| Version du système | Peut lancer Workbench VPN ? | Que faire |
| --- | --- | --- |
| EMUI 10 à 14 | Si l’appareil prend en charge Android 10 ou plus récent | Installer Workbench VPN directement ci-dessous |
| HarmonyOS 2 à 4 avec prise en charge des applications Android | Si l’appareil prend en charge Android 10 ou plus récent | Installer Workbench VPN directement ci-dessous |
| EMUI 9 ou plus ancien (Android 9 ou plus ancien) | Non | Utiliser un proxy Wi-Fi depuis un [ordinateur](tv-console-router.fr.md) ou [un autre téléphone](share-from-phone.fr.md) |
| HarmonyOS NEXT / HarmonyOS 5+ | Non | N’exécute pas les fichiers Android `.apk` : utilisez un proxy depuis un [ordinateur](tv-console-router.fr.md), [un autre téléphone](share-from-phone.fr.md) ou un [routeur](home-router.fr.md) |

## Installer sur EMUI 10+ ou HarmonyOS 2 à 4 (Android)

1. Ouvrez la [page de téléchargement](https://proxyworkbench.com/download.fr.html#android) et téléchargez le fichier `.apk` `ARM64`.
2. Ouvrez Paramètres → Sécurité (ou Sécurité et confidentialité) → Plus de paramètres → Installation d’applications provenant de sources externes, puis autorisez votre navigateur.
3. Ouvrez le fichier `.apk` téléchargé. Si HarmonyOS App Guard avertit que l’application ne vient pas d’AppGallery, ne continuez que si vous l’avez téléchargée depuis notre page officielle et vérifié le SHA-256.
4. Ouvrez Workbench VPN, touchez **Commencer**, puis **Se connecter**, et acceptez la demande VPN.
5. Désactivez l’autorisation des sources externes de l’étape 2. Si besoin, ouvrez Paramètres → Batterie → Lancement d’applications, trouvez Workbench VPN, désactivez Gérer automatiquement et laissez Exécution en arrière-plan activé pour que le téléphone ne ferme pas le VPN.

Les serveurs gratuits appartiennent à des inconnus qui peuvent voir quels sites vous visitez. Évitez la banque et les mots de passe sur ces serveurs ([Est-ce sûr ?](is-it-safe.fr.md)).

## Si ça n’a pas marché

- Le fichier ne s’ouvre pas ou indique qu’il est incompatible. Votre appareil utilise peut-être HarmonyOS NEXT (5+) ou EMUI 9 ou plus ancien. Utilisez un proxy Wi-Fi depuis un [ordinateur](tv-console-router.fr.md) ou un [téléphone Android](share-from-phone.fr.md), ou un [routeur avec votre propre serveur](home-router.fr.md).
- Le système signale un logiciel malveillant ou un virus. Arrêtez immédiatement et ne contournez pas l’avertissement : vérifiez le SHA-256 du fichier sur la page de téléchargement.
- Le VPN se coupe quand l’écran s’éteint. Vérifiez le réglage de batterie Lancement d’applications de l’étape 5.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
