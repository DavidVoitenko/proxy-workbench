---
layout: guide
lang: fr
title: "Utiliser mon serveur ou proxy"
description: "Collez le lien de votre VPN, d’un proche ou de votre serveur, puis connectez-vous."
entrance: expert
order: 30
---

# Utiliser mon serveur ou proxy

[English](i-have-a-key.md)

Ce n’est pas obligatoire : l’application trouve aussi des serveurs gratuits. Votre propre serveur est plus stable et plus sûr, car vous savez qui le gère.

Un service VPN, un proche ou [votre propre serveur](own-server.fr.md) vous envoie une ligne de texte. Elle commence par `vless://`, `ss://`, `trojan://` ou quelque chose de semblable. On appelle parfois cette ligne une clé. Un lien qui commence par `https://` peut contenir plusieurs serveurs.

**Le bouton qu’il vous faut : Ajouter et se connecter**

## Que faire

1. Copiez toute la ligne, de la première à la dernière lettre.
2. Ouvrez Proxy Workbench et choisissez **Internet ouvert** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download).
3. Appuyez sur **Mon serveur ou proxy**. Un grand champ s’ouvre.
4. Collez la ligne. L’application indique ce qu’elle a reconnu.
5. Appuyez sur **Ajouter et se connecter**. La première fois, l’application télécharge aussi un composant qui lui manque, environ 20 Mo.
6. Quand le message **Connecté. Vous pouvez ouvrir des sites** apparaît, ouvrez le site qui ne s’ouvrait pas.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Le champ contient un lien collé et le bouton Ajouter et se connecter" width="440">

**À savoir.** Le propriétaire du serveur voit les sites que vous ouvrez. N’utilisez que des liens venant de personnes et de services de confiance. Ce projet ne vend rien. Personne n’a besoin d’un code reçu par SMS ni du mot de passe de votre banque pour vous donner un lien : si quelqu’un vous les demande, c’est un escroc.

## Plusieurs serveurs

- Collez-en autant que vous voulez. L’application choisit le plus rapide et passe au suivant si l’un ne fonctionne plus.
- Vos propres serveurs passent toujours avant les serveurs gratuits.
- Si le vendeur fournit ces renseignements, un VPN payant indique le volume de données restant et sa date d’expiration.
- Vous voulez les transférer sur un téléphone ? Consultez les guides [Android](phone-android.fr.md) et [iPhone](phone-iphone.fr.md).

## Si ça n’a pas marché

- **L’application ne reconnaît pas la ligne.** Il en manque une partie. Copiez-la de nouveau.
- **Vous avez un fichier ou une image avec un code carré.** Sur un téléphone, utilisez le bouton de lecture de code. Sur un ordinateur, demandez le lien sous forme de texte.
- **Aucun serveur ne répond.** Il est éteint ou bloqué ici. Demandez un autre lien au vendeur ou à votre proche.
- **Le serveur vous refuse l’accès.** Le lien n’est plus valable ou l’abonnement n’est pas payé. Demandez-en un nouveau.
- **Vous avez un proxy avec identifiant et mot de passe.** Consultez [Me connecter avec mon proxy](own-proxy.fr.md).
