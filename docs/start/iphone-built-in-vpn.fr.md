---
layout: guide
lang: fr
title: "VPN intégré de l’iPhone : ce qu’il peut faire et ce qu’il ne peut pas faire"
description: "Installez un profil VPN Gate dans Safari, changez de serveur à la main ou supprimez le profil. Découvrez quand utiliser votre propre serveur IKEv2."
entrance: open
order: 14.9
---

# VPN intégré de l’iPhone : ce qu’il peut faire et ce qu’il ne peut pas faire

[English](iphone-built-in-vpn.md)

Si vous pouvez installer une application, essayez d’abord le [profil automatique](iphone-auto-switch.fr.md). Il change de serveur tout seul quand l’un d’eux cesse de fonctionner. Vous pouvez aussi utiliser [votre propre serveur IKEv2](iphone-own-server.fr.md). L’option VPN Gate ci-dessous ne demande ni application ni compte développeur.

## Transférer votre propre profil IKEv2 par code QR

1. Connectez l’iPhone et l’ordinateur au même réseau domestique. Dans Proxy Workbench, ouvrez **Téléphone et autres appareils → iPhone et Apple TV → VPN intégré**.
2. Si un serveur IKEv2 est déjà configuré dans l’application, sélectionnez votre appareil. Sinon, choisissez votre fichier XML `.mobileconfig` existant de 256 Ko maximum. Les profils peuvent contenir des mots de passe et des certificats : utilisez uniquement un fichier provenant de votre propre serveur.
3. Appuyez sur **Afficher le code QR** et gardez ce code confidentiel. Dans les 5 minutes, scannez-le avec l’appareil photo pour l’ouvrir dans Safari. Si le navigateur affiche un avertissement de certificat, comparez l’adresse et l’empreinte SHA-256 avec l’écran de l’ordinateur. Annulez si elles diffèrent ou si vous ne pouvez pas les vérifier. Le lien se ferme après le premier téléchargement.
4. Autorisez le téléchargement, ouvrez **Réglages → Profil téléchargé** et vérifiez l’adresse du serveur, les certificats et les règles à la demande. Installez le profil dans les 8 minutes et activez le VPN. L’ordinateur peut ensuite être éteint.

Appuyez sur **Annuler le téléchargement** pour fermer le lien. Pour supprimer un profil installé, ouvrez **Réglages → Général → VPN et gestion de l’appareil**, sélectionnez le profil et touchez **Supprimer le profil**.

## Avant de vous connecter à VPN Gate

Les volontaires qui gèrent les serveurs [VPN Gate](https://www.vpngate.net/en/) sont des inconnus. Ils peuvent voir les adresses des sites et le trafic non chiffré. VPN Gate [conserve les journaux de connexion pendant au moins trois mois](https://www.vpngate.net/en/about_abuse.aspx). L2TP/IPsec utilise un chiffrement ancien et une clé partagée publique. Évitez d’envoyer des mots de passe ou des données bancaires via cette connexion.

Lorsque vous activez ce VPN, le profil demande au téléphone d’envoyer tout le trafic par le serveur choisi. En cas de coupure, le trafic peut passer hors du VPN. Le téléphone ne change pas de serveur et ne met pas à jour cette liste automatiquement.

## Installer et choisir un serveur

1. Dans **Safari**, ouvrez [Sans application ni App Store](https://proxyworkbench.com/iphone.fr.html#builtin). Dépliez la section et touchez « Voir la dernière vérification ». Vérifiez la date et les pays. Si le profil n’est pas disponible, passez à la configuration manuelle ci-dessous.
2. Touchez « Télécharger le profil VPN ». Si Safari enregistre `iphone-builtin.mobileconfig`, ouvrez-le dans Téléchargements. Touchez **Autoriser**. Dans les [8 minutes](https://support.apple.com/102400), ouvrez **Réglages → Profil téléchargé**.
3. Le profil est non signé. Vérifiez que « Proxy Workbench · VPN Gate » contient uniquement des connexions VPN, sans certificat ni gestion de l’appareil. Touchez **Installer** et confirmez avec le code de votre iPhone.
4. Ouvrez **Réglages → Général → VPN et gestion de l’appareil → VPN**. Choisissez VPN Gate 01 et activez le VPN. Pour changer manuellement, désactivez-le, sélectionnez une autre entrée et reconnectez-vous. Les lettres indiquent le pays de sortie lors de la vérification.

Pour vous déconnecter, désactivez le VPN. Pour supprimer toutes les entrées de ce profil, ouvrez **Réglages → Général → VPN et gestion de l’appareil**, sélectionnez « Proxy Workbench · VPN Gate » et touchez **Supprimer le profil**.

## Si ça n’a pas marché

- **Aucun profil ou date ancienne.** L’outil de vérification utilise la [liste VPN Gate](https://www.vpngate.net/api/iphone/) et ignore les serveurs réservés à un usage académique. Il vérifie l’adresse de sortie, le pays, la réponse des sites et la vitesse à deux reprises, avec une minute d’intervalle. Si moins de trois serveurs réussissent, le profil précédent reste disponible. Un serveur peut tomber en panne plus tard. Pour mettre la liste à jour sur votre téléphone, téléchargez et installez le nouveau profil.
- **Configurer une connexion à la main.** Sur [VPN Gate](https://www.vpngate.net/en/), choisissez un serveur public marqué L2TP/IPsec et lisez les conditions de son opérateur. Dans la liste des VPN, touchez « Ajouter une configuration VPN », choisissez L2TP et saisissez l’adresse du serveur. Le [compte, le mot de passe et le secret partagé publics](https://www.vpngate.net/en/howto_l2tp.aspx) sont tous `vpn`. Choisissez si tout le trafic doit passer par le VPN et enregistrez.
- **Pas de connexion.** Certains réseaux bloquent L2TP/IPsec ou IKEv2. Essayez un autre serveur, le [proxy Wi-Fi](iphone-dns-proxy.fr.md) ou [une application iPhone](iphone.fr.md). VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC et WireGuard nécessitent une application. Le DNS chiffré seul ne remplace pas un VPN.

## Ce que prend en charge iOS

[Apple répertorie](https://support.apple.com/guide/platform-support/sup7e57396ba/web) L2TP, IPsec et IKEv2. Pour iOS 17 à 27, le [schéma de profil Apple](https://github.com/apple/device-management/blob/release/mdm/profiles/com.apple.vpn.managed.yaml) autorise plusieurs entrées VPN (`com.apple.vpn.managed`) dans un même profil installé à la main. Une vérification effectuée sous Linux ne garantit pas que votre iPhone se connectera.

Pour L2TP sur IPsec, [Apple documente](https://support.apple.com/guide/deployment/depae3d361d0/web) un mot de passe MS-CHAPv2 et un secret partagé. Le téléphone négocie le chiffrement avec le serveur. Le profil L2TP ne permet pas de choisir un algorithme de chiffrement. L’outil de vérification utilise AES-128 ou AES-256 avec SHA-1. Apple ne confirme pas explicitement Connexion à la demande pour cette configuration L2TP : connectez-vous à la main.

Pour les connexions automatiques, utilisez un profil IKEv2 compatible provenant d’un serveur de confiance. Pour une configuration manuelle, choisissez IKEv2 dans « Ajouter une configuration VPN » et saisissez l’adresse du serveur, l’ID distant et le compte. Utilisez AES et SHA-2 sur les systèmes actuels. À partir d’iOS 26, Apple a supprimé DES, 3DES et SHA-1 des réglages de profil IKEv2.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
