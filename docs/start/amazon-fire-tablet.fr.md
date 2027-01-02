---
layout: guide
lang: fr
title: "VPN sur une tablette Amazon Fire"
description: "Vérifiez si votre tablette Fire utilise Fire OS 7 ou une version plus récente, puis installez Workbench VPN ou passez par un proxy Wi-Fi."
entrance: open
order: 3.7
---

# VPN sur une tablette Amazon Fire

[English](amazon-fire-tablet.md)

Les tablettes Amazon Fire n’ont pas Google Play, et les premières versions de Fire OS sont trop anciennes pour Workbench VPN (l’application Android).

## Vérifiez votre version de Fire OS

Ouvrez **Paramètres → Options de l’appareil → Mises à jour du système** pour voir votre version de Fire OS (consultez la [liste des modèles de tablettes Amazon](https://developer.amazon.com/docs/device-specs/ft-identify-tablet-devices)) :

- [Fire OS 8](https://developer.amazon.com/docs/fire-tablets/fire-os-8) (basé sur Android 11, API 30) remplit la condition de version Android. Exemples : Fire 7 (12e gén., 2022), Fire HD 8 (12e gén., 2022 et 2024), Fire HD 10 (13e gén., 2023) et Fire Max 11 (13e gén., 2023).
- [Fire OS 7](https://developer.amazon.com/docs/fire-tablets/fire-os-7) (basé sur Android 9) convient aussi.
- Fire OS 6 (basé sur Android 7.1) ou plus ancien : Workbench VPN nécessite Android 8 ou plus récent et ne s’installera pas. Utilisez un proxy Wi-Fi depuis un [téléphone](share-from-phone.fr.md) ou un [ordinateur](tv-console-router.fr.md), ou un [routeur](home-router.fr.md).

## Installer l’application Android sur Fire OS 7+

1. Ouvrez Silk Browser sur la tablette, allez sur la [page de téléchargement](https://proxyworkbench.com/download.fr.html#android) et téléchargez le fichier `.apk` `ARM64`. S’il refuse de s’installer, essayez `ARMv7`.
2. Ouvrez **Paramètres → Sécurité et confidentialité → Applications de sources inconnues** (ou Installer des applis inconnues).
3. Autorisez Silk Browser (ou l’application Fichiers avec laquelle vous ouvrirez le `.apk`) à installer des applications.
4. Ouvrez le `.apk` téléchargé et touchez **Installer**.
5. Revenez au même réglage qu’à l’étape 2 et désactivez de nouveau l’autorisation.
6. Ouvrez Workbench VPN, touchez **Commencer**, puis **Se connecter**, et confirmez la demande VPN.

Les serveurs gratuits appartiennent à des inconnus, qui peuvent voir les sites que vous visitez. Évitez la banque et les mots de passe dessus ([Est-ce sûr ?](is-it-safe.fr.md)).

## Si ça n’a pas marché

- **« Un problème est survenu lors de l’analyse du package. »** (There was a problem parsing the package.) Vérifiez d’abord votre version de Fire OS : sur Fire OS 6 ou plus ancien (Android 7.1 ou plus ancien), l’application ne s’installe pas. Si vous avez Fire OS 7 ou plus récent, essayez de retélécharger le fichier.
- Erreur d’architecture incompatible. Essayez le `.apk` `ARMv7` sur la même page de téléchargement.
- Avertissement sur un développeur inconnu. C’est normal en dehors de l’Amazon Appstore. Si un avertissement mentionne un logiciel malveillant ou un virus, arrêtez et ne désactivez pas les contrôles de sécurité.
- Besoin d’une autre option. Partagez un VPN via un proxy Wi-Fi depuis un [ordinateur](tv-console-router.fr.md) ou un [téléphone Android](share-from-phone.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
