---
layout: guide
lang: fr
title: "Vérifier la vitesse et l’adresse"
description: "Un bouton indique la vitesse du serveur, comment les sites perçoivent son adresse et si quelque chose passe en dehors du VPN."
entrance: open
order: 13
---

# Vérifier la vitesse et l’adresse

[English](check-connection.md)

Vous êtes connecté et voulez savoir si le serveur est bon ? Un bouton répond à trois questions : est-il rapide, les sites acceptent-ils son adresse et quelque chose passe-t-il en dehors du VPN ?

**Le bouton qu’il vous faut : Vitesse et réputation**

## Vérifier la connexion dans ce navigateur

Ouvrez la [page de vérification du VPN](https://proxyworkbench.com/vpn-check.fr.html). Le bouton **Vérification approfondie** est facultatif. Il vérifie le DNS via bash.ws, WebRTC via Cloudflare STUN et votre adresse visible via Cloudflare. Ces services voient l’adresse utilisée pour le test. Fermez la page pour terminer. Le résultat obtenu dans un navigateur ne permet pas de savoir comment se connecte une autre application.

Sur ordinateur, **D’après l’adresse de sortie** signifie que l’application a vérifié l’adresse vue par les sites. **D’après la liste** et **D’après le nom ou l’adresse du serveur** ne sont que des indications. Regardez l’heure de la vérification. **Pas encore vérifié** signifie qu’aucune mesure n’est enregistrée.

## Sur un ordinateur

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download). Appuyez sur **Se connecter**.
2. Appuyez sur **Vitesse et réputation**. Trois cartes s’affichent l’une après l’autre, généralement en moins d’une demi-minute.
3. Le résultat d’une carte est mauvais ? Appuyez sur **Autre serveur** dans cette carte. L’application passe au suivant et relance la vérification.

<img src="../assets/screenshots/open/speed-check.fr.webp" alt="Trois cartes : vitesse, adresse propre et fuites" width="440">

## Sur un téléphone Android

1. Dans [Workbench VPN](phone-android.fr.md), attendez que **Connecté** s’affiche, puis touchez **Plus** et **Vitesse et adresse**. La carte de trafic sur la page d’accueil ouvre la même page.
2. Touchez **Vérifier**. Cela prend environ une demi-minute et jusqu’à 25 Mo. Sur le réseau mobile, l’application vous demande d’abord votre accord.
3. Le résultat est mauvais ? Touchez **Autre serveur** et choisissez un autre pays ou serveur.

## Ce que signifient les résultats

- **Vitesse.** Le meilleur résultat suffit pour les vidéos 4K, **Bien** pour la HD et **Lent** seulement pour les sites et les messages.
- **Réputation de l’adresse.** L’adresse du serveur figure-t-elle sur des listes noires ? Les sites la prennent-ils pour celle d’un VPN ? C’est souvent le cas avec un serveur gratuit : ChatGPT et les boutiques peuvent alors vous demander de prouver que vous n’êtes pas un robot. Elle figure sur une liste noire ? Choisissez un autre serveur.
- **Fuites.** Les sites peuvent-ils voir votre adresse en dehors du VPN ? **Fuite détectée** : reconnectez-vous. Le problème persiste ? Choisissez un autre serveur.
- **Impossible de vérifier, résultat incertain ou non vérifié.** Cela ne signifie pas que le serveur est en cause : un service n’a pas répondu ou deux services ne sont pas d’accord. Réessayez plus tard.

**À savoir.** Une bonne réputation ne garantit pas que le propriétaire du serveur est honnête : ne saisissez pas de mots de passe et n’accédez pas à votre banque par un serveur gratuit. L’application demande l’avis de services externes sur l’adresse du serveur. La page [Confidentialité](../privacy.md) indique lesquels.

## Si ça n’a pas marché

- **Tout est lent, quel que soit le serveur.** Déconnectez-vous et relancez la vérification. L’application mesurera alors votre connexion habituelle.
- **Un site refuse l’accès alors que l’adresse a bonne réputation.** Il peut refuser toutes les adresses de centres de données. [Votre propre proxy](own-proxy.fr.md), avec une adresse de domicile, est souvent plus efficace.
- **Appels dans le navigateur.** La vérification sur téléphone ne détecte pas les fuites dans un navigateur. Sur ordinateur, elle vérifie uniquement le navigateur dans lequel vous l’ouvrez.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
