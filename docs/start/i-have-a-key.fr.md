---
layout: guide
lang: fr
title: "Connecter son serveur"
description: "Collez le lien de votre serveur, VLESS, Shadowsocks, Trojan et autres, puis connectez-vous."
entrance: expert
order: 30
---

# Connecter son serveur

[English](i-have-a-key.md)

Vous n’en avez pas besoin pour commencer : [un seul bouton](connect.fr.md) trouve des serveurs gratuits tout seul. Vous avez acheté un VPN ? Utilisez alors l’application de ce VPN. Cette page s’adresse aux personnes qui gèrent un serveur.

Un serveur vous fournit un lien qui commence par `vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://` ou `wireguard://`. Un lien qui commence par `https://` peut contenir plusieurs serveurs. Vous n’avez pas encore de serveur ? [L’application en configure un](own-server.fr.md).

**Le bouton qu’il vous faut : Vérifier et se connecter**

## Que faire

1. Copiez toute la ligne, de la première à la dernière lettre.
2. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html) et [ouvrez-la en toute sécurité](../program/download-warnings.md#if-your-system-warns-about-a-download).
3. Appuyez sur **J’ai déjà un proxy** et collez la ligne. Le champ accepte aussi les liens de serveur ; l’application vous indique ce qu’elle a reconnu.
4. Appuyez sur **Vérifier et se connecter**.
5. Quand le message **Vous êtes connecté** apparaît, ouvrez le site qui ne s’ouvrait pas.

<img src="../assets/screenshots/open/own-server-added.webp" alt="Le champ contient un lien collé et le bouton Vérifier et se connecter" width="440">

**À savoir.** L’hébergeur de votre serveur voit où va son trafic. Le lien ouvre votre serveur : gardez-le pour vous.

## Plusieurs serveurs

- Collez-en autant que vous voulez. L’application choisit le plus rapide et passe au suivant si l’un ne fonctionne plus.
- Vos propres serveurs passent toujours avant les serveurs gratuits.
- Un lien `https://` indique aussi le volume de données restant et sa date d’expiration, si le serveur fournit ces renseignements.
- Vous voulez les transférer sur un téléphone ? Consultez les guides [Android](phone-android.fr.md) et [iPhone](phone-iphone.fr.md).

## Si ça n’a pas marché

- **L’application ne reconnaît pas la ligne.** Il en manque une partie. Copiez-la de nouveau.
- **Vous avez un fichier ou une image avec un code carré.** Sur un téléphone Android, appuyez sur **Plus**, puis **Mon serveur ou proxy** et **Scanner un code QR**. Sur un ordinateur, ouvrez **Lire un code QR de serveur**. Choisissez une image PNG, JPEG ou WebP jusqu’à 8 Mo et 16 mégapixels, ou appuyez sur **Utiliser la caméra**. **Arrêter** ferme la caméra. Vérifiez le lien dans le champ avant de continuer. Un fichier dont le nom se termine par `.pwopen` s’ouvre au même endroit : sur téléphone, appuyez sur **Ouvrir un fichier** ; sur ordinateur, appuyez sur **Quels autres liens ?**, puis **Ouvrir le fichier**.
- **Aucun serveur ne répond.** Il est éteint ou bloqué ici. Vérifiez-le dans le panneau de votre hébergeur, ou [configurez-le de nouveau](own-server.fr.md).
- **Le serveur vous refuse l’accès.** Le lien n’est plus à jour. Récupérez-en un nouveau auprès du serveur.
- **Vous avez un proxy avec identifiant et mot de passe.** Consultez [Me connecter avec mon proxy](own-proxy.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
