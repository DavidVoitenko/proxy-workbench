---
layout: guide
lang: fr
title: "Télé, console ou routeur"
description: "Utilisez le VPN sur un téléviseur, une PlayStation, une Switch, une Xbox ou dans toute la maison."
entrance: open
order: 18
---

# Télé, console ou routeur

[English](tv-console-router.md)

Une console ou un téléviseur ne peut pas toujours installer un VPN. Votre ordinateur, votre téléphone Android ou votre routeur peuvent vous aider. Repérez votre appareil.

| Appareil | Solution | L’ordinateur doit-il rester allumé ? |
| --- | --- | --- |
| [PlayStation (PS5, PS4)](playstation.fr.md), [Nintendo Switch et Switch 2](nintendo-switch.fr.md), téléviseur avec réglage de proxy | Une adresse fournie par un téléphone Android ou un ordinateur | Oui (ou un téléphone) |
| [Android TV, Google TV, boîtiers et Fire TV](android-tv.fr.md) | Notre application directement sur le téléviseur | Non |
| [Xbox](xbox.fr.md), [téléviseurs sans Android (Samsung, LG)](android-tv.fr.md#téléviseurs-sans-android-samsung-lg-et-autres) | Un point d’accès Windows, un câble relié à l’ordinateur ou un routeur | Oui, ou un routeur |
| Toute la maison | Un routeur et votre propre serveur | Non |

Guides par appareil : [PlayStation](playstation.fr.md) · [Nintendo Switch](nintendo-switch.fr.md) · [Xbox](xbox.fr.md) · [Android TV, Samsung et LG](android-tv.fr.md).

## PlayStation, Nintendo Switch ou téléviseur avec réglage de proxy

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). Appuyez sur **Se connecter**.
2. Appuyez sur **Téléphone et autres appareils**, puis sur **Télé et console** et **Console ou télé avec réglage de proxy**.
3. Appuyez sur **Afficher l’adresse et le port**.
4. Sur la console, ouvrez les réglages réseau, choisissez votre réseau domestique, activez le serveur proxy et saisissez cette adresse et ce port. Laissez le nom et le mot de passe vides.
5. Lancez le test de connexion internet sur la console. L’ordinateur vous demande si l’appareil est à vous : appuyez sur **Oui, autoriser**.
6. Relancez le test sur la console.

La boutique, les vidéos et les téléchargements passent alors par l’ordinateur. Les jeux en ligne le contournent le plus souvent : pour les faire passer par le VPN, il faut un routeur. Quand l’ordinateur est éteint, désactivez aussi le proxy sur la console, sinon elle n’a plus internet.

## Depuis un téléphone Android

Sur un téléviseur Android ou un boîtier TV, installez Workbench VPN directement sur le téléviseur. Pour une PlayStation, une Switch, un autre téléviseur ou une tablette connectés au même Wi-Fi ou au point d’accès du téléphone, celui-ci peut partager son VPN :

1. Connectez Workbench VPN sur le téléphone à un serveur. Le mode de contournement direct ne permet pas ce partage.
2. Ouvrez **Partager le VPN avec un téléviseur** et activez le partage. La page affiche une adresse locale et un port.
3. Sur le téléviseur, la console ou la tablette, ouvrez les réglages réseau, connectez-vous au même Wi-Fi ou au même point d’accès, choisissez un proxy manuel et saisissez cette adresse et ce port. Laissez les champs du nom d’utilisateur et du mot de passe vides.
4. Quand l’appareil se connecte, le téléphone vous demande si c’est le vôtre. Touchez **Oui, autoriser**. L’appareil reste autorisé pour cette session seulement.

La boutique, les vidéos et les téléchargements passent par le téléphone. Les jeux en ligne et les applications qui ignorent le proxy de l’appareil passent directement. Le partage s’arrête automatiquement si le VPN ou le Wi-Fi se coupe. Vous pouvez aussi déconnecter un appareil autorisé à tout moment. Ensuite, désactivez le proxy sur le téléviseur ou la console pour qu’il retrouve internet.

## Autre téléviseur ou Xbox

- Reliez l’ordinateur au téléviseur avec un câble HDMI et lancez la vidéo sur l’ordinateur.
- Le bouton de diffusion de la vidéo ne convient pas : le téléviseur charge alors la vidéo lui-même, en contournant le VPN. Dupliquez plutôt tout l’écran.
- Une Xbox n’a pas de réglage de proxy. Seul un routeur peut l’aider.

## Pour les utilisateurs avertis : un routeur

Le routeur a besoin de [votre propre serveur](i-have-a-key.fr.md). Les serveurs gratuits s’arrêtent souvent ; toute la maison serait alors privée d’internet. Sous **Téléphone et autres appareils → Routeur**, l’application crée un fichier pour un routeur compatible avec WireGuard ou OpenClash et indique quoi en faire.

## Si ça n’a pas marché

- **L’ordinateur ne vous demande rien.** La console doit être sur le même réseau domestique. Un réseau invité sépare les appareils. Si l’ordinateur demande l’autorisation des connexions entrantes, acceptez.
- **Ça a fonctionné, puis ça s’est arrêté.** Le routeur a attribué une autre adresse à l’ordinateur. La page affiche la nouvelle : saisissez-la sur la console.

Un problème ? Demandez à une IA ou [écrivez au projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
